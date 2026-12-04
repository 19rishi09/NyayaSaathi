import { Send, X } from "lucide-react"
import { useEffect, useRef, useState } from "react"
import { useLocation, useNavigate } from "react-router"
import { useApp } from "./AppProvider"
import { Mascot } from "./Mascot"

// A round avatar showing just Billu's face (used next to his answers)
export function BilluAvatar({ mood = "idle", size = 44 }) {
  const width = size * 1.55
  return (
    <div className="billu-avatar" style={{ width: size, height: size }} aria-hidden="true">
      <div style={{ marginLeft: -(width * 0.5 - size / 2), marginTop: -(width * 1.1 * 0.4 - size / 2) }}>
        <Mascot mood={mood} size={width} decorative />
      </div>
    </div>
  )
}

// Billu with a short line of advice (used at the top of the case steps and on the lawyers page)
export function BilluTip({ mood = "idle", size = 64, children }) {
  return (
    <div className="billu-tip" role="note">
      <Mascot mood={mood} size={size} decorative />
      <p className="billu-bubble">{children}</p>
    </div>
  )
}

// The floating "Ask Billu" button on every page except the chat itself. A question typed here opens the chat
// and is sent there, so the answer (with its sources) is saved in the person's chat history like any other.
export function BilluLauncher() {
  const { t } = useApp()
  const navigate = useNavigate()
  const { pathname } = useLocation()
  const [open, setOpen] = useState(false)
  const [text, setText] = useState("")
  const box = useRef(null)
  const input = useRef(null)

  useEffect(() => setOpen(false), [pathname])
  useEffect(() => {
    if (!open) return
    input.current?.focus()
    const onKey = (e) => e.key === "Escape" && setOpen(false)
    const onDown = (e) => {
      if (box.current && !box.current.contains(e.target)) setOpen(false)
    }
    document.addEventListener("keydown", onKey)
    document.addEventListener("pointerdown", onDown)
    return () => {
      document.removeEventListener("keydown", onKey)
      document.removeEventListener("pointerdown", onDown)
    }
  }, [open])

  if (pathname.startsWith("/app/chat")) return null
  const ask = (question) => {
    const clean = question.trim()
    if (clean.length < 3) return
    setOpen(false)
    setText("")
    navigate("/app/chat", { state: { ask: clean.slice(0, 2000) } })
  }
  return (
    <div className="billu-launcher" ref={box}>
      {open && (
        <div className="billu-panel" role="dialog" aria-label={t.mascot.askTitle}>
          <div className="billu-panel-head">
            <Mascot mood="wave" size={64} decorative />
            <div>
              <strong>{t.mascot.askTitle}</strong>
              <small>{t.mascot.askSub}</small>
            </div>
            <button type="button" className="icon-button" onClick={() => setOpen(false)} aria-label={t.mascot.askClose}>
              <X size={18} />
            </button>
          </div>
          <div className="billu-chips" aria-label={t.mascot.tryAsking}>
            {t.chat.starters.slice(0, 3).map((item) => (
              <button type="button" key={item} onClick={() => ask(item)}>
                {item}
              </button>
            ))}
          </div>
          <form
            className="billu-ask"
            onSubmit={(e) => {
              e.preventDefault()
              ask(text)
            }}
          >
            <input
              ref={input}
              value={text}
              maxLength={2000}
              onChange={(e) => setText(e.target.value)}
              placeholder={t.mascot.askPlaceholder}
              aria-label={t.mascot.askPlaceholder}
            />
            <button type="submit" disabled={text.trim().length < 3} aria-label={t.mascot.askSend}>
              <Send size={16} />
            </button>
          </form>
          <p className="billu-note">{t.mascot.note}</p>
        </div>
      )}
      <button
        type="button"
        className="billu-fab"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        aria-label={t.mascot.askOpen}
      >
        <BilluAvatar mood={open ? "happy" : "idle"} size={58} />
        <span className="billu-fab-label">{t.mascot.askTitle}</span>
      </button>
    </div>
  )
}
