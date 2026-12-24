import { useEffect, useRef } from 'react'
import { voiceName, type AgentInput } from './agents'
import { useCall, type CallState, type Turn } from './useCall'

const STATUS: Record<Exclude<CallState, 'idle'>, string> = {
  connecting: 'Calling…',
  initializing: 'Calling…',
  listening: 'Listening',
  thinking: 'Thinking…',
  speaking: 'Speaking',
}

/** Speech recognition can split one sentence into several turns. Show them as one. */
function join(turns: Turn[]): Turn[] {
  const joined: Turn[] = []
  for (const turn of turns) {
    const last = joined.at(-1)
    if (last?.who === turn.who) joined[joined.length - 1] = { ...last, text: `${last.text} ${turn.text}` }
    else joined.push(turn)
  }
  return joined
}

/** Shows how a call opens, and becomes the call itself. */
export default function CallPanel({ id, agent, changed }: { id?: string; agent: AgentInput; changed: boolean }) {
  const call = useCall(id)
  const words = useRef<HTMLDivElement>(null)
  useEffect(() => {
    words.current?.scrollTo(0, words.current.scrollHeight)
  }, [call.turns])

  const showWords = call.inCall || call.turns.length > 0
  const time = `${Math.floor(call.seconds / 60)}:${String(call.seconds % 60).padStart(2, '0')}`

  return (
    <aside className="call" aria-label="Test call">
      {showWords ? (
        <div className="words" ref={words} role="log" lang={agent.language}>
          {join(call.turns).map((turn) => <p key={turn.id} className={turn.who}>{turn.text}</p>)}
        </div>
      ) : (
        <div className="opening">
          <p className="agent" lang={agent.language}>{agent.greeting || '…'}</p>
          <p className="speaker">{agent.name.trim() || 'Your agent'}, in {voiceName(agent.voice)}’s voice</p>
        </div>
      )}

      <div className="controls">
        {call.error && <p className="error" role="alert">{call.error}</p>}
        {call.state !== 'idle' ? (
          <>
            <p role="status">{STATUS[call.state]} <span className="time">{time}</span></p>
            <button className="button" onClick={call.end}>End call</button>
            <button className="button plain" onClick={call.toggleMute} aria-pressed={call.muted} disabled={call.state === 'connecting'}>
              {call.muted ? 'Unmute' : 'Mute'}
            </button>
          </>
        ) : (
          <>
            <button className="button" onClick={call.start} disabled={!id || changed}>{call.turns.length ? 'Call again' : 'Call this agent'}</button>
            {!id && <p>Create the agent to talk to it.</p>}
            {id && changed && <p>Save your changes to hear them.</p>}
          </>
        )}
      </div>
    </aside>
  )
}
