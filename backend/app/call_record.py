"""Notes down a call while it happens: what was said, when, and how loud each side was. No audio is kept."""

import json
import time
from collections import defaultdict
from statistics import median

import numpy as np
from livekit import rtc
from livekit.agents import llm

MOMENTS = 10  # loudness readings in a second


class Sound:
    """How loud one side is over time."""

    def __init__(self) -> None:
        self._power: dict[int, float] = defaultdict(float)
        self._samples: dict[int, int] = defaultdict(int)

    def add(self, at: float, frame: rtc.AudioFrame) -> None:
        samples = np.frombuffer(frame.data, dtype=np.int16)[:: frame.num_channels] / 32768
        moments = ((at + np.arange(len(samples)) / frame.sample_rate) * MOMENTS).astype(int)
        for moment in np.unique(moments):
            part = samples[moments == moment]
            self._power[int(moment)] += float(part @ part)
            self._samples[int(moment)] += len(part)

    def level(self, moment: int) -> int:
        """From 0 (silence) to 100 (loud speech). The same curve as the live call line in useCall.ts."""
        if moment not in self._samples:
            return 0
        level = min(1.0, (self._power[moment] / self._samples[moment]) ** 0.5 * 2.5) ** 0.6
        return 0 if level < 0.08 else round(level * 100)


class CallRecord:
    def __init__(self) -> None:
        self.started_at: float | None = None
        self.ended_at: float | None = None
        self.turns: list[dict] = []
        self._waits: list[float] = []
        self._caller = Sound()
        self._agent: dict[int, int] = {}
        # Speech is made faster than it plays, so it is placed on the call's clock once the reply has been spoken.
        self._reply = Sound()
        self._reply_seconds = 0.0

    def start(self) -> None:
        self.started_at = time.time()

    def end(self) -> None:
        self.ended_at = self.ended_at or time.time()

    def hear_caller(self, frame: rtc.AudioFrame) -> None:
        if self.started_at is not None and self.ended_at is None:
            self._caller.add(max(0.0, time.time() - self.started_at - frame.duration), frame)

    def new_reply(self) -> None:
        self._reply, self._reply_seconds = Sound(), 0.0

    def hear_reply(self, frame: rtc.AudioFrame) -> None:
        self._reply.add(self._reply_seconds, frame)
        self._reply_seconds += frame.duration

    def add_message(self, message: llm.ChatMessage) -> None:
        text = (message.text_content or "").strip()
        if self.started_at is None or message.role not in ("user", "assistant") or not text:
            return
        times = message.metrics
        start = max(0.0, (times.get("started_speaking_at") or message.created_at) - self.started_at)
        stop = max(start, (times.get("stopped_speaking_at") or message.created_at) - self.started_at)
        by_agent = message.role == "assistant"
        self.turns.append(
            {"who": "agent" if by_agent else "caller", "text": text, "from": round(start, 2), "to": round(stop, 2)}
        )
        if by_agent:
            if "e2e_latency" in times:
                self._waits.append(times["e2e_latency"])
            first = int(start * MOMENTS)
            for moment in range(int((stop - start) * MOMENTS) + 1):
                self._agent[first + moment] = self._reply.level(moment)

    def row(self) -> dict:
        """The call as the conversations table keeps it. Call end() first."""
        seconds = max(0.1, self.ended_at - self.started_at)
        moments = range(int(seconds * MOMENTS) + 1)
        return {
            "started": self.started_at,
            "seconds": seconds,
            "reply_seconds": median(self._waits) if self._waits else None,
            "turns": json.dumps(sorted(self.turns, key=lambda turn: turn["from"]), ensure_ascii=False),
            "agent_sound": [self._agent.get(moment, 0) for moment in moments],
            "caller_sound": [self._caller.level(moment) for moment in moments],
        }
