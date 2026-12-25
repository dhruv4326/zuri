"""The voice agent. LiveKit sends it each call: python -m app.worker dev"""

import asyncio
import json
import logging
from uuid import UUID

from livekit.agents import AgentServer, AgentSession, JobContext, JobExecutorType, JobProcess, cli, llm, room_io
from livekit.plugins import anthropic, noise_cancellation, silero
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from .call_agent import CallAgent
from .call_record import CallRecord
from .config import settings
from .cost import cost
from .db import tenant
from .prompt import build_prompt
from .speech import build_stt, build_tts

log = logging.getLogger("zuri")

GOODBYE = {
    "en": "We have reached the time limit for this call. Goodbye.",
    "hi": "इस call का समय पूरा हो गया है। धन्यवाद।",
}
TROUBLE = {
    "en": "Sorry, I'm having trouble answering right now. Please try again in a little while.",
    "hi": "माफ़ कीजिए, अभी जवाब देने में दिक्कत हो रही है। कृपया थोड़ी देर बाद कोशिश करें।",
}

# Each call has its own process and needs one connection. Keeping it open makes looking things up faster.
engine = create_async_engine(settings.database_url("zuri_app"), pool_size=1, pool_pre_ping=True)

server = AgentServer(
    ws_url=settings.livekit_url,
    api_key=settings.livekit_api_key,
    api_secret=settings.livekit_api_secret,
    # A process for each call, so one that crashes cannot end the others. Windows would use threads by default.
    job_executor_type=JobExecutorType.PROCESS,
    num_idle_processes=2,  # calls that can be answered at once without waiting for a process to start
)


def prewarm(process: JobProcess) -> None:
    # Strict about when speech starts, so faint voices and short noises are not taken as the caller.
    # Lenient about when it stops: the caller's turn ends after 1 s of silence, so a pause mid-sentence
    # does not split the question. Shorter is faster but cuts people off.
    process.userdata["vad"] = silero.VAD.load(
        activation_threshold=0.65, deactivation_threshold=0.35, min_speech_duration=0.25, min_silence_duration=1.0
    )


server.setup_fnc = prewarm


async def answer(organization: UUID, call: UUID):
    """Marks the call as answered and returns its agent's settings.

    Returns None the second time, so one call pass cannot be used to start several calls.
    """
    async with tenant(organization, engine) as connection:
        return (
            await connection.execute(
                text(
                    "UPDATE calls SET answered_at = now() FROM agents WHERE calls.id = :call "
                    "AND answered_at IS NULL AND agents.id = calls.agent_id "
                    "RETURNING agents.id, name, language, voice, greeting, instructions, "
                    "EXISTS (SELECT 1 FROM passages WHERE agent_id = agents.id) AS has_knowledge, "
                    "(SELECT demo FROM organizations) AS demo"
                ),
                {"call": call},
            )
        ).one_or_none()


async def hang_up(organization: UUID, call: UUID) -> None:
    async with tenant(organization, engine) as connection:
        await connection.execute(
            text("UPDATE calls SET ended_at = now() WHERE id = :call AND ended_at IS NULL"), {"call": call}
        )


async def save(organization: UUID, call: UUID, language: str, record: CallRecord, spent: float | None) -> None:
    if not record.turns:
        return
    async with tenant(organization, engine) as connection:
        # Saves nothing if the agent was deleted during the call.
        await connection.execute(
            text(
                "INSERT INTO conversations (call_id, agent_id, language, started_at, seconds, reply_seconds, cost, "
                "turns, agent_sound, caller_sound) SELECT id, agent_id, :language, to_timestamp(:started), :seconds, "
                "CAST(:reply_seconds AS real), CAST(CAST(:cost AS float8) AS numeric), CAST(:turns AS jsonb), "
                "CAST(:agent_sound AS smallint[]), CAST(:caller_sound AS smallint[]) "
                "FROM calls WHERE id = :call AND agent_id IS NOT NULL"
            ),
            {"call": call, "language": language, "cost": spent, **record.row()},
        )


@server.rtc_session(agent_name=settings.worker_name)
async def entrypoint(ctx: JobContext) -> None:
    job = json.loads(ctx.job.metadata)
    organization, call = UUID(job["organization"]), UUID(job["call"])
    agent = await answer(organization, call)
    if agent is None:
        log.warning("Call %s was already answered, or its agent was deleted", call)
        await ctx.connect()
        await ctx.delete_room()
        return

    timer: asyncio.Task | None = None
    failing: asyncio.Task | None = None

    record = CallRecord()
    session = AgentSession(
        vad=ctx.proc.userdata["vad"],
        stt=build_stt(agent.language),
        llm=anthropic.LLM(
            api_key=settings.anthropic_api_key, model=settings.model, effort="low", max_tokens=1000
        ),
        tts=build_tts(agent.language, agent.voice),
        turn_handling={
            "turn_detection": "vad",
            # A cough or "hmm" does not stop the agent: that takes 0.8 s of speech and at least 3 words.
            "interruption": {"mode": "vad", "min_duration": 0.8, "min_words": 3, "resume_false_interruption": True},
        },
    )

    @session.on("conversation_item_added")
    def on_message(event) -> None:
        if isinstance(event.item, llm.ChatMessage):
            record.add_message(event.item)

    # The call is over when the caller hangs up. Closing the session and the room takes longer.
    ctx.room.on("participant_disconnected", lambda _: record.end())
    ctx.room.on("disconnected", lambda _: record.end())
    # Without this, LiveKit keeps the process for another 15 s, and the call shows up in the history only then.
    session.on("close", lambda _: ctx.shutdown("call ended"))

    async def finish() -> None:
        if timer:
            timer.cancel()
        await hang_up(organization, call)
        await session.aclose()  # adds a reply that was cut off
        if record.started_at is not None:
            record.end()
            await save(organization, call, agent.language, record, cost(session.usage.model_usage))

    ctx.add_shutdown_callback(finish)
    await ctx.connect()

    async def give_up() -> None:
        log.error("Speech failed, ending call %s", call)
        await ctx.room.local_participant.set_attributes({"zuri.problem": "speech"})  # the page explains it
        await ctx.delete_room()

    @session.on("error")
    def on_error(event) -> None:
        nonlocal failing
        if event.error.recoverable:
            return
        if isinstance(event.source, llm.LLM):
            session.say(TROUBLE[agent.language])
        elif failing is None:
            # It cannot speak or hear, so end the call instead of leaving the caller in silence.
            failing = asyncio.create_task(give_up())

    await session.start(
        agent=CallAgent(
            build_prompt(agent.name, agent.language, agent.instructions, agent.has_knowledge),
            organization,
            agent.id,
            engine,
            agent.has_knowledge,
            record,
        ),
        room=ctx.room,
        room_options=room_io.RoomOptions(
            audio_input=room_io.AudioInputOptions(noise_cancellation=noise_cancellation.BVC())
        ),
        record=False,  # LiveKit Cloud would otherwise keep every call's audio and transcript
    )

    async def time_limit() -> None:
        await asyncio.sleep(settings.demo_call_seconds if agent.demo else settings.max_call_seconds)
        await session.say(GOODBYE[agent.language], allow_interruptions=False)
        await ctx.delete_room()

    record.start()
    timer = asyncio.create_task(time_limit())
    session.say(agent.greeting)


if __name__ == "__main__":
    cli.run_app(server)
