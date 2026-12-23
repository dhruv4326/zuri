import { useEffect, useRef, useState, type FormEvent } from 'react'
import { LANGUAGES, voiceName, type Agent, type AgentInput, type Language, type Voice } from './agents'
import { api } from './api'
import { Link, navigate, useUnsaved } from './router'

const EMPTY: AgentInput = { name: '', language: 'en', voice: 'priya', greeting: LANGUAGES.en.greeting, instructions: '' }

const EXAMPLE = `You answer calls for Rosewood Bakery in Pune.

Opening hours: 9 am to 8 pm, Sunday until 2 pm.
Cakes need one day's notice and start at ₹600.

If someone wants to order, ask for their name, phone number and pickup time.
If you don't know something, say so and offer a call back.`

/** `id` is missing for a new agent. */
export default function AgentEditor({ id }: { id?: string }) {
  const [saved, setSaved] = useState<AgentInput | undefined>(id ? undefined : EMPTY)
  const [agent, setAgent] = useState<AgentInput>(EMPTY)
  const [voices, setVoices] = useState<Voice[]>([])
  const [error, setError] = useState('')
  const [status, setStatus] = useState('')
  const [busy, setBusy] = useState(false)
  const confirmDelete = useRef<HTMLDialogElement>(null)

  const changed = !!saved && (Object.keys(EMPTY) as (keyof AgentInput)[]).some((key) => agent[key] !== saved[key])
  useUnsaved(changed)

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
    void run(async () => {
      const result = await api<Agent>(id ? `/agents/${id}` : '/agents', id ? 'PUT' : 'POST', agent)
      setAgent(result)
      setSaved(result)
      if (id) setStatus('Saved')
      else leave()
    })
  }

  const remove = () =>
    run(async () => {
      confirmDelete.current?.close()
      await api(`/agents/${id}`, 'DELETE')
      leave()
    })

  if (!saved)
    return (
      <main className="page">
        {error && (
          <>
            <p className="error" role="alert">{error}</p>
            <p><Link href="/">Back to agents</Link></p>
          </>
        )}
      </main>
    )

  return (
    <main className="editor">
      <form onSubmit={save}>
        <Link className="back" href="/">Back to agents</Link>
        <h1>{id ? saved.name : 'New agent'}</h1>

        <fieldset disabled={busy}>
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
            <small>The first thing your agent says when a call starts.</small>
            <textarea lang={agent.language} rows={2} value={agent.greeting} onChange={(e) => set('greeting', e.target.value)} required maxLength={300} />
          </label>

          <label>
            <b>Instructions</b>
            <small>What your agent should know, what it should do, and what it should avoid. Write it as you would for a new colleague.</small>
            <textarea rows={12} value={agent.instructions} onChange={(e) => set('instructions', e.target.value)} required maxLength={8000} placeholder={EXAMPLE} />
          </label>
        </fieldset>

        {error && <p className="error" role="alert">{error}</p>}
        <div className="actions">
          <button className="button" disabled={busy || (!!id && !changed)}>{id ? 'Save changes' : 'Create agent'}</button>
          <span role="status">{status}</span>
          {id && <button type="button" className="button danger" disabled={busy} onClick={() => confirmDelete.current?.showModal()}>Delete agent</button>}
        </div>
      </form>

      <aside className="call" aria-label="How a call starts">
        <p className="agent" lang={agent.language}>{agent.greeting || '…'}</p>
        <p className="speaker">{agent.name.trim() || 'Your agent'}, in {voiceName(agent.voice)}’s voice</p>
      </aside>

      <dialog ref={confirmDelete} aria-labelledby="delete-title">
        <h2 id="delete-title">Delete {saved.name}?</h2>
        <p>Its greeting and instructions will be gone for good.</p>
        <div className="actions">
          <button className="button danger" onClick={remove}>Delete agent</button>
          <button className="button plain" autoFocus onClick={() => confirmDelete.current?.close()}>Keep it</button>
        </div>
      </dialog>
    </main>
  )
}

/** Back to the list after the work is stored, so there is nothing left to warn about. */
function leave() {
  navigate('/', true)
}
