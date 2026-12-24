"""Reads the text of a PDF.

Runs as a program of its own (python -m app.pdf), without Zuri's keys. A PDF can come from anyone, so one that is
damaged, endless or harmful must not be able to take the website down.
"""

import json
import os
import subprocess
import sys

MAX_PAGES = 50
MAX_CHARACTERS = 100_000
SECONDS = 20

PROBLEMS = {
    "locked": "This PDF is protected with a password. Remove the password and add it again.",
    "broken": "This file could not be read. Check that it is a PDF and opens on your computer.",
    "long": f"This PDF is too long. The limit is {MAX_PAGES} pages or about {MAX_CHARACTERS:,} letters.",
    "empty": "No text was found. This PDF is probably a scan. Add the text as questions and answers instead.",
}


class Unreadable(Exception):
    pass


def read_pdf(content: bytes) -> list[str]:
    """The text of each page. Raises Unreadable with a message for the person."""
    try:
        result = subprocess.run(
            [sys.executable, "-m", "app.pdf"],
            input=content,
            capture_output=True,
            timeout=SECONDS,
            env={key: os.environ[key] for key in ("PATH", "SYSTEMROOT") if key in os.environ},
            cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        )
        answer = json.loads(result.stdout)
    except (subprocess.TimeoutExpired, ValueError):
        answer = {"problem": "broken"}
    if "problem" in answer:
        raise Unreadable(PROBLEMS[answer["problem"]])
    return answer["pages"]


def _limit_resources() -> None:
    try:
        import resource
    except ImportError:  # Windows
        return
    resource.setrlimit(resource.RLIMIT_AS, (1024**3, 1024**3))
    resource.setrlimit(resource.RLIMIT_CPU, (SECONDS, SECONDS))


def _extract(content: bytes) -> dict:
    import pypdfium2
    from pypdfium2.raw import FPDF_ERR_PASSWORD

    try:
        document = pypdfium2.PdfDocument(content)
    except pypdfium2.PdfiumError as error:
        return {"problem": "locked" if getattr(error, "err_code", None) == FPDF_ERR_PASSWORD else "broken"}
    if len(document) > MAX_PAGES:
        return {"problem": "long"}
    pages, size = [], 0
    for page in document:
        text = page.get_textpage().get_text_bounded()
        size += len(text)
        if size > MAX_CHARACTERS:
            return {"problem": "long"}
        pages.append(text)
    return {"pages": pages} if any(text.strip() for text in pages) else {"problem": "empty"}


if __name__ == "__main__":
    _limit_resources()
    print(json.dumps(_extract(sys.stdin.buffer.read())))
