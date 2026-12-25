import { useEffect, useState } from 'react'
import { api } from './api'
import CallLine from './CallLine'
import { clock, drawn, PAGE, wait, when, type ListedCall } from './callData'
import { Link } from './router'

/** Past calls, newest first. With `agent`, only that agent's. */
export default function CallTable({ agent, demo }: { agent?: string; demo: boolean }) {
  const [calls, setCalls] = useState<ListedCall[]>()
  const [more, setMore] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function load(shown: ListedCall[], current = () => true) {
    const query = new URLSearchParams()
    if (agent) query.set('agent', agent)
    if (shown.length) query.set('before', shown[shown.length - 1].started_at)
    setBusy(true)
    setError('')
    try {
      const next = await api<ListedCall[]>(`/calls?${query}`)
      if (!current()) return
      setCalls([...shown, ...next])
      setMore(next.length === PAGE)
    } catch (e) {
      if (current()) setError((e as Error).message)
    }
    if (current()) setBusy(false)
  }

  useEffect(() => {
    let open = true
    void load([], () => open)
    return () => {
      open = false
    }
  }, [agent])

  return (
    <>
      {calls?.length === 0 && (
        <div className="empty">
          <h2>No calls yet</h2>
          <p>{agent ? 'Call this agent, or add its button to your website.' : 'Call one of your agents, or add one to your website.'} What was said will show here.</p>
        </div>
      )}
      {!!calls?.length && (
        <table className="list calls">
          <thead>
            <tr><th>{agent ? 'Time' : 'Agent'}</th><th>From</th><th>Call</th><th>Length</th><th>Reply time</th></tr>
          </thead>
          <tbody>
            {calls.map((call) => (
              <tr key={call.id}>
                <td>
                  <Link href={`/calls/${call.id}`}>{agent ? when(call.started_at) : call.agent_name}</Link>
                  {!agent && <small>{when(call.started_at)}</small>}
                </td>
                <td className="soft">{call.website ?? 'Test call'}</td>
                <td className="sound"><CallLine height={36} step={4} moments={drawn(call)} /></td>
                <td className="num">{clock(call.seconds)}</td>
                <td className="num">{wait(call.reply_seconds)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {error && <p className="error spaced" role="alert">{error}</p>}
      {more && <p className="spaced"><button className="btn quiet" disabled={busy} onClick={() => load(calls!)}>Show older calls</button></p>}
      {!demo && !!calls?.length && !more && <p className="soft spaced">Calls are kept for 30 days.</p>}
    </>
  )
}
