import { Briefcase, Copy, FilePenLine, RefreshCw, Square, Users, Volume2 } from "lucide-react"
import { useEffect, useRef } from "react"
import { useNavigate } from "react-router"
import { copyText } from "../lib/clipboard"
import { useApp } from "./AppProvider"
import { BilluAvatar } from "./BilluBits"
import { CitationChip, InsufficientInfoCard } from "./Citation"
import { RevealText } from "./ui/reveal-text"

// Ids of answers that just arrived: only these fade in word by word (not when reopening a chat)
export const freshMessages = new Set()

// `question` is the user message this answer replies to, used to pre-fill a new case.
// `read` is { supported, speaking, speak, stop } from useReadAloud (the id of what is being read is the message id).
export function MessageBubble({ message, onCitation, failed, onRetry, question, read }) {
  const { t, showToast } = useApp()
  const navigate = useNavigate()
  const reveal = useRef(freshMessages.has(message.id))
  useEffect(() => {
    freshMessages.delete(message.id)
  }, [message.id])
  const copy = async () => {
    const ok = await copyText(message.text)
    showToast(ok ? t.chat.copied : t.chat.copyFailed)
  }
  if (failed)
    return (
      <div className="message-row assistant">
        <BilluAvatar mood="oops" />
        <div className="failed-bubble">
          <span>{t.chat.failed}</span>
          <button onClick={onRetry}>
            <RefreshCw size={15} />
            {t.chat.retry}
          </button>
        </div>
      </div>
    )
  const reading = read?.speaking === message.id
  const answered = message.role === "assistant" && message.citations.length > 0
  return (
    <div className={`message-row ${message.role}`}>
      {message.role === "user" ? (
        <div className="user-bubble">{message.text}</div>
      ) : (
        <>
          <BilluAvatar mood={reading ? "talking" : answered ? "idle" : "oops"} />
          <div className="assistant-wrap">
            {message.citations.length === 0 ? (
              <InsufficientInfoCard text={message.text} />
            ) : (
              <div className="assistant-card">
                <p>{reveal.current ? <RevealText text={message.text} /> : message.text}</p>
                <div className="citation-label">{t.chat.sources}</div>
                <div className="citation-list">
                  {message.citations.map((c, index) => (
                    <CitationChip
                      key={`${index}-${c.act}-${c.section}`}
                      citation={c}
                      onOpen={() => onCitation(c)}
                    />
                  ))}
                </div>
              </div>
            )}
            <div className="message-actions">
              <button onClick={copy}>
                <Copy size={14} />
                {t.chat.copy}
              </button>
              {read?.supported && (
                <button
                  onClick={() => (reading ? read.stop() : read.speak(message.id, message.text))}
                  aria-pressed={reading}
                >
                  {reading ? <Square size={14} /> : <Volume2 size={14} />}
                  {reading ? t.voice.stopReading : t.voice.readAloud}
                </button>
              )}
              <button
                onClick={() => navigate("/app/drafts/new", { state: { sourceText: message.text } })}
              >
                <FilePenLine size={14} />
                {t.chat.draft}
              </button>
              <button
                onClick={() => navigate("/app/cases/new", { state: { problem: question || "" } })}
              >
                <Briefcase size={14} />
                {t.chat.startCase}
              </button>
              <button onClick={() => navigate("/app/lawyers")}>
                <Users size={14} />
                {t.chat.findLawyer}
              </button>
            </div>
          </div>
        </>
      )}
    </div>
  )
}

export function TypingBubble() {
  const { t } = useApp()
  return (
    <div className="message-row assistant">
      <BilluAvatar mood="thinking" />
      <div className="typing-bubble">
        <span />
        <span />
        <span />
        <small>{t.mascot.thinking}</small>
      </div>
    </div>
  )
}
