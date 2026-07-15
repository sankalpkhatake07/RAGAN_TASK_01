from enum import Enum


class CurriculumNodeType(str, Enum):
    """Subject → Chapter → Topic — a fixed three-level hierarchy modeled
    as one entity with a `node_type` discriminator rather than three
    separate modules (Subject Management/Chapter Management/Topic
    Management, as separately named in the milestone brief): all three
    share an identical CRUD shape and the same tree-position/ordering
    concerns, with no independent lifecycle difference that would
    justify three modules (CODING_STANDARDS.md §14's aggregate-boundary
    judgment) — a deliberate, flagged scope decision, not an omission.
    """

    SUBJECT = "subject"
    CHAPTER = "chapter"
    TOPIC = "topic"
