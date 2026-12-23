import { useState } from 'react'
import AgentEditor from './AgentEditor'
import AgentList from './AgentList'
import { api } from './api'
import Logo from './Logo'
import { Link, navigate, usePath } from './router'

export type Me = { name: string; email: string; picture_url: string | null; organization: string }

export default function Dashboard({ me, onSignedOut }: { me: Me; onSignedOut: () => void }) {
  const [error, setError] = useState('')
  const path = usePath()
  const agent = path.match(/^\/agents\/(new|[0-9a-f-]{36})$/)?.[1]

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
    <>
      <header className="top">
        <Link className="home" href="/" aria-label="Zuri, all agents"><Logo /></Link>
        <span className="workspace">{me.organization}</span>
        <span className="person">
          {me.picture_url && <img src={me.picture_url} alt="" width="32" height="32" referrerPolicy="no-referrer" />}
          <span>{me.email}</span>
        </span>
        <button className="button plain" onClick={signOut}>Sign out</button>
      </header>
      {error && <p className="error banner" role="alert">{error}</p>}
      {agent ? <AgentEditor key={agent} id={agent === 'new' ? undefined : agent} /> : <AgentList />}
    </>
  )
}
