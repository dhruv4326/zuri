"""Keeps background sounds out of the call. Speech recognition turns coughs, hums and murmurs into words."""

from collections.abc import AsyncIterable, AsyncIterator, Callable

from livekit.agents import Agent, stt

HUMS = set("m mm mmm mhm mhmm hm hmm hmmm uh uhh um umm uhhuh huh ah er हम्म हम्म्म ह्म्म उम्म अम्म अं उं".split())
# While the agent talks, fewer words than this are a murmur, not someone cutting in.
MIN_WORDS_OVER_AGENT = 3
TRANSCRIPTS = {
    stt.SpeechEventType.INTERIM_TRANSCRIPT,
    stt.SpeechEventType.PREFLIGHT_TRANSCRIPT,
    stt.SpeechEventType.FINAL_TRANSCRIPT,
}


def is_noise(text: str, agent_speaking: bool) -> bool:
    words = [word.strip(".,!?।…-\"'").replace("-", "").lower() for word in text.split()]
    spoken = [word for word in words if word and word not in HUMS]
    # Short answers such as "yes" still count once the agent has stopped talking.
    return len(spoken) < (MIN_WORDS_OVER_AGENT if agent_speaking else 1)


async def drop_noise(
    events: AsyncIterable[stt.SpeechEvent], agent_speaking: Callable[[], bool]
) -> AsyncIterator[stt.SpeechEvent]:
    async for event in events:
        if event.type in TRANSCRIPTS and event.alternatives and event.alternatives[0].text.strip():
            if is_noise(event.alternatives[0].text, agent_speaking()):
                continue
        yield event


class CallAgent(Agent):
    """An agent that does not take background sounds for the caller."""

    async def stt_node(self, audio, model_settings):
        events = Agent.default.stt_node(self, audio, model_settings)
        async for event in drop_noise(events, lambda: self.session.agent_state == "speaking"):
            yield event
