"""The agent on one call: ignores background sounds, and looks up what the business has written."""

import asyncio
import logging
from uuid import UUID

from livekit.agents import Agent, llm

from .call_record import CallRecord
from .db import tenant
from .embeddings import embed_question, load
from .noise import drop_noise
from .search import find

log = logging.getLogger("zuri")

LOOKUP_SECONDS = 1.0


class CallAgent(Agent):
    def __init__(
        self, instructions: str, organization: UUID, agent: UUID, engine, has_knowledge: bool, record: CallRecord
    ) -> None:
        super().__init__(instructions=instructions)
        self._organization, self._agent, self._engine = organization, agent, engine
        self._has_knowledge, self._record = has_knowledge, record
        if has_knowledge:
            # Takes about a second, so do it while the greeting plays.
            self._loading = asyncio.create_task(asyncio.to_thread(load))

    async def stt_node(self, audio, model_settings):
        async def heard():
            async for frame in audio:
                self._record.hear_caller(frame)
                yield frame

        events = Agent.default.stt_node(self, heard(), model_settings)
        async for event in drop_noise(events, lambda: self.session.agent_state == "speaking"):
            yield event

    async def llm_node(self, chat_ctx: llm.ChatContext, tools, model_settings):
        if self._has_knowledge:
            await self._add_knowledge(chat_ctx)
        async for chunk in Agent.default.llm_node(self, chat_ctx, tools, model_settings):
            yield chunk

    async def tts_node(self, text, model_settings):
        self._record.new_reply()
        async for frame in Agent.default.tts_node(self, text, model_settings):
            self._record.hear_reply(frame)
            yield frame

    async def _add_knowledge(self, chat_ctx: llm.ChatContext) -> None:
        """Puts what was found next to the caller's last message, for this one answer only."""
        said = [item for item in chat_ctx.items if item.type == "message" and item.role == "user"]
        if not said or not said[-1].text_content:
            return
        try:
            found = await asyncio.wait_for(self._find([m.text_content or "" for m in said[-2:]]), LOOKUP_SECONDS)
        except Exception:
            log.exception("Could not look things up")
            return
        passages = "\n".join(f'<passage from="{title}">\n{content}\n</passage>' for title, content in found)
        message = said[-1].model_copy(
            update={"content": [f"<knowledge>\n{passages}\n</knowledge>\n\nThe caller says: {said[-1].text_content}"]}
        )
        chat_ctx.items[chat_ctx.items.index(said[-1])] = message

    async def _find(self, said: list[str]) -> list[tuple[str, str]]:
        questions = [said[-1]]
        if len(said) > 1:
            questions.append("\n".join(said))  # "And for one kilo?" makes sense only with the question before it
        vectors = await asyncio.to_thread(lambda: [embed_question(question) for question in questions])
        async with tenant(self._organization, self._engine) as connection:
            return await find(connection, self._agent, vectors)
