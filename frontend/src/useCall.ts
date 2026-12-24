import { useEffect, useRef, useState } from 'react'
import type { LocalAudioTrack, RemoteAudioTrack, Room } from 'livekit-client'
import type { Language } from './agents'
import { api, ApiError } from './api'
import type { Moment } from './CallLine'
import { WORDS } from './words'

export type CallState = 'idle' | 'connecting' | 'initializing' | 'listening' | 'thinking' | 'speaking'
export type Turn = { id: string; who: 'agent' | 'caller'; text: string }

export type Call = ReturnType<typeof useCall>

const AGENT_WAIT_MS = 20_000
const MOMENT_MS = 300 // one bar of the call line

/** How loud it is right now, from 0 (silence) to 1 (loud speech). The curve keeps quiet speech visible. */
function loudness(analyser: AnalyserNode): number {
  const samples = new Float32Array(analyser.fftSize)
  analyser.getFloatTimeDomainData(samples)
  const power = samples.reduce((sum, sample) => sum + sample * sample, 0) / samples.length
  const level = Math.min(1, Math.sqrt(power) * 2.5) ** 0.6
  return level < 0.08 ? 0 : level
}

type Options = {
  /** Sent when the call starts. */
  body?: unknown
  /** The language of the messages. */
  ui?: Language
  onStart?: () => void
}

/** A call to one agent. `path` is the address that gives out the pass for it. */
export function useCall(path: string, { body, ui = 'en', onStart }: Options = {}) {
  const words = WORDS[ui]
  const [state, setState] = useState<CallState>('idle')
  const [turns, setTurns] = useState<Turn[]>([])
  const [muted, setMuted] = useState(false)
  const [seconds, setSeconds] = useState(0)
  const [error, setError] = useState('')
  const attempt = useRef(0) // events from an earlier call are ignored
  const room = useRef<Room>(undefined)
  const sound = useRef<Moment[]>([])
  const inCall = state !== 'idle'

  function reason(e: unknown): string {
    const name = e instanceof Error ? e.name : ''
    if (name === 'NotAllowedError' || name === 'SecurityError') return words.blocked
    if (name === 'NotFoundError') return words.noMicrophone
    return e instanceof ApiError ? e.message : words.failed
  }

  useEffect(() => {
    if (!inCall) return
    const timer = setInterval(() => setSeconds((s) => s + 1), 1000)
    return () => clearInterval(timer)
  }, [inCall])

  function end(message = '') {
    attempt.current++
    void room.current?.disconnect()
    room.current = undefined
    setState('idle')
    setError(message)
  }

  useEffect(
    () => () => {
      attempt.current++
      void room.current?.disconnect()
    },
    [],
  )

  async function start() {
    const mine = ++attempt.current
    const current = () => attempt.current === mine
    setState('connecting')
    setTurns([])
    setSeconds(0)
    setMuted(false)
    setError('')
    sound.current = []

    let microphone: MediaStreamTrack | undefined
    let joined: Room | undefined
    try {
      // The microphone first: if it is blocked, no call is used up.
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      })
      microphone = stream.getAudioTracks()[0]
      if (!current()) return microphone.stop()

      const { Room, RoomEvent, Track, createAudioAnalyser } = await import('livekit-client')
      const { url, token } = await api<{ url: string; token: string }>(path, 'POST', body)
      onStart?.()
      if (!current()) return microphone.stop()

      // How loud each side is, for the call line. Each moment is the average of its readings.
      const meters = new Map<'agent' | 'caller', ReturnType<typeof createAudioAnalyser>>()
      const listen = (who: 'agent' | 'caller', track: LocalAudioTrack | RemoteAudioTrack) =>
        meters.set(who, createAudioAnalyser(track))
      let moment = 0
      let readings = 0
      const measuring = setInterval(() => {
        if (!current()) return clearInterval(measuring)
        const now = Math.floor(performance.now() / MOMENT_MS)
        if (now !== moment) {
          moment = now
          readings = 0
          sound.current = [...sound.current.slice(-399), { agent: 0, caller: 0 }]
        }
        const latest = sound.current.at(-1)!
        readings++
        for (const [who, meter] of meters) latest[who] += (loudness(meter.analyser) - latest[who]) / readings
      }, 50)

      joined = new Room()
      room.current = joined
      const wait = setTimeout(() => current() && end(words.noAnswer), AGENT_WAIT_MS)
      joined
        .on(RoomEvent.TrackSubscribed, (track) => {
          if (track.kind !== Track.Kind.Audio) return
          document.body.append(track.attach())
          listen('agent', track as RemoteAudioTrack)
        })
        .on(RoomEvent.TrackUnsubscribed, (track) => track.detach().forEach((element) => element.remove()))
        .on(RoomEvent.ParticipantAttributesChanged, (changed) => {
          if (changed['zuri.problem']) end(words.speechDown)
          const next = changed['lk.agent.state']
          if (!next || !current()) return
          clearTimeout(wait)
          setState(next as CallState)
        })
        .on(RoomEvent.Disconnected, () => {
          clearTimeout(wait)
          meters.forEach((meter) => void meter.cleanup())
          microphone?.stop()
          if (current()) end()
        })
      // What both sides say. A later stream with the same segment id replaces the earlier text.
      joined.registerTextStreamHandler('lk.transcription', async (reader, speaker) => {
        const id = reader.info.attributes?.['lk.segment_id'] ?? reader.info.id
        const who = speaker.identity === joined!.localParticipant.identity ? 'caller' : 'agent'
        let text = ''
        try {
          for await (const chunk of reader) {
            text += chunk
            if (!current()) return
            const turn: Turn = { id, who, text }
            setTurns((all) => (all.some((t) => t.id === id) ? all.map((t) => (t.id === id ? turn : t)) : [...all, turn]))
          }
        } catch {
          // The call ended mid-sentence. The words so far stay on screen.
        }
      })

      await joined.connect(url, token)
      await joined.startAudio()
      const sent = await joined.localParticipant.publishTrack(microphone, { source: Track.Source.Microphone })
      if (sent.audioTrack) listen('caller', sent.audioTrack)
    } catch (e) {
      microphone?.stop()
      void joined?.disconnect()
      if (current()) end(reason(e))
    }
  }

  async function toggleMute() {
    await room.current?.localParticipant.setMicrophoneEnabled(muted)
    setMuted(!muted)
  }

  return { state, inCall, turns, muted, seconds, error, sound, start, end: () => end(), toggleMute }
}
