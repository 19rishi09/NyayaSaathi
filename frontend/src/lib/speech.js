// Voice in and voice out, using the browser's own speech features (nothing is sent to our server).
// Support differs by browser (Chrome and Edge are best), so everything checks first and the buttons only
// appear where the browser can do the job.
import { useCallback, useEffect, useRef, useState } from "react"

const bcp47 = (lang) => (lang === "hi" ? "hi-IN" : "en-IN")

const RecognitionClass = () =>
  typeof window === "undefined"
    ? null
    : window.SpeechRecognition || window.webkitSpeechRecognition || null

export const voiceInputSupported = () => !!RecognitionClass()
export const voiceOutputSupported = () =>
  typeof window !== "undefined" &&
  !!window.speechSynthesis &&
  typeof window.SpeechSynthesisUtterance !== "undefined"

// Text for the speaker: no symbols or reference marks that would be read out loud
export const plainSpeechText = (text = "") =>
  text
    .replace(/\[(.*?)\]\(.*?\)/g, "$1")
    .replace(/[*_`#>~]+/g, "")
    .replace(/\s*\n+\s*/g, ". ")
    .replace(/\.\s*\./g, ".")
    .replace(/\s{2,}/g, " ")
    .trim()

// Browsers cut off long speech, so read it in sentence-sized pieces
export const speechChunks = (text, max = 180) => {
  const parts = plainSpeechText(text).match(/[^.!?।]+[.!?।]*\s*/g) || []
  const chunks = []
  let current = ""
  for (const part of parts) {
    if ((current + part).length > max && current) {
      chunks.push(current.trim())
      current = ""
    }
    current += part
    while (current.length > max * 1.6) {
      // a very long sentence: cut at a space
      const cut = current.lastIndexOf(" ", max) > 40 ? current.lastIndexOf(" ", max) : max
      chunks.push(current.slice(0, cut).trim())
      current = current.slice(cut)
    }
  }
  if (current.trim()) chunks.push(current.trim())
  return chunks
}

// ----- voice input: tap, speak, and the words appear in the box (the person still presses send) -----
// onText(transcript, isFinal) is called as the browser hears words.
export function useVoiceInput({ lang, onText, onProblem }) {
  const [supported] = useState(voiceInputSupported)
  const [listening, setListening] = useState(false)
  const recognition = useRef(null)
  const latest = useRef({ onText, onProblem })
  latest.current = { onText, onProblem }

  const stop = useCallback(() => {
    try {
      recognition.current?.stop()
    } catch {
      /* already stopped */
    }
  }, [])

  const start = useCallback(() => {
    const Recognition = RecognitionClass()
    if (!Recognition || recognition.current) return
    const r = new Recognition()
    r.lang = bcp47(lang)
    r.interimResults = true
    r.continuous = false
    r.maxAlternatives = 1
    r.onresult = (event) => {
      let text = ""
      let final = true
      for (const result of event.results) {
        text += result[0].transcript
        if (!result.isFinal) final = false
      }
      latest.current.onText?.(text.trim(), final)
    }
    r.onerror = (event) => latest.current.onProblem?.(event.error)
    r.onend = () => {
      recognition.current = null
      setListening(false)
    }
    recognition.current = r
    try {
      r.start()
      setListening(true)
    } catch {
      recognition.current = null
      latest.current.onProblem?.("start-failed")
    }
  }, [lang])

  useEffect(
    () => () => {
      try {
        recognition.current?.abort()
      } catch {
        /* nothing to stop */
      }
    },
    [],
  )
  return { supported, listening, start, stop }
}

// ----- read aloud -----
// speaking is the id of the thing being read (so one button can show "stop" while the rest show "read").
export function useReadAloud(lang) {
  const [supported] = useState(voiceOutputSupported)
  const [speaking, setSpeaking] = useState(null)
  const token = useRef(0)

  const stop = useCallback(() => {
    token.current += 1 // any piece still queued must not start
    if (voiceOutputSupported()) window.speechSynthesis.cancel()
    setSpeaking(null)
  }, [])

  const speak = useCallback(
    (id, text) => {
      if (!voiceOutputSupported()) return
      window.speechSynthesis.cancel()
      const chunks = speechChunks(text)
      if (chunks.length === 0) return
      const mine = ++token.current
      setSpeaking(id)
      try {
        const voices = window.speechSynthesis.getVoices()
        const tag = bcp47(lang)
        const voice =
          voices.find((v) => v.lang === tag) ||
          voices.find((v) => v.lang?.startsWith(tag.slice(0, 2)))
        chunks.forEach((chunk, index) => {
          const u = new window.SpeechSynthesisUtterance(chunk)
          u.lang = tag
          if (voice) u.voice = voice
          u.rate = 0.95
          const done = () => {
            if (token.current === mine && index === chunks.length - 1) setSpeaking(null)
          }
          u.onend = done
          u.onerror = done
          window.speechSynthesis.speak(u)
        })
      } catch {
        // the browser refused to speak: stop quietly, the text is still on the screen
        setSpeaking(null)
      }
    },
    [lang],
  )

  useEffect(
    () => () => {
      if (voiceOutputSupported()) window.speechSynthesis.cancel()
    },
    [],
  )
  return { supported, speaking, speak, stop }
}
