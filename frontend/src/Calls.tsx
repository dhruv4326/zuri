import { useEffect, useState } from 'react'
import type { Agent } from './agents'
import { api } from './api'
import CallTable from './CallTable'

export default function Calls({ demo }: { demo: boolean }) {
  const [agents, setAgents] = useState<Agent[]>([])
  const [agent, setAgent] = useState('')

  useEffect(() => {
    api<Agent[]>('/agents').then(setAgents, () => {}) // without it, only the filter is missing
  }, [])

  return (
    <>
      <div className="bar">
        <h1>Calls</h1>
        {agents.length > 1 && (
          <select className="filter" aria-label="Agent" value={agent} onChange={(e) => setAgent(e.target.value)}>
            <option value="">All agents</option>
            {agents.map(({ id, name }) => <option key={id} value={id}>{name}</option>)}
          </select>
        )}
      </div>
      <CallTable key={agent} demo={demo} agent={agent || undefined} />
    </>
  )
}
