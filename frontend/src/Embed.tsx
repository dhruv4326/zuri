import { useEffect, useState } from 'react'
import type { Language } from './agents'
import { api } from './api'
import CallBox from './CallBox'
import { useCall } from './useCall'
import { WORDS } from './words'

type Shown = { name: string; language: Language; greeting: string; button_color: string }

function Window({ id, site, agent, onClose }: { id: string; site: string; agent: Shown; onClose: () => void }) {
  const words = WORDS[agent.language]
  const call = useCall(`/website/${id}/call`, { body: { site }, ui: agent.language })

  function close() {
    call.end()
    onClose()
  }
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => event.key === 'Escape' && close()
    addEventListener('keydown', onKey)
    return () => removeEventListener('keydown', onKey)
  })

  return (
    <main className="embed" lang={agent.language} style={{ '--button': agent.button_color } as React.CSSProperties}>
      <header>
        <div>
          <h1>{agent.name}</h1>
          <p>{words.assistant}</p>
        </div>
        <button aria-label={words.close} onClick={close}>
          <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18" /></svg>
        </button>
      </header>
      <CallBox call={call} greeting={agent.greeting} language={agent.language} ui={agent.language} start={words.start} note={words.microphone} />
    </main>
  )
}

/** The call window that widget.js opens in a frame on a customer's website. */
export default function Embed({ id }: { id: string }) {
  const [site, setSite] = useState('')
  const [agent, setAgent] = useState<Shown>()
  const [error, setError] = useState('')

  // Ask the page around us to answer. The browser fills in event.origin, so a page cannot claim to be another site.
  useEffect(() => {
    const onMessage = (event: MessageEvent) => {
      if (event.source === parent && event.data === 'zuri:hello') setSite(event.origin)
    }
    addEventListener('message', onMessage)
    parent.postMessage('zuri:ready', '*')
    return () => removeEventListener('message', onMessage)
  }, [])

  useEffect(() => {
    if (site) api<Shown>(`/website/${id}?site=${encodeURIComponent(site)}`).then(setAgent, (e: Error) => setError(e.message))
  }, [id, site])

  if (error) return <main className="embed"><p className="error" role="alert">{error}</p></main>
  return agent ? <Window id={id} site={site} agent={agent} onClose={() => parent.postMessage('zuri:close', site)} /> : null
}
