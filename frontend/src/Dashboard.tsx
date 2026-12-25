import { useState } from 'react'
import AgentEditor from './AgentEditor'
import AgentList from './AgentList'
import { api } from './api'
import CallPage from './CallPage'
import Calls from './Calls'
import Logo from './Logo'
import { Link, navigate, usePath } from './router'

export type Me = {
  name: string
  email: string
  picture_url: string | null
  organization: string
  calls_today: number
  calls_per_day: number
  demo: boolean
}

export default function Dashboard({ me, onSignedOut }: { me: Me; onSignedOut: () => void }) {
  const [error, setError] = useState('')
  const [callsToday, setCallsToday] = useState(me.calls_today)
  const path = usePath()
  const agent = path.match(/^\/agents\/(new|[0-9a-f-]{36})$/)?.[1]
  const call = path.match(/^\/calls\/([0-9a-f-]{36})$/)?.[1]
  const calls = path === '/calls' || !!call

  async function signOut() {
    if (!navigate('/')) return
    try {
      await api('/auth/sign-out', 'POST')
      onSignedOut()
    } catch (e) {
      setError((e as Error).message)
    }
  }

  return (
    <div className="app">
      <header className="rail">
        <Link className="brand" href="/" aria-label="Zuri, all agents"><Logo /></Link>
        <nav aria-label="Main">
          <Link href="/" aria-current={calls ? undefined : agent ? 'true' : 'page'}>
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3a3 3 0 0 0-3 3v5a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3zM5.5 11a6.5 6.5 0 0 0 13 0M12 17.5V21" /></svg>
            Agents
          </Link>
          <Link href="/calls" aria-current={call ? 'true' : calls ? 'page' : undefined}>
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 12h1M8 7v10M12 4v16M16 8v8M20 12h-1" /></svg>
            Calls
          </Link>
        </nav>
        <div className="usage">
          <label htmlFor="usage" className="num">{callsToday} of {me.calls_per_day} calls today</label>
          <progress id="usage" value={callsToday} max={me.calls_per_day} />
        </div>
        <div className="person">
          {me.picture_url ? <img src={me.picture_url} alt="" width="32" height="32" referrerPolicy="no-referrer" /> : <i aria-hidden="true">{me.name[0]}</i>}
          <span>
            <b title={me.email || undefined}>{me.name}</b>
            <button onClick={signOut}>{me.demo ? 'Leave the demo' : 'Sign out'}</button>
          </span>
        </div>
      </header>
      <main>
        {me.demo && (
          <p className="demo">
            <span>This demo is yours alone and lasts a day. Its agents and past calls are made up.</span>
            <a href="/api/auth/google">Sign in to keep your own</a>
          </p>
        )}
        {error && <p className="error" role="alert">{error}</p>}
        {agent ? (
          <AgentEditor key={agent} id={agent === 'new' ? undefined : agent} demo={me.demo} onCall={() => setCallsToday((n) => n + 1)} />
        ) : call ? (
          <CallPage key={call} id={call} />
        ) : calls ? (
          <Calls demo={me.demo} />
        ) : (
          <AgentList />
        )}
      </main>
    </div>
  )
}
