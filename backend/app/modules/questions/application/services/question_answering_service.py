"""Shared generation pipeline (retrieval → memory context → answer
generation → turn recording) used by both `AskDoubtUseCase` (text
questions, runs immediately) and `GetQuestionUseCase` (upload-sourced
questions, runs lazily once its OCR job completes) — extracted so
neither use case duplicates the other's orchestration logic.
"""

from uuid import UUID

from app.modules.answer_generation.application.dtos import (
    GenerateAnswerRequest,
    GenerateAnswerResponse,
)
from app.modules.answer_generation.application.use_cases.generate_answer_use_case import (
    GenerateAnswerUseCase,
)
from app.modules.citation.application.dtos import RetrievedBlockInput
from app.modules.memory.application.dtos import (
    AppendConversationTurnRequest,
    GetConversationContextRequest,
)
from app.modules.memory.application.use_cases.memory_use_cases import (
    AppendConversationTurnUseCase,
    GetConversationContextUseCase,
)
from app.modules.memory.domain.enums import TurnRole
from app.modules.retrieval.application.dtos import RetrieveContextRequest
from app.modules.retrieval.application.use_cases.retrieve_context_use_case import (
    RetrieveContextUseCase,
)


class QuestionAnsweringService:
    def __init__(
        self,
        retrieve_context_use_case: RetrieveContextUseCase,
        get_memory_context_use_case: GetConversationContextUseCase,
        append_turn_use_case: AppendConversationTurnUseCase,
        generate_answer_use_case: GenerateAnswerUseCase,
    ) -> None:
        self._retrieve_context_use_case = retrieve_context_use_case
        self._get_memory_context_use_case = get_memory_context_use_case
        self._append_turn_use_case = append_turn_use_case
        self._generate_answer_use_case = generate_answer_use_case

    async def answer(
        self, *, conversation_id: UUID, user_id: UUID, tenant_id: UUID | None, question_text: str
    ) -> GenerateAnswerResponse:
        retrieval = await self._retrieve_context_use_case.execute(
            RetrieveContextRequest(actor_id=user_id, tenant_id=tenant_id, query_text=question_text)
        )
        memory_context = await self._get_memory_context_use_case.execute(
            GetConversationContextRequest(conversation_id=conversation_id)
        )

        answer = await self._generate_answer_use_case.execute(
            GenerateAnswerRequest(
                conversation_id=conversation_id,
                user_id=user_id,
                tenant_id=tenant_id,
                question_text=question_text,
                retrieved_blocks=[
                    RetrievedBlockInput(
                        content=block.content,
                        chunk_ids=block.chunk_ids,
                        score=block.score,
                        chapter=block.chapter,
                        section=block.section,
                    )
                    for block in retrieval.blocks
                ],
                memory_summary=memory_context.summary,
                memory_recent_turns=memory_context.recent_turns,
            )
        )

        await self._append_turn_use_case.execute(
            AppendConversationTurnRequest(
                conversation_id=conversation_id,
                user_id=user_id,
                tenant_id=tenant_id,
                role=TurnRole.USER,
                content=question_text,
            )
        )
        await self._append_turn_use_case.execute(
            AppendConversationTurnRequest(
                conversation_id=conversation_id,
                user_id=user_id,
                tenant_id=tenant_id,
                role=TurnRole.ASSISTANT,
                content=answer.answer_text,
            )
        )
        return answer
