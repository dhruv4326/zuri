import { useEffect, useRef, useState, type FormEvent } from 'react'
import { LANGUAGES, voiceName, type Agent, type AgentInput, type Language, type Voice } from './agents'
import { api } from './api'
import CallPanel from './CallPanel'
import CallTable from './CallTable'
import KnowledgeTab from './KnowledgeTab'
import { Link, navigate, useUnsaved } from './router'
import { WebsitePreview, WebsiteSettings } from './WebsiteTab'

const EMPTY: AgentInput = {
  name: '',
  language: 'en',
  voice: 'priya',
  greeting: LANGUAGES.en.greeting,
  instructions: '',
  websites: [],
  calls_per_day: 20,
  visitor_calls_per_hour: 5,
  button_color: '#0c5f4c',
}
const FIELDS = Object.keys(EMPTY) as (keyof AgentInput)[]
const TABS = { setup: 'Setup', knowledge: 'Knowledge', website: 'Website', calls: 'Calls' }
type Tab = keyof typeof TABS

const EXAMPLE = `You answer calls for Rosewood Bakery in Pune.

Opening hours: 9 am to 8 pm, Sunday until 2 pm.
Cakes need one day's notice and start at ₹600.

If someone wants to order, tell them to visit the shop.
If you don't know something, say so.`

