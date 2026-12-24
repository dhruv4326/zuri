import { useEffect, useRef, useState, type RefObject } from 'react'
import type { Language } from './agents'
import CallLine, { type Moment } from './CallLine'
import type { Call, Turn } from './useCall'
import { WORDS } from './words'

const QUIET: Moment = { agent: 0, caller: 0 }

/** Redraws on its own, so the rest of the page does not have to. */
function LiveLine({ sound }: { sound: RefObject<Moment[]> }) {
  const [, redraw] = useState(0)
  useEffect(() => {
    const timer = setInterval(() => redraw((n) => n + 1), 100)
    return () => clearInterval(timer)
  }, [])
  return (
    <CallLine
      height={72}
      step={5}
      moments={(count) => {
        const heard = sound.current.slice(-count)
        return [...Array<Moment>(count - heard.length).fill(QUIET), ...heard]
      }}
    />
  )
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

type Props = {
  call: Call
  greeting: string
  /** What the agent speaks. */
  language: Language
  /** The language of the buttons. */
  ui?: Language
  start: string
  disabled?: boolean
  note?: string
}

/** A call from start to finish: the line, the words and the buttons. */
export default function CallBox({ call, greeting, language, ui = 'en', start, disabled, note }: Props) {
  const words = WORDS[ui]
  const talk = useRef<HTMLDivElement>(null)
  useEffect(() => {
    talk.current?.scrollTo(0, talk.current.scrollHeight)
  }, [call.turns])
  const time = `${Math.floor(call.seconds / 60)}:${String(call.seconds % 60).padStart(2, '0')}`

  return (
    <>
      {call.inCall && <div className="stage"><LiveLine sound={call.sound} /></div>}
      <div className="talk" ref={talk} role="log" lang={language}>
        {call.turns.length || call.inCall ? (
          join(call.turns).map((turn) => (
            <p key={turn.id} className={turn.who}>
              <b lang={ui}>{turn.who === 'agent' ? words.agent : words.you}</b>
              {turn.text}
            </p>
          ))
        ) : (
          <p className="idle">{greeting || '…'}</p>
        )}
      </div>
      <div className="controls">
        {call.error && <p className="error" role="alert">{call.error}</p>}
        {call.state !== 'idle' ? (
          <>
            <span className="soft num"><span role="status">{words.status[call.state]}</span> {time}</span>
            <button className="btn quiet" onClick={call.toggleMute} disabled={call.state === 'connecting'}>
              {call.muted ? words.unmute : words.mute}
            </button>
            <button className="btn end" onClick={call.end}>{words.end}</button>
          </>
        ) : (
          <>
            <button className="btn wide" onClick={call.start} disabled={disabled}>{call.turns.length ? words.again : start}</button>
            {note && <p className="soft note">{note}</p>}
          </>
        )}
      </div>
    </>
  )
}
