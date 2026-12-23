export type Language = 'en' | 'hi'
export type AgentInput = { name: string; language: Language; voice: string; greeting: string; instructions: string }
export type Agent = AgentInput & { id: string }
export type Voice = { id: string; gender: 'female' | 'male' }

export const LANGUAGES: Record<Language, { label: string; greeting: string }> = {
  en: { label: 'English', greeting: 'Hello! How can I help you today?' },
  hi: { label: 'Hindi', greeting: 'नमस्ते! बताइए, मैं आपकी कैसे मदद करूँ?' },
}

export const voiceName = (id: string) => id[0].toUpperCase() + id.slice(1)