/** `id` is missing for a new agent. */
export default function AgentEditor({ id, demo, onCall }: { id?: string; demo: boolean; onCall: () => void }) {
  const [tab, setTab] = useState<Tab>('setup')
  const [saved, setSaved] = useState<AgentInput | undefined>(id ? undefined : EMPTY)
  const [agent, setAgent] = useState<AgentInput>(EMPTY)
  const [voices, setVoices] = useState<Voice[]>([])
  const [error, setError] = useState('')
  const [status, setStatus] = useState('')
  const [busy, setBusy] = useState(false)
  const confirmDelete = useRef<HTMLDialogElement>(null)

  const changed = !!saved && FIELDS.some((key) => String(agent[key]) !== String(saved[key]))
  const [drafting, setDrafting] = useState(false)
  useUnsaved(changed || drafting)

  useEffect(() => {
    const failed = (e: Error) => setError(e.message)
    api<Voice[]>('/agents/voices').then(setVoices, failed)
    if (id)
      api<Agent>(`/agents/${id}`).then((loaded) => {
        setAgent(loaded)
        setSaved(loaded)
      }, failed)
  }, [id])

  function set<K extends keyof AgentInput>(key: K, value: AgentInput[K]) {
    setStatus('')
    setAgent((now) => ({ ...now, [key]: value }))
  }

  function setLanguage(language: Language) {
    setStatus('')
    // Switch the greeting too, unless the person has written their own.
    setAgent((now) => ({
      ...now,
      language,
      greeting: now.greeting === LANGUAGES[now.language].greeting ? LANGUAGES[language].greeting : now.greeting,
    }))
  }

  async function run(action: () => Promise<void>) {
    setBusy(true)
    setError('')
    setStatus('')
    try {
      await action()
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  function save(event: FormEvent) {
    event.preventDefault()
    // The browser checks only the fields on screen.
    if (tab !== 'setup' && ![agent.name, agent.greeting, agent.instructions].every((text) => text.trim())) {
      setTab('setup')
      setError('Fill in the name, greeting and instructions first.')
      return
    }
    void run(async () => {
      const result = await api<Agent>(id ? `/agents/${id}` : '/agents', id ? 'PUT' : 'POST', agent)
      if (!id) {
        navigate(`/agents/${result.id}`, true) // ready to be called
        return
      }
      setAgent(result)
      setSaved(result)
      setStatus('Saved')
    })
  }

  const remove = () =>
    run(async () => {
      confirmDelete.current?.close()
      await api(`/agents/${id}`, 'DELETE')
      navigate('/', true)
    })

  if (!saved)
    return (
      error && (
        <>
          <p className="error" role="alert">{error}</p>
          <p><Link href="/">All agents</Link></p>
        </>
      )
    )

  return (
    <>
      <Link className="crumb" href="/">All agents</Link>
      <div className="bar">
        <h1>{id ? saved.name : 'New agent'}</h1>
        <span className="soft" role="status">{status}</span>
        {!!saved.websites.length && <span className="live soft">On {saved.websites[0]}</span>}
        {((tab !== 'knowledge' && tab !== 'calls') || changed) && (
          <button className="btn" form="agent" disabled={busy || (!!id && !changed)}>{id ? 'Save changes' : 'Create agent'}</button>
        )}
      </div>
      {id && (
        <nav className="tabs" aria-label="Agent settings">
          {(Object.keys(TABS) as Tab[]).map((key) => (
            <button key={key} aria-current={tab === key ? 'page' : undefined} onClick={() => setTab(key)}>{TABS[key]}</button>
          ))}
        </nav>
      )}
      {error && <p className="error" role="alert">{error}</p>}

      {id && tab === 'calls' && <CallTable demo={demo} agent={id} />}
      <div className="columns" hidden={tab === 'calls'}>
        <form id="agent" onSubmit={save} hidden={tab === 'knowledge'}>
          <fieldset disabled={busy}>
            {tab === 'website' && id ? (
              <WebsiteSettings id={id} demo={demo} agent={agent} set={set} />
            ) : (
              <>
                <label>
                  <b>Name</b>
                  <input value={agent.name} onChange={(e) => set('name', e.target.value)} required pattern=".*\S.*" maxLength={60} placeholder="Rosewood Bakery" autoFocus={!id} />
                </label>
                <div className="pair">
                  <label>
                    <b>Language</b>
                    <select value={agent.language} onChange={(e) => setLanguage(e.target.value as Language)}>
                      {Object.entries(LANGUAGES).map(([key, { label }]) => <option key={key} value={key}>{label}</option>)}
                    </select>
                  </label>
                  <label>
                    <b>Voice</b>
                    <select value={agent.voice} onChange={(e) => set('voice', e.target.value)}>
                      {(['female', 'male'] as const).map((gender) => (
                        <optgroup key={gender} label={gender === 'female' ? 'Female' : 'Male'}>
                          {voices.filter((v) => v.gender === gender).map((v) => <option key={v.id} value={v.id}>{voiceName(v.id)}</option>)}
                        </optgroup>
                      ))}
                    </select>
                  </label>
                </div>
                <label>
                  <b>Greeting</b>
                  <small>The first thing callers hear.</small>
                  <textarea lang={agent.language} rows={2} value={agent.greeting} onChange={(e) => set('greeting', e.target.value)} required maxLength={300} />
                </label>
                <label>
                  <b>Instructions</b>
                  <small>What your agent should know and do. Write it as you would for a new colleague.</small>
                  <textarea rows={14} value={agent.instructions} onChange={(e) => set('instructions', e.target.value)} required maxLength={8000} placeholder={EXAMPLE} />
                </label>
                {id && <div><button type="button" className="btn text" onClick={() => confirmDelete.current?.showModal()}>Delete this agent</button></div>}
              </>
            )}
          </fieldset>
        </form>
        {id && <div hidden={tab !== 'knowledge'}><KnowledgeTab id={id} demo={demo} onDraft={setDrafting} /></div>}
        {tab === 'website' && <WebsitePreview agent={agent} />}
        {/* Stays in place behind the Website tab, so opening it does not cut off a test call. */}
        <div className={id ? 'beside ready' : 'beside'} hidden={tab === 'website'}><CallPanel id={id} agent={agent} changed={changed} onCall={onCall} /></div>
      </div>

      <dialog ref={confirmDelete} aria-labelledby="delete-title">
        <h2 id="delete-title">Delete {saved.name}?</h2>
        <p>Its instructions, knowledge and past calls will be gone for good{saved.websites.length ? ', and its button will stop working on your website' : ''}.</p>
        <div>
          <button className="btn quiet" autoFocus onClick={() => confirmDelete.current?.close()}>Keep it</button>
          <button className="btn end" onClick={remove}>Delete agent</button>
        </div>
      </dialog>
    </>
  )
}
