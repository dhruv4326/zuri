import { useEffect, useState } from 'react'
import { LANGUAGES } from './agents'
import { api } from './api'
import CallLine from './CallLine'
import { clock, drawn, wait, when, type Call } from './callData'
import { Link } from './router'

/** One past call. Replay moves through it at the speed it happened; there is no recording to hear. */
export default function CallPage({ id }: { id: string }) {
  const [call, setCall] = useState<Call>()
  const [error, setError] = useState('')
  const [now, setNow] = useState<number>() // empty until someone replays the call
  const [playing, setPlaying] = useState(false)

  useEffect(() => {
    api<Call>(`/calls/${id}`).then(setCall, (e: Error) => setError(e.message))
  }, [id])

  useEffect(() => {
    if (!playing || !call) return
    let last = performance.now()
    let frame = requestAnimationFrame(function step(time) {
      const passed = Math.max(0, time - last) / 1000
      last = time
      setNow((at = 0) => Math.min(call.seconds, at + passed))
      frame = requestAnimationFrame(step)
    })
    return () => cancelAnimationFrame(frame)
  }, [playing, call])

  const ended = !!call && (now ?? 0) > call.seconds - 0.05 // the slider rounds a little
  useEffect(() => {
    if (ended) setPlaying(false)
  }, [ended])

  function replay() {
    if (ended) setNow(0)
    setPlaying(!playing)
  }

  return (
    <>
      <Link className="crumb" href="/calls">All calls</Link>
      {error && <p className="error" role="alert">{error}</p>}
      {call && (
        <>
          <div className="bar">
            <h1>{call.agent_name}</h1>
            <button className="btn quiet" onClick={replay}>{playing ? 'Pause' : 'Replay'}</button>
          </div>
          <p className="soft">{when(call.started_at)}, from {call.website ?? 'a test call'}</p>
          <div className="replay">
            <CallLine height={140} step={7} moments={drawn(call, now === undefined ? 1 : now / call.seconds)} />
            <input
              type="range"
              aria-label="Place in the call"
              aria-valuetext={clock(now ?? 0)}
              min={0}
              max={call.seconds}
              step="any"
              value={now ?? 0}
              onChange={(e) => setNow(Number(e.target.value))}
            />
          </div>
          <div className="times num"><span>{clock(now ?? 0)}</span><span>{clock(call.seconds)}</span></div>
          <div className="detail">
            <ol className="script" lang={call.language}>
              {call.turns.map((turn, i) => {
                const next = call.turns[i + 1]?.start ?? Infinity
                const current = now !== undefined && now >= turn.start && now < next && now <= turn.end + 0.4
                return (
                  <li key={i} className={turn.who} aria-current={current || undefined}>
                    <span className="soft num">{clock(turn.start)}</span>
                    <b lang="en">{turn.who === 'agent' ? 'Agent' : 'Caller'}</b>
                    <p>{turn.text}</p>
                  </li>
                )
              })}
            </ol>
            <div>
              <dl className="num">
                <div><dt>Length</dt><dd>{clock(call.seconds)}</dd></div>
                <div><dt>Typical reply time</dt><dd>{wait(call.reply_seconds)}</dd></div>
                <div><dt>Cost</dt><dd>{call.cost === null ? 'Not known' : call.cost < 0.001 ? 'Under $0.001' : `$${call.cost.toFixed(3)}`}</dd></div>
                <div><dt>Language</dt><dd>{LANGUAGES[call.language].label}</dd></div>
              </dl>
              <p className="soft"><small>Reply time runs from the caller’s last word to the agent’s first. Cost is an estimate for speech and AI. No sound is recorded.</small></p>
            </div>
          </div>
        </>
      )}
    </>
  )
}
