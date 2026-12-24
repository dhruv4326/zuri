import type { Sound } from './callData'

export type Language = 'en' | 'hi'
export type AgentInput = {
  name: string
  language: Language
  voice: string
  greeting: string
  instructions: string
  websites: string[]
  calls_per_day: number
  visitor_calls_per_hour: number
  button_color: string
}
export type Agent = AgentInput & { id: string }
export type ListedAgent = Agent & { calls_this_week: number; last_call: Sound | null }
export type Voice = { id: string; gender: 'female' | 'male' }

export const LANGUAGES: Record<Language, { label: string; greeting: string; button: string }> = {
  en: { label: 'English', greeting: 'Hello! How can I help you today?', button: 'Talk to us' },
  hi: { label: 'Hindi', greeting: 'नमस्ते! बताइए, मैं आपकी कैसे मदद करूँ?', button: 'हमसे बात करें' },
}

export const voiceName = (id: string) => id[0].toUpperCase() + id.slice(1)
