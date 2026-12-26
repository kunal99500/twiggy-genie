import { useEffect, useRef, useState } from 'react'
import { Mic, Square, Volume2 } from 'lucide-react'

type Recognition = {
  lang: string
  onresult: (event: { results: { transcript: string }[][] }) => void
  onerror: () => void
  onend: () => void
  start: () => void
  abort: () => void
}

type VoiceBrowser = Window & {
  SpeechRecognition?: new () => Recognition
  webkitSpeechRecognition?: new () => Recognition
}

export function Dictation({ onText, disabled }: {
  onText: (text: string) => void
  disabled: boolean
}) {
  const active = useRef<Recognition | null>(null)
  const [listening, setListening] = useState(false)
  const [language, setLanguage] = useState('en-IN')
  const [error, setError] = useState('')

  useEffect(() => {
    return () => {
      const session = active.current
      active.current = null
      session?.abort()
      window.speechSynthesis?.cancel()
    }
  }, [])

  function toggle() {
    if (active.current) {
      active.current.abort()
      return
    }
    setError('')
    const browser = window as VoiceBrowser
    const Recognize = browser.SpeechRecognition ?? browser.webkitSpeechRecognition
    if (!Recognize) {
      setError('Voice input is unavailable in this browser. Type your message instead.')
      return
    }
    const session = new Recognize()
    active.current = session
    session.lang = language
    session.onresult = event => {
      if (active.current === session) onText(event.results[0][0].transcript)
    }
    session.onerror = () => {
      if (active.current === session) setError('Check microphone access or try typing.')
    }
    session.onend = () => {
      if (active.current === session) {
        active.current = null
        setListening(false)
      }
    }
    try {
      window.speechSynthesis?.cancel()
      session.start()
      setListening(true)
    } catch {
      active.current = null
      setError('Could not start the microphone.')
    }
  }

  return (
    <div className="voice-controls">
      <select aria-label="Voice language" value={language} disabled={listening}
        onChange={event => setLanguage(event.target.value)}>
        <option value="en-IN">English</option>
        <option value="hi-IN">Hinglish</option>
      </select>
      <button type="button" disabled={disabled} aria-pressed={listening}
        onClick={toggle} aria-label={listening ? 'Cancel recording' : 'Speak to Genie'}>
        {listening ? <Square size={18} /> : <Mic size={20} />}
      </button>
      {(error || listening) && <small role="status">{error || 'Listening…'}</small>}
    </div>
  )
}

export function ReadAloud({ text }: { text: string }) {
  const [speaking, setSpeaking] = useState(false)

  function toggle() {
    const synth = window.speechSynthesis
    synth.cancel()
    if (speaking) {
      setSpeaking(false)
      return
    }
    const speech = new SpeechSynthesisUtterance(text.replace(/[*#|]/g, ' '))
    speech.lang = /[\u0900-\u097f]|\b(?:aap|hai|hain|kya|karo|chahiye|ke andar)\b/i.test(text)
      ? 'hi-IN' : 'en-IN'
    speech.onend = speech.onerror = () => setSpeaking(false)
    setSpeaking(true)
    synth.speak(speech)
  }

  if (!window.speechSynthesis || !text) return null
  return (
    <button type="button" className="read-aloud" aria-label={speaking ? 'Stop audio' : 'Read reply aloud'}
      onClick={toggle}>
      {speaking ? <Square size={15} /> : <Volume2 size={16} />}
    </button>
  )
}
