import { useState } from 'react'
import { api } from './api'
import Logo from './Logo'

export type Me = { name: string; email: string; picture_url: string | null; organization: string }

export default function Dashboard({ me, onSignedOut }: { me: Me; onSignedOut: () => void }) {
  const [error, setError] = useState('')

  async function signOut() {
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
        <Logo />
        <span className="workspace">{me.organization}</span>
        <span className="person">
          {me.picture_url && <img src={me.picture_url} alt="" width="32" height="32" referrerPolicy="no-referrer" />}
          <span>{me.email}</span>
        </span>
        <button className="button plain" onClick={signOut}>Sign out</button>
      </header>
      <main className="page">
        {error && <p className="error" role="alert">{error}</p>}
        <h1>Agents</h1>
        <div className="empty">
          <p className="bubble">Hello. You haven’t made an agent yet.</p>
          <p>Your agents will be listed here. Creating them is the next part of Zuri being built.</p>
        </div>
      </main>
    </>
  )
}
