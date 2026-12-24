import { useEffect, useRef, useState } from 'react'
import type { Room } from 'livekit-client'
import { api } from './api'

export type CallState = 'idle' | 'connecting' | 'initializing' | 'listening' | 'thinking' | 'speaking'
export type Turn = { id: string; who: 'agent' | 'caller'; text: string }

const AGENT_WAIT_MS = 20_000

function reason(e: unknown): string {
  const name = e instanceof Error ? e.name : ''
  if (name === 'NotAllowedError' || name === 'SecurityError')
    return 'Your microphone is blocked. Allow it from the icon in the address bar, then call again.'
  if (name === 'NotFoundError') return 'No microphone was found. Connect one, then call again.'
  return e instanceof Error ? e.message : 'The call could not start. Try again.'
}

export function useCall(agentId: string | undefined) {
  const [state, setState] = useState<CallState>('idle')
  const [turns, setTurns] = useState<Turn[]>([])
  const [muted, setMuted] = useState(false)
  const [seconds, setSeconds] = useState(0)
  const [error, setError] = useState('')
  const attempt = useRef(0) // events from an earlier call are ignored
  const room = useRef<Room>(undefined)
  const inCall = state !== 'idle'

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

    let microphone: MediaStreamTrack | undefined
    let joined: Room | undefined
    try {
      // The microphone first: if it is blocked, no call is used up.
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      })
      microphone = stream.getAudioTracks()[0]
      if (!current()) return microphone.stop()

      const { Room, RoomEvent, Track } = await import('livekit-client')
      const { url, token } = await api<{ url: string; token: string }>(`/agents/${agentId}/call`, 'POST')
      if (!current()) return microphone.stop()

      joined = new Room()
      room.current = joined
      const wait = setTimeout(() => current() && end('The agent did not answer. Try again in a minute.'), AGENT_WAIT_MS)
      joined
        .on(RoomEvent.TrackSubscribed, (track) => {
          if (track.kind === Track.Kind.Audio) document.body.append(track.attach())
        })
        .on(RoomEvent.TrackUnsubscribed, (track) => track.detach().forEach((element) => element.remove()))
        .on(RoomEvent.ParticipantAttributesChanged, (changed) => {
          if (changed['zuri.problem']) end('The speech service is not working right now, so the call ended. Try again later.')
          const next = changed['lk.agent.state']
          if (!next || !current()) return
          clearTimeout(wait)
          setState(next as CallState)
        })
        .on(RoomEvent.Disconnected, () => {
          clearTimeout(wait)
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
      await joined.localParticipant.publishTrack(microphone, { source: Track.Source.Microphone })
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

  return { state, inCall, turns, muted, seconds, error, start, end: () => end(), toggleMute }
}
