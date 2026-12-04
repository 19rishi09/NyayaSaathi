import { Check, Copy, Scale, X } from "lucide-react"
import { useEffect } from "react"
import { copyText } from "../lib/clipboard"
import { useApp } from "./AppProvider"

export function CitationChip({ citation, onOpen }) {
  const { t } = useApp()
  return (
    <button className="citation-chip" onClick={onOpen}>
      <Scale size={13} />
      {citation.act.replace(", 2019", "").replace(", 2005", "")} · {t.chat.sec}{" "}
      {citation.section}
    </button>
  )
}

export function InsufficientInfoCard({ text }) {
  const { t } = useApp()
  return (
    <div className="insufficient">
      <div className="insufficient-title">
        <Scale size={20} />
        {t.chat.insufficient}
      </div>
      <p>{text}</p>
    </div>
  )
}

export function CitationPanel({ citation, onClose }) {
  const { t, showToast } = useApp()
  const open = !!citation
  useEffect(() => {
    if (!open) return
    const onKey = (event) => {
      if (event.key === "Escape") onClose()
    }
    document.addEventListener("keydown", onKey)
    return () => document.removeEventListener("keydown", onKey)
  }, [open, onClose])
  if (!citation) return null
  const copy = async () => {
    const ok = await copyText(
      `${citation.act}, Section ${citation.section}: ${citation.title}`,
    )
    showToast(ok ? t.chat.copied : t.chat.copyFailed)
  }
  return (
    <>
      <button
        className="panel-scrim"
        aria-label={t.chat.close}
        onClick={onClose}
      />
      <aside
        className="citation-panel"
        role="dialog"
        aria-modal="true"
        aria-labelledby="citation-title"
      >
        <div className="panel-head">
          <span className="eyebrow">{t.chat.citation}</span>
          <button
            className="icon-button"
            onClick={onClose}
            aria-label={t.chat.close}
          >
            <X size={20} />
          </button>
        </div>
        <div className="act-seal">
          <Scale size={22} />
        </div>
        <p className="act-name">{citation.act}</p>
        <p className="section-no">
          {t.chat.section} {citation.section}
        </p>
        <h2 id="citation-title">{citation.title}</h2>
        <blockquote>“{citation.excerpt}”</blockquote>
        <p className="panel-note">
          <Check size={15} /> {t.chat.grounded}
        </p>
        <button className="button secondary full" onClick={copy}>
          <Copy size={16} />
          {t.chat.copyCitation}
        </button>
      </aside>
    </>
  )
}
