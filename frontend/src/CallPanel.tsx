import type { AgentInput } from './agents'
import CallBox from './CallBox'
import { useCall } from './useCall'

/** Shows how a call opens, and becomes the call itself. */
export default function CallPanel({ id, agent, changed, onCall }: { id?: string; agent: AgentInput; changed: boolean; onCall: () => void }) {
  const call = useCall(`/agents/${id}/call`, { onStart: onCall })
  return (
    <section className="panel" aria-label="Test call">
      <h2>Test call</h2>
      <CallBox
        call={call}
        greeting={agent.greeting}
        language={agent.language}
        start="Call this agent"
        disabled={!id || changed}
        note={!id ? 'Create the agent to talk to it.' : changed ? 'Save your changes to hear them.' : undefined}
      />
    </section>
  )
}
