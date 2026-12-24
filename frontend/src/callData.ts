import type { Moment } from './CallLine'

export type Sound = { agent_sound: number[]; caller_sound: number[] }
export type ListedCall = Sound & {
  id: string
  agent_id: string
  agent_name: string
  website: string | null
  started_at: string
  seconds: number
  reply_seconds: number | null
}
export type Call = ListedCall & {
  language: 'en' | 'hi'
  cost: number | null
  turns: { who: 'agent' | 'caller'; text: string; start: number; end: number }[]
}

export const PAGE = 50 // the API sends this many at a time

export const clock = (seconds: number) => `${Math.floor(seconds / 60)}:${String(Math.floor(seconds % 60)).padStart(2, '0')}`
export const wait = (seconds: number | null) => (seconds === null ? 'None' : `${seconds.toFixed(1)} s`)

export function when(started: string): string {
  const date = new Date(started)
  const day = (d: Date) => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime()
  const ago = Math.round((day(new Date()) - day(date)) / 86_400_000)
  const name = ago === 0 ? 'Today' : ago === 1 ? 'Yesterday' : date.toLocaleDateString('en-IN', { day: 'numeric', month: 'long' })
  return `${name}, ${date.toLocaleTimeString('en-IN', { hour: 'numeric', minute: '2-digit' })}`
}

/** Fits a saved call to the bars there is room for, the loudest one at full height. `played` is how much of it has been
 *  replayed, from 0 to 1. */
export function drawn({ agent_sound, caller_sound }: Sound, played = 1) {
  return (count: number): Moment[] => {
    const loud = (levels: number[], i: number) => {
      const from = Math.floor((i / count) * levels.length)
      const to = Math.max(from + 1, Math.floor(((i + 1) / count) * levels.length))
      return levels.slice(from, to).reduce((sum, level) => sum + level, 0) / (to - from)
    }
    const bars = Array.from({ length: count }, (_, i) => ({ agent: loud(agent_sound, i), caller: loud(caller_sound, i) }))
    const loudest = Math.max(1, ...bars.map((bar) => Math.max(bar.agent, bar.caller)))
    return bars.map(({ agent, caller }, i) => ({ agent: agent / loudest, caller: caller / loudest, later: (i + 0.5) / count > played }))
  }
}
