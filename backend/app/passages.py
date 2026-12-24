"""Splits text into passages, each small enough to be about one thing."""

import re

SIZE = 400  # letters. In a catalogue of 200 products, longer passages hid the right one too often.
OVERLAP = 80


def clean(text: str) -> str:
    text = text.replace("\ufffe", "").replace("\u00ad", "")  # hyphens at the end of a line in a PDF
    text = re.sub(r"[\0-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff]", "", text)  # Postgres cannot store some of these
    text = re.sub(r"[^\S\n]+", " ", text.replace("\r\n", "\n").replace("\r", "\n"))
    return re.sub(r" ?\n ?", "\n", text).strip()


def split(text: str) -> list[str]:
    """Breaks between lines or sentences where it can. Each passage repeats the end of the one before it."""
    passages, text = [], clean(text)
    while text:
        if len(text) <= SIZE:
            passages.append(text)
            break
        breaks = [m.end() for m in re.finditer(r"\n|[.!?।]\s", text[:SIZE])]
        spaces = [m.end() for m in re.finditer(r"\s", text[:SIZE])]
        end = next((b for b in (*reversed(breaks), *reversed(spaces)) if b > SIZE // 2), SIZE)
        passages.append(text[:end].strip())
        starts = [m.end() for m in re.finditer(r"\n|[.!?।]\s|\s", text[:end])]
        start = next((s for s in starts if end - OVERLAP <= s < end), end)
        text = text[start:].lstrip()
    return passages
