"""Separator-hierarchy recursive text splitting — the leaf-level
mechanics behind `RecursiveChunker` when a single region's text alone
exceeds the target chunk size.
"""

_SEPARATORS: list[str] = ["\n\n", "\n", ". ", " "]


def split_text_recursive(text: str, max_characters: int) -> list[str]:
    """Split `text` into pieces no longer than `max_characters`,
    preferring to break on paragraph, then line, then sentence, then word
    boundaries — falling back to a hard character split only if none of
    those separators exist in a still-oversized piece."""

    text = text.strip()
    if not text:
        return []
    if len(text) <= max_characters:
        return [text]

    for separator in _SEPARATORS:
        if separator in text:
            return _pack_parts(text.split(separator), separator, max_characters)

    return [text[i : i + max_characters] for i in range(0, len(text), max_characters)]


def _pack_parts(parts: list[str], separator: str, max_characters: int) -> list[str]:
    chunks: list[str] = []
    buffer = ""

    for part in parts:
        candidate = f"{buffer}{separator}{part}" if buffer else part
        if len(candidate) <= max_characters:
            buffer = candidate
            continue

        if buffer:
            chunks.append(buffer)

        if len(part) > max_characters:
            chunks.extend(split_text_recursive(part, max_characters))
            buffer = ""
        else:
            buffer = part

    if buffer:
        chunks.append(buffer)

    return chunks
