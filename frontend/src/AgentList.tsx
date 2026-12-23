import { useEffect, useState } from 'react'
import { LANGUAGES, voiceName, type Agent } from './agents'
import { api } from './api'
import { Link } from './router'

export default function AgentList() {
  const [agents, setAgents] = useState<Agent[]>()
  const [error, setError] = useState('')

  useEffect(() => {
    api<Agent[]>('/agents').then(setAgents, (e: Error) => setError(e.message))
  }, [])

  return (
    <main className="page">
      <div className="heading">
        <h1>Agents</h1>
        {!!agents?.length && <Link className="button" href="/agents/new">New agent</Link>}
      </div>
      {error && <p className="error" role="alert">{error}</p>}
      {agents?.length === 0 && (
        <div className="empty">
          <p className="bubble">Hello. You haven’t made an agent yet.</p>
          <p>Give one a name, a voice and some instructions. It takes a couple of minutes.</p>
          <Link className="button" href="/agents/new">Create your first agent</Link>
        </div>
      )}
      {!!agents?.length && (
        <ul className="agents">
          {agents.map((agent) => (
            <li key={agent.id}>
              <Link href={`/agents/${agent.id}`}>
                <strong>{agent.name}</strong>
                <span className="says" lang={agent.language}>{agent.greeting}</span>
                <span className="meta">{LANGUAGES[agent.language].label}, {voiceName(agent.voice)}</span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </main>
  )
}
