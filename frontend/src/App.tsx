import { useCallback, useEffect, useState } from 'react'
import { api, ApiError } from './api'
import Dashboard, { type Me } from './Dashboard'
import SignIn from './SignIn'

export default function App() {
  const [me, setMe] = useState<Me | null>() // undefined while loading, null when signed out
  const [error, setError] = useState('')

  const load = useCallback(async () => {
    setError('')
    try {
      setMe(await api<Me>('/me'))
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) setMe(null)
      else setError((e as Error).message)
    }
  }, [])
  useEffect(() => void load(), [load])

  if (error)
    return (
      <main className="notice">
        <p role="alert">{error}</p>
        <button className="button" onClick={load}>Try again</button>
      </main>
    )
  if (me === undefined) return null
  return me ? <Dashboard me={me} onSignedOut={() => setMe(null)} /> : <SignIn onSignedIn={load} />
}
