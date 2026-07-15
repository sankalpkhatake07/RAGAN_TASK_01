# app/application

Use cases that orchestrate domain/infrastructure ports (CODING_STANDARDS.md §15). Contains no framework-specific code.

| File | Responsibility |
|---|---|
| `use_case.py` | `UseCase[RequestT, ResponseT]` — the interface every future application service implements |
| `dto.py` | Generic application-layer DTOs (`PageRequest`/`PageResult`) shared across future use cases |

A future business use case (e.g., `SubmitQuestionUseCase`) lives in its own module's `application/` package and implements `UseCase` from here.
