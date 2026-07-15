from enum import Enum


class DeadLetterStatus(str, Enum):
    PENDING = "pending"
    REPLAYED = "replayed"
