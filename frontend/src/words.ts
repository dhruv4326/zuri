import type { Language } from './agents'
import type { CallState } from './useCall'

type Words = {
  status: Record<Exclude<CallState, 'idle'>, string>
  agent: string
  you: string
  start: string
  again: string
  end: string
  mute: string
  unmute: string
  close: string
  assistant: string
  microphone: string
  blocked: string
  noMicrophone: string
  noAnswer: string
  speechDown: string
  failed: string
}

/** What a call says on screen. In Zuri it is always English; on a website it follows the agent's language. */
export const WORDS: Record<Language, Words> = {
  en: {
    status: { connecting: 'Calling…', initializing: 'Calling…', listening: 'Listening', thinking: 'Thinking…', speaking: 'Speaking' },
    agent: 'Agent',
    you: 'You',
    start: 'Start call',
    again: 'Call again',
    end: 'End call',
    mute: 'Mute',
    unmute: 'Unmute',
    close: 'Close',
    assistant: 'AI assistant',
    microphone: 'Uses your microphone. The business can read the call afterwards. Made with Zuri.',
    blocked: 'Your microphone is blocked. Allow it from the icon in the address bar, then call again.',
    noMicrophone: 'No microphone was found. Connect one, then call again.',
    noAnswer: 'The agent did not answer. Try again in a minute.',
    speechDown: 'The speech service is not working right now, so the call ended. Try again later.',
    failed: 'The call could not start. Try again.',
  },
  hi: {
    status: { connecting: 'कॉल लग रही है…', initializing: 'कॉल लग रही है…', listening: 'सुन रहे हैं', thinking: 'सोच रहे हैं…', speaking: 'बोल रहे हैं' },
    agent: 'सहायक',
    you: 'आप',
    start: 'कॉल शुरू करें',
    again: 'फिर से कॉल करें',
    end: 'कॉल काटें',
    mute: 'म्यूट',
    unmute: 'अनम्यूट',
    close: 'बंद करें',
    assistant: 'AI सहायक',
    microphone: 'आपके माइक्रोफ़ोन का इस्तेमाल होगा। बातचीत का लिखित रिकॉर्ड इस बिज़नेस को दिखेगा। Zuri से बना है।',
    blocked: 'माइक्रोफ़ोन बंद है। एड्रेस बार के आइकन से इसकी अनुमति दें, फिर दोबारा कॉल करें।',
    noMicrophone: 'माइक्रोफ़ोन नहीं मिला। उसे जोड़ें, फिर दोबारा कॉल करें।',
    noAnswer: 'कॉल का जवाब नहीं मिला। एक मिनट बाद फिर कोशिश करें।',
    speechDown: 'अभी आवाज़ की सेवा काम नहीं कर रही, इसलिए कॉल कट गई। थोड़ी देर बाद कोशिश करें।',
    failed: 'कॉल शुरू नहीं हो सकी। फिर से कोशिश करें।',
  },
}
