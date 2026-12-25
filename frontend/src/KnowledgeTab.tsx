import { useEffect, useRef, useState, type ChangeEvent, type FormEvent } from 'react'
import { api, upload } from './api'

type Source = { id: string; title: string; answer: string | null; pages: number | null; created_at: string }
type Draft = { id?: string; question: string; answer: string }

const MAX_PDF_BYTES = 5 * 1024 * 1024

function day(created: string): string {
  const days = Math.round((new Date().setHours(0, 0, 0, 0) - new Date(created).setHours(0, 0, 0, 0)) / 86_400_000)
  if (days < 1) return 'today'
  return days === 1 ? 'yesterday' : `on ${new Date(created).toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric' })}`
}

/** Unlike the other tabs, changes here are saved at once. `onDraft` says whether a question is half written. */
export default function KnowledgeTab({ id, demo, onDraft }: { id: string; demo: boolean; onDraft: (drafting: boolean) => void }) {
  const [sources, setSources] = useState<Source[]>()
  const [draft, setDraft] = useState<Draft>()
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const [status, setStatus] = useState('')
  const picker = useRef<HTMLInputElement>(null)
  const path = `/agents/${id}/knowledge`

  useEffect(() => {
    api<Source[]>(path).then(setSources, (e: Error) => setError(e.message))
  }, [path])
  useEffect(() => onDraft(!!draft), [draft, onDraft])

  function write(next: Draft) {
    setError('')
    setStatus('')
    setDraft(next)
  }

  async function run(doing: string, done: string, action: () => Promise<void>) {
    setBusy(doing)
    setError('')
    setStatus('')
    try {
      await action()
      setStatus(done)
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy('')
    }
  }

  function addPdf(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0]
    event.target.value = '' // so the same file can be chosen again
    if (!file) return
    if (file.size > MAX_PDF_BYTES) {
      setStatus('')
      return setError('This PDF is too big. The limit is 5 MB.')
    }
    void run(`Reading ${file.name}`, `Added ${file.name}`, async () => {
      const source = await upload<Source>(`${path}/pdf?name=${encodeURIComponent(file.name)}`, file)
      setSources((all) => [...(all ?? []), source])
    })
  }

  function save(event: FormEvent) {
    event.preventDefault()
    if (!draft) return
    const { id: editing, ...entry } = draft
    void run('Saving', 'Saved', async () => {
      const source = await api<Source>(`${path}/question${editing ? `/${editing}` : ''}`, editing ? 'PUT' : 'POST', entry)
      setSources((all = []) => (editing ? all.map((s) => (s.id === editing ? source : s)) : [...all, source]))
      setDraft(undefined)
    })
  }

  const remove = (source: Source) =>
    run('Removing', `Removed ${source.title}`, async () => {
      await api(`${path}/${source.id}`, 'DELETE')
      setSources((all) => all?.filter((s) => s.id !== source.id))
      if (draft?.id === source.id) setDraft(undefined)
    })

  const form = draft && (
    <form className="draft" onSubmit={save}>
      <label>
        <b>Question</b>
        <input value={draft.question} onChange={(e) => setDraft({ ...draft, question: e.target.value })} required pattern=".*\S.*" maxLength={200} placeholder="Do you make wedding cakes?" autoFocus />
      </label>
      <label>
        <b>Answer</b>
        <textarea rows={3} value={draft.answer} onChange={(e) => setDraft({ ...draft, answer: e.target.value })} required maxLength={1000} placeholder="Yes, with two weeks’ notice. Prices start at 4,000 rupees." />
      </label>
      <div className="add">
        <button className="btn" disabled={!!busy}>{draft.id ? 'Save answer' : 'Add answer'}</button>
        <button type="button" className="btn quiet" onClick={() => setDraft(undefined)}>Cancel</button>
      </div>
    </form>
  )

  return (
    <div className="knowledge">
      <p>Your agent looks things up here when the instructions don’t cover a question.</p>
      {!!sources?.length && (
        <ul className="sources">
          {sources.map((source) =>
            draft?.id === source.id ? (
              <li key={source.id}>{form}</li>
            ) : (
              <li key={source.id}>
                <div>
                  <b>{source.title}</b>
                  <small>{source.answer ?? `${source.pages} ${source.pages === 1 ? 'page' : 'pages'}, added ${day(source.created_at)}`}</small>
                </div>
                {source.answer !== null && (
                  <button className="btn quiet" disabled={!!busy || !!draft} aria-label={`Edit ${source.title}`} onClick={() => write({ id: source.id, question: source.title, answer: source.answer! })}>Edit</button>
                )}
                <button className="btn quiet" disabled={!!busy} aria-label={`Remove ${source.title}`} onClick={() => remove(source)}>Remove</button>
              </li>
            ),
          )}
        </ul>
      )}
      {draft && !draft.id && form}
      {!draft && sources && (
        <div className="add">
          <input ref={picker} type="file" accept="application/pdf,.pdf" hidden onChange={addPdf} />
          {!demo && <button className="btn" disabled={!!busy} onClick={() => picker.current?.click()}>Add a PDF</button>}
          <button className={demo ? 'btn' : 'btn quiet'} disabled={!!busy} onClick={() => write({ question: '', answer: '' })}>Add a question and answer</button>
        </div>
      )}
      {demo && <p className="soft">With an account you can add PDFs too.</p>}
      <p className="soft" role="status">{busy ? `${busy}…` : status}</p>
      {error && <p className="error" role="alert">{error}</p>}
    </div>
  )
}
