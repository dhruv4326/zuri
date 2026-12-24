import { useEffect, useRef, useState } from 'react'

/** One moment of a call: how loud the agent and the caller are, from 0 to 1. `later` is not reached yet. */
export type Moment = { agent: number; caller: number; later?: boolean }

function bar(x: number, middle: number, size: number, width: number, up: boolean) {
  const r = width / 2
  const straight = Math.max(0, size - r).toFixed(1)
  return up
    ? `M${x} ${middle - 1.5}v-${straight}a${r} ${r} 0 0 1 ${width} 0v${straight}z`
    : `M${x} ${middle + 1.5}v${straight}a${r} ${r} 0 0 0 ${width} 0v-${straight}z`
}

/** Draws a call as sound: the agent's voice rises, the caller's falls, and the gaps are silence. */
export default function CallLine({ height, step, moments }: { height: number; step: number; moments: (count: number) => Moment[] }) {
  const box = useRef<HTMLDivElement>(null)
  const [width, setWidth] = useState(0)
  useEffect(() => {
    const watch = new ResizeObserver(([entry]) => setWidth(entry.contentRect.width))
    watch.observe(box.current!)
    return () => watch.disconnect()
  }, [])

  const middle = height / 2
  const thick = step * 0.58
  const d = { silence: '', agent: '', caller: '', agentLater: '', callerLater: '' }
  if (width)
    moments(Math.floor(width / step)).forEach(({ agent, caller, later }, i) => {
      const x = +(i * step).toFixed(1)
      if (!agent && !caller) d.silence += `M${x} ${middle - 0.75}h${thick}v1.5h-${thick}z`
      if (agent) d[later ? 'agentLater' : 'agent'] += bar(x, middle, Math.max(3, agent * (middle - 3)), thick, true)
      if (caller) d[later ? 'callerLater' : 'caller'] += bar(x, middle, Math.max(3, caller * (middle - 3)), thick, false)
    })

  return (
    <div ref={box} className="line" style={{ height }} aria-hidden="true">
      <svg width={width} height={height}>
        <path fill="#b9c7c2" d={d.silence} />
        <path fill="#c4d9d2" d={d.agentLater} />
        <path fill="#f0dcc0" d={d.callerLater} />
        <path fill="var(--pine)" d={d.agent} />
        <path fill="var(--amber)" d={d.caller} />
      </svg>
    </div>
  )
}
