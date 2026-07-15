"""Task-name constants for this module's `QueuePort` usage — shared
between whoever enqueues (`SubmitProcessingJobUseCase`,
`RetryProcessingJobUseCase`) and whoever registers the handler
(`register_chunking_task_handlers`), so the string literal exists in
exactly one place.
"""

from typing import Final

PROCESS_CHUNKING_JOB_TASK: Final = "chunking.process_job"
