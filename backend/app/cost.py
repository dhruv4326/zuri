"""What a call's speech and language model cost, in dollars. Prices are from 25 December 2026."""

import logging

from livekit.agents.metrics import LLMModelUsage, ModelUsage, STTModelUsage, TTSModelUsage

log = logging.getLogger("zuri")

RUPEE = 1 / 88  # roughly; Sarvam charges in rupees

LLM = {"claude-haiku-5-5": (0.10e-6, 0.01e-6, 0.50e-6)}  # for each token: read, read from cache, written
SPEAKING = {"lightning_v3.1_pro": 0.195 / 10_000, "bulbul:v3": 3 * RUPEE / 1_000}  # for each character
LISTENING = {"pulse": 0.004 / 60, "saaras:v3": 0.49 * RUPEE / 60}  # for each second


def cost(usage: list[ModelUsage]) -> float | None:
    """None if a price is missing: no number is better than a wrong one."""
    total = 0.0
    try:
        for used in usage:
            if isinstance(used, LLMModelUsage):
                read, cached, written = LLM[used.model]
                total += (used.input_tokens - used.input_cached_tokens) * read
                total += used.input_cached_tokens * cached + used.output_tokens * written
            elif isinstance(used, TTSModelUsage):
                total += used.characters_count * SPEAKING[used.model]
            elif isinstance(used, STTModelUsage):
                total += used.audio_duration * LISTENING[used.model]
    except KeyError as missing:
        log.warning("No price for %s, so this call has no cost", missing)
        return None
    return total
