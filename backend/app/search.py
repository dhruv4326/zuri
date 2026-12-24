"""Finds what an agent knows about the caller's question."""

from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

RESULTS = 8


async def find(connection: AsyncConnection, agent_id: UUID, questions: list[list[float]]) -> list[tuple[str, str]]:
    """The passages closest to any of the questions, best first, each with the name of its source."""
    distances = ", ".join(f"p.embedding <=> CAST(CAST(:q{i} AS text) AS vector)" for i in range(len(questions)))
    rows = await connection.execute(
        text(
            "SELECT s.title, p.content FROM passages p JOIN sources s ON s.id = p.source_id "
            f"WHERE p.agent_id = :agent ORDER BY least({distances}) LIMIT {RESULTS}"
        ),
        {"agent": agent_id, **{f"q{i}": str(vector) for i, vector in enumerate(questions)}},
    )
    return [(row.title, row.content) for row in rows]
