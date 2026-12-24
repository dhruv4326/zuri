import asyncio

import pytest
from livekit.agents import stt

from app.noise import drop_noise, is_noise


@pytest.mark.parametrize("text", ["Mhm.", "Mm", "m.", "Hmm, uh...", "Uh-huh.", "हम्म।"])
def test_hums_are_never_the_caller(text):
    assert is_noise(text, agent_speaking=False)
    assert is_noise(text, agent_speaking=True)


@pytest.mark.parametrize("text", ["Yes.", "No", "Okay.", "Skills?", "हाँ", "जी।", "Um, yes"])
def test_short_answers_count_when_the_agent_is_quiet(text):
    assert not is_noise(text, agent_speaking=False)


def test_only_real_speech_gets_through_while_the_agent_talks():
    def heard(text):
        return stt.SpeechEvent(stt.SpeechEventType.FINAL_TRANSCRIPT, alternatives=[stt.SpeechData("en", text)])

    async def events():
        yield stt.SpeechEvent(stt.SpeechEventType.START_OF_SPEECH)
        # From a real call: together these once cut the agent off
        for text in ["Mhm.", "That's mm.", "Yeah.", "Mm", "m.", "Stop, tell me about skills.", "रुकिए, projects के बारे में बताइए"]:
            yield heard(text)
        yield stt.SpeechEvent(stt.SpeechEventType.END_OF_SPEECH)

    async def run():
        return [event async for event in drop_noise(events(), lambda: True)]

    kept = asyncio.run(run())
    assert [event.alternatives[0].text for event in kept if event.alternatives] == [
        "Stop, tell me about skills.",
        "रुकिए, projects के बारे में बताइए",
    ]
    assert len(kept) == 4  # the start and end of speech still pass
