import { useEffect, useState } from 'react'
import { api } from './api'
import CallLine, { type Moment } from './CallLine'
import Logo from './Logo'

const SAMPLE = [
  { who: 'agent', text: 'Hello, Rosewood Bakery. How can I help?', from: 0.4, to: 3.0 },
  { who: 'caller', text: 'Do you have eggless cakes?', from: 3.8, to: 5.6 },
  { who: 'agent', text: 'Yes. They start at 700 rupees for half a kilo, and we need one day’s notice.', from: 6.8, to: 12.7 },
  { who: 'caller', text: 'Can you deliver tomorrow evening?', from: 13.5, to: 15.3 },
  { who: 'agent', text: 'Yes, within 5 kilometres of the shop, for 50 rupees.', from: 16.5, to: 20.2 },
] as const
const LENGTH = 20.8
const SPEED = 1.9 // the sample plays faster than people speak

const SHORT = [
  { who: 'agent', from: 0.4, to: 3 },
  { who: 'caller', from: 3.8, to: 5.3 },
  { who: 'agent', from: 7.4, to: 12.4 },
] as const

/** Speech-like heights for a call that was never recorded. */
function shape(turns: readonly { who: 'agent' | 'caller'; from: number; to: number }[], length: number, now = Infinity) {
  return (count: number): Moment[] =>
    Array.from({ length: count }, (_, i) => {
      const t = ((i + 0.5) / count) * length
      const turn = turns.find((u) => t >= u.from && t <= u.to)
      const moment: Moment = { agent: 0, caller: 0, later: t > now }
      if (turn) {
        const noise = Math.abs(Math.sin((i + turn.from * 9) * 127.1) * 43758.5453) % 1
        const edge = Math.min(1, (t - turn.from) / 0.25 + 0.3, (turn.to - t) / 0.25 + 0.3)
        moment[turn.who] = (0.3 + 0.7 * Math.abs(Math.sin(t * 4.3 + turn.from))) * (0.45 + 0.55 * noise) * edge
      }
      return moment
    })
}

const testCall = shape(SHORT, 12.8)

function SampleCall() {
  const [now, setNow] = useState(() => (matchMedia('(prefers-reduced-motion: reduce)').matches ? LENGTH : 0))
  const [run, setRun] = useState(0)

  useEffect(() => {
    if (!run && matchMedia('(prefers-reduced-motion: reduce)').matches) return
    const started = performance.now()
    let frame = requestAnimationFrame(function step(time) {
      const next = Math.max(0, ((time - started) / 1000) * SPEED)
      setNow(next)
      if (next < LENGTH) frame = requestAnimationFrame(step)
    })
    return () => cancelAnimationFrame(frame)
  }, [run])

  const reached = SAMPLE.filter((turn) => turn.from <= now).length - 1
  const captions = (who: 'agent' | 'caller') => {
    const mine = SAMPLE.map((turn, i) => ({ ...turn, i, column: Math.floor((turn.from / LENGTH) * 100) + 1 })).filter((t) => t.who === who)
    return mine.map((turn, k) => (
      <p
        key={turn.i}
        className={`${turn.i > reached ? 'wait' : ''} ${turn.i === reached || turn.i === reached - 1 ? 'current' : ''}`}
        style={{ gridColumn: `${turn.column} / ${mine[k + 1]?.column ?? 101}` }}
      >
        {turn.text}
      </p>
    ))
  }

  return (
    <figure className="sample" aria-label="A sample call between a bakery's agent and a caller">
      <div className="captions agent">{captions('agent')}</div>
      <CallLine height={150} step={7} moments={shape(SAMPLE, LENGTH, now)} />
      <div className="captions caller">{captions('caller')}</div>
      <figcaption>
        <span className="key">Agent</span>
        <span className="key caller">Caller</span>
        <button className="btn quiet" onClick={() => setRun((n) => n + 1)}>Replay the call</button>
      </figcaption>
    </figure>
  )
}

export default function Home({ onSignedIn }: { onSignedIn: () => void }) {
  const [options, setOptions] = useState<{ google: boolean; dev: boolean }>()
  const [opening, setOpening] = useState(false)
  const [error, setError] = useState(() =>
    new URLSearchParams(location.search).has('signin') ? 'Google sign-in did not finish. Try again.' : '',
  )

  useEffect(() => {
    if (location.search) history.replaceState(null, '', location.pathname)
    api<{ google: boolean; dev: boolean }>('/auth/options').then(setOptions, (e: Error) => setError(e.message))
  }, [])

  async function enter(how: '/demo' | '/auth/dev') {
    setError('')
    setOpening(true)
    try {
      await api(how, 'POST')
      onSignedIn()
    } catch (e) {
      setError((e as Error).message)
      setOpening(false)
    }
  }

  return (
    <div className="home">
      <header>
        <Logo />
        {options?.google && <a className="btn quiet" href="/api/auth/google">Sign in</a>}
      </header>
      <main>
        <section className="hero">
          <h1>Let customers talk to your website</h1>
          <div>
            <p>Write down what people ask you every day. Zuri turns it into a voice agent that answers on your site, in English or Hindi.</p>
            {error && <p className="error" role="alert">{error}</p>}
            <div className="enter">
              <button className="btn big" onClick={() => enter('/demo')} disabled={opening}>{opening ? 'Opening…' : 'Try the demo'}</button>
              {options?.google && <a className="btn big quiet" href="/api/auth/google">Continue with Google</a>}
              {options?.dev && <button className="btn big quiet" onClick={() => enter('/auth/dev')} disabled={opening}>Continue as test user</button>}
            </div>
            <p className="soft small">The demo needs no account. Call a sample agent, change what it says, and call again.</p>
          </div>
        </section>
        <SampleCall />
        <ol className="steps">
          <li>
            <h2>Write</h2>
            <p>Describe your business the way you would to a new colleague. No code, no flowcharts.</p>
            <div className="excerpt">Cakes need one day’s notice. <mark>Eggless cakes cost 100 rupees more.</mark> We deliver within 5 kilometres.</div>
          </li>
          <li>
            <h2>Test</h2>
            <p>Call your agent from the same page. Change a line, save, and call again.</p>
            <CallLine height={84} step={5} moments={testCall} />
          </li>
          <li>
            <h2>Add</h2>
            <p>Paste one line of code into your site. You choose which sites can use it and how many calls a day it takes.</p>
            <pre>{`<script src="${location.origin}/widget.js" data-agent="…" async></script>`}</pre>
          </li>
        </ol>
      </main>
      <footer>
        <span>Zuri, by Dhruv Saini</span>
        <a href="https://dhruvsaini.in">dhruvsaini.in</a>
      </footer>
    </div>
  )
}
