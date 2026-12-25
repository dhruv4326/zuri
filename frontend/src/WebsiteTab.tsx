import { useState, type KeyboardEvent } from 'react'
import { LANGUAGES, type AgentInput } from './agents'
import { Voices } from './Logo'

const COLORS = { Green: '#0c5f4c', Wine: '#7a2038', Navy: '#1f3a6e', Rust: '#a8431b', Black: '#1c1c1c' }
const MAX_WEBSITES = 10

/** 'https://www.example.com/shop' becomes 'example.com'. Empty if it is not a website address. */
function toSite(typed: string): string {
  try {
    const { host, hostname } = new URL(typed.includes('://') ? typed.trim() : `https://${typed.trim()}`)
    return /^localhost$|\.[a-z][a-z0-9-]*$/.test(hostname) ? host.replace(/^www\./, '') : ''
  } catch {
    return ''
  }
}

type Props = {
  id: string
  demo: boolean
  agent: AgentInput
  set: <K extends keyof AgentInput>(key: K, value: AgentInput[K]) => void
}

export function WebsiteSettings({ id, demo, agent, set }: Props) {
  const [typed, setTyped] = useState('')
  const [problem, setProblem] = useState('')
  const [copied, setCopied] = useState('')
  const code = `<script src="${location.origin}/widget.js"\n  data-agent="${id}" async></script>`

  function add() {
    const site = toSite(typed)
    if (!site) return setProblem('Enter a website address such as example.com.')
    if (!agent.websites.includes(site)) set('websites', [...agent.websites, site])
    setTyped('')
    setProblem('')
  }

  function addOnEnter(event: KeyboardEvent) {
    if (event.key !== 'Enter') return
    event.preventDefault() // Enter would otherwise save the agent
    add()
  }

  async function copy() {
    try {
      await navigator.clipboard.writeText(code)
      setCopied('Copied')
    } catch {
      setCopied('Select the code above and copy it.')
    }
  }

  return (
    <>
      {demo && <p>You can try these settings, but the button of a demo agent does not work on real websites.</p>}
      <div className="field">
        <label htmlFor="site"><b>Allowed websites</b></label>
        <small>The button works only on these sites, with or without www.</small>
        {!!agent.websites.length && (
          <ul className="sites">
            {agent.websites.map((site) => (
              <li key={site}>
                {site}
                <button type="button" aria-label={`Remove ${site}`} onClick={() => set('websites', agent.websites.filter((s) => s !== site))}>Remove</button>
              </li>
            ))}
          </ul>
        )}
        {agent.websites.length < MAX_WEBSITES && (
          <div className="add">
            <input id="site" value={typed} onChange={(e) => setTyped(e.target.value)} onKeyDown={addOnEnter} placeholder="example.com" inputMode="url" autoCapitalize="none" spellCheck={false} />
            <button type="button" className="btn quiet" onClick={add}>Add website</button>
          </div>
        )}
        {problem && <p className="error" role="alert">{problem}</p>}
      </div>

      <div className="pair">
        <label>
          <b>Calls per day</b>
          <small>From all visitors together.</small>
          <input type="number" min={1} max={1000} required value={agent.calls_per_day || ''} onChange={(e) => set('calls_per_day', e.target.valueAsNumber || 0)} />
        </label>
        <label>
          <b>Calls per hour, each visitor</b>
          <small>So one person can’t use them all.</small>
          <input type="number" min={1} max={100} required value={agent.visitor_calls_per_hour || ''} onChange={(e) => set('visitor_calls_per_hour', e.target.valueAsNumber || 0)} />
        </label>
      </div>

      <div className="field" role="group" aria-labelledby="colour">
        <b id="colour">Button colour</b>
        <small>Match it to your own brand.</small>
        <div className="swatches">
          {Object.entries(COLORS).map(([name, color]) => (
            <button key={color} type="button" aria-label={name} aria-pressed={agent.button_color === color} style={{ background: color }} onClick={() => set('button_color', color)} />
          ))}
        </div>
      </div>

      <div className="field">
        <b>Code for your website</b>
        <small>Paste it just before &lt;/body&gt; on each page that should have the button.</small>
        <pre>{code}</pre>
        <div className="add">
          <button type="button" className="btn quiet" onClick={copy}>Copy code</button>
          <span className="soft" role="status">{copied}</span>
        </div>
      </div>
    </>
  )
}

export function WebsitePreview({ agent }: { agent: AgentInput }) {
  return (
    <section className="preview" aria-label="How the button looks on a website">
      <p>{agent.websites[0] ?? 'yourwebsite.com'}</p>
      <h2>{agent.name}</h2>
      <span /><span /><span />
      <div className="launcher" lang={agent.language} style={{ background: agent.button_color }}><Voices />{LANGUAGES[agent.language].button}</div>
    </section>
  )
}
