"""Aggregates every v1 router under the `/api/v1` prefix (API_SPEC.md §14)."""

from fastapi import APIRouter

from app.api.v1 import files, health, version
from app.modules.ai_platform.api.router import router as ai_platform_router
from app.modules.analytics.api.router import router as analytics_router
from app.modules.background_jobs.api.router import router as background_jobs_router
from app.modules.chunking.api.router import router as chunking_router
from app.modules.curriculum.api.router import router as curriculum_router
from app.modules.embedding.api.router import router as embedding_router
from app.modules.feature_flags.api.router import router as feature_flags_router
from app.modules.identity.api.router import admin_router as identity_admin_router
from app.modules.identity.api.router import roles_router as identity_roles_router
from app.modules.identity.api.router import router as identity_router
from app.modules.knowledge_base.api.router import router as knowledge_base_router
from app.modules.llm_gateway.api.router import router as llm_gateway_router
from app.modules.notifications.api.router import router as notifications_router
from app.modules.ocr.api.router import router as ocr_router
from app.modules.questions.api.router import admin_router as questions_admin_router
from app.modules.questions.api.router import router as questions_router
from app.modules.retrieval.api.router import router as retrieval_router
from app.modules.workflow.api.router import router as workflow_router

api_v1_router = APIRouter()
api_v1_router.include_router(health.router)
api_v1_router.include_router(version.router)
api_v1_router.include_router(identity_router)
api_v1_router.include_router(identity_admin_router)
api_v1_router.include_router(identity_roles_router)
api_v1_router.include_router(ai_platform_router)
api_v1_router.include_router(feature_flags_router)
api_v1_router.include_router(files.router)
api_v1_router.include_router(ocr_router)
api_v1_router.include_router(chunking_router)
api_v1_router.include_router(embedding_router)
api_v1_router.include_router(retrieval_router)
api_v1_router.include_router(workflow_router)
api_v1_router.include_router(llm_gateway_router)
api_v1_router.include_router(questions_router)
api_v1_router.include_router(questions_admin_router)
api_v1_router.include_router(knowledge_base_router)
api_v1_router.include_router(curriculum_router)
api_v1_router.include_router(analytics_router)
api_v1_router.include_router(notifications_router)
api_v1_router.include_router(background_jobs_router)
