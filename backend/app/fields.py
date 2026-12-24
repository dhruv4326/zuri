from typing import Annotated

from pydantic import AfterValidator, StringConstraints


def _no_nul(value: str) -> str:
    if "\0" in value:  # Postgres cannot store it
        raise ValueError("Remove the unreadable character")
    return value


def text_field(limit: int):
    """Text a person must fill in, without the spaces around it."""
    return Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=limit), AfterValidator(_no_nul)
    ]
