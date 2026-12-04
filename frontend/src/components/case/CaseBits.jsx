import { FileText } from "lucide-react"
import { useEffect, useState } from "react"
import { api } from "../../lib/api"
import { useApp } from "../AppProvider"

export function StatusChip({ status }) {
  const { t } = useApp()
  return (
    <span className={`status-chip ${status}`}>
      {t.cases.status[status] ?? status}
    </span>
  )
}

// Loads the image of one piece of proof (it needs the login token, so it cannot be a plain
// <img src>) and frees the memory when the card goes away.
export function useEvidenceUrl(caseId, evidence) {
  const [url, setUrl] = useState(null)
  const isPhoto = evidence?.kind === "photo"
  const evidenceId = evidence?.id
  useEffect(() => {
    if (!isPhoto || !evidenceId) return
    let cancelled = false
    let made = null
    api
      .fetchEvidenceFile(caseId, evidenceId)
      .then((u) => {
        if (cancelled) URL.revokeObjectURL(u)
        else {
          made = u
          setUrl(u)
        }
      })
      .catch(() => {})
    return () => {
      cancelled = true
      if (made) URL.revokeObjectURL(made)
      setUrl(null)
    }
  }, [caseId, evidenceId, isPhoto])
  return url
}

export function EvidenceThumb({ caseId, evidence }) {
  const { t } = useApp()
  const url = useEvidenceUrl(caseId, evidence)
  if (evidence.kind === "photo" && url)
    return (
      <a
        className="evidence-thumb"
        href={url}
        target="_blank"
        rel="noopener noreferrer"
        aria-label={`${t.cases.proof.preview} ${evidence.filename}`}
      >
        <img src={url} alt={evidence.filename} />
      </a>
    )
  return (
    <div className="evidence-thumb placeholder" aria-hidden="true">
      <FileText size={26} />
      <small>{evidence.kind === "pdf" ? "PDF" : "…"}</small>
    </div>
  )
}
