import { useEffect, useState } from 'react'
import { LANGUAGES, voiceName, type ListedAgent } from './agents'
import { api } from './api'
import { Link } from './router'

export default function AgentList() {
  const [agents, setAgents] = useState<ListedAgent[]>()
  const [error, setError] = useState('')

  useEffect(() => {
    api<ListedAgent[]>('/agents').then(setAgents, (e: Error) => setError(e.message))
  }, [])

  return (
    <>
      <div className="bar">
        <h1>Agents</h1>
        {!!agents?.length && <Link className="btn" href="/agents/new">New agent</Link>}
      </div>
      {error && <p className="error" role="alert">{error}</p>}
      {agents?.length === 0 && (
        <div className="empty">
          <h2>Make your first agent</h2>
          <p>Give it a name, a voice and some instructions. It takes a couple of minutes, and then you can call it.</p>
          <Link className="btn" href="/agents/new">Create an agent</Link>
        </div>
      )}
      {!!agents?.length && (
        <table className="agents">
          <thead>
            <tr><th>Name</th><th>Greeting</th><th>Website</th><th>Calls this week</th></tr>
          </thead>
          <tbody>
            {agents.map((agent) => (
              <tr key={agent.id}>
                <td>
                  <Link href={`/agents/${agent.id}`}>{agent.name}</Link>
                  <small>{LANGUAGES[agent.language].label}, {voiceName(agent.voice)}’s voice</small>
                </td>
                <td className="says" lang={agent.language}><span>{agent.greeting}</span></td>
                <td><span className={agent.websites.length ? 'live' : 'live off'}>{agent.websites[0] ?? 'Not on a website'}</span></td>
                <td className="num">{agent.calls_this_week}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </>
  )
}
