import { useEffect, useState } from 'react'
import { api } from './api'
import Logo from './Logo'

export default function SignIn({ onSignedIn }: { onSignedIn: () => void }) {
  const [options, setOptions] = useState<{ google: boolean; dev: boolean }>()
  const [error, setError] = useState(() =>
    new URLSearchParams(location.search).has('signin') ? 'Google sign-in did not finish. Try again.' : '',
  )

  useEffect(() => {
    if (location.search) history.replaceState(null, '', location.pathname)
    api<{ google: boolean; dev: boolean }>('/auth/options').then(setOptions, (e: Error) => setError(e.message))
  }, [])

  async function devSignIn() {
    try {
      await api('/auth/dev', 'POST')
      onSignedIn()
    } catch (e) {
      setError((e as Error).message)
    }
  }

  return (
    <main className="signin">
      <figure className="call" aria-label="Example call between a shop's agent and a caller">
        <p className="agent">Hello, Rosewood Bakery.</p>
        <p className="caller">Are you open on Sunday?</p>
        <p className="agent">Yes, from nine until two.</p>
        <p className="caller">Can I order a cake?</p>
        <p className="agent">Of course. What’s the occasion?</p>
      </figure>
      <section className="enter">
        <Logo />
        <div>
          <h1>Give your website a voice</h1>
          <p>Write what your agent should know and how it should speak. Talk to it, then add it to your site. No code needed.</p>
          {error && <p className="error" role="alert">{error}</p>}
          {options?.google && <a className="button" href="/api/auth/google">Continue with Google</a>}
          {options?.dev && <button className="button plain" onClick={devSignIn}>Continue as test user</button>}
          {options && !options.google && !options.dev && <p className="error">Sign-in is not set up yet.</p>}
        </div>
      </section>
    </main>
  )
}
