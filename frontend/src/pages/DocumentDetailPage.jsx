import {
  ArrowLeft,
  Check,
  FileWarning,
  Lightbulb,
  ShieldCheck,
} from "lucide-react"
import { useEffect, useMemo, useState } from "react"
import { api, listCache, storage } from "../lib/api"
import { Link, useParams } from "react-router"
import { useApp } from "../components/AppProvider"
import {
  ModuleEmpty,
  ModuleSkeleton,
  SeverityBadge,
} from "../components/ModuleComponents"

export function DocumentDetailPage() {
  const { documentId } = useParams()
  const { t, showToast } = useApp()
  const id = Number(documentId)
  // Opened from the list? Then we already have it: show it at once and refresh quietly.
  const cachedDoc = () => listCache.documents?.find((d) => d.id === id) ?? null
  const [document, setDocument] = useState(cachedDoc)
  const [filter, setFilter] = useState("all")
  const [checked, setChecked] = useState([])
  const [loading, setLoading] = useState(() => cachedDoc() === null)
  const [loadError, setLoadError] = useState(false)
  const [attempt, setAttempt] = useState(0)
  const checklistKey = `nyaya_checks_${id}`
  useEffect(() => {
    let cancelled = false
    const cached = cachedDoc()
    setDocument(cached)
    setLoading(cached === null)
    setLoadError(false)
    try {
      setChecked(JSON.parse(storage.get(checklistKey) || "[]"))
    } catch {
      setChecked([])
    }
    api
      .getDocument(id)
      .then((d) => !cancelled && setDocument(d))
      .catch((e) => {
        if (cancelled) return
        // Only a missing document shows "not found". A network or server problem keeps
        // what is already on screen and offers a retry.
        if (e.status === 404 || e.status === 422) setDocument(null)
        else {
          setLoadError(true)
          showToast(e.message)
        }
      })
      .finally(() => !cancelled && setLoading(false))
    return () => {
      cancelled = true
    }
  }, [id, attempt])
  // The "next steps" ticks are remembered for this document
  const toggleStep = (index) =>
    setChecked((items) => {
      const next = items.includes(index)
        ? items.filter((item) => item !== index)
        : [...items, index]
      storage.set(checklistKey, JSON.stringify(next))
      return next
    })
  const clauses = useMemo(() => {
    const order = { high: 0, medium: 1, low: 2 }
    return (document?.flagged_clauses ?? [])
      .filter((clause) => filter === "all" || clause.risk_level === filter)
      .sort((a, b) => order[a.risk_level] - order[b.risk_level])
  }, [document, filter])
  if (loading)
    return (
      <div className="module-page">
        <ModuleSkeleton cards={4} />
      </div>
    )
  if (!document && loadError)
    return (
      <ModuleEmpty
        icon={<FileWarning size={30} />}
        title={t.documents.loadFailed}
        action={
          <button
            className="button secondary"
            onClick={() => {
              setLoading(true)
              setAttempt((n) => n + 1)
            }}
          >
            {t.documents.retry}
          </button>
        }
      />
    )
  if (!document)
    return (
      <ModuleEmpty
        icon={<FileWarning size={30} />}
        title={t.documents.notFound}
        action={
          <Link className="button secondary" to="/app/documents">
            {t.documents.back}
          </Link>
        }
      />
    )
  const filters = ["all", "high", "medium", "low"]
  return (
    <div className="module-page detail-page fade-rise">
      <Link className="back-link" to="/app/documents">
        <ArrowLeft size={16} />
        {t.documents.back}
      </Link>
      <header className="detail-header">
        <div className="document-file-icon large">
          <span>PDF</span>
        </div>
        <div>
          <span className="eyebrow">{t.documents.eyebrow}</span>
          <h1>{document.filename}</h1>
        </div>
      </header>
      <section className="analysis-section summary-card">
        <div className="analysis-icon">
          <ShieldCheck size={20} />
        </div>
        <div>
          <span className="section-index">01</span>
          <h2>{t.documents.summary}</h2>
          <p>{document.summary || ""}</p>
        </div>
      </section>
      <section className="analysis-section">
        <div className="analysis-title">
          <div>
            <span className="section-index">02</span>
            <h2>{t.documents.clauses}</h2>
          </div>
          <div className="filter-tabs" role="tablist">
            {filters.map((item) => (
              <button
                key={item}
                role="tab"
                aria-selected={filter === item}
                className={filter === item ? "active" : ""}
                onClick={() => setFilter(item)}
              >
                {t.documents[item]}
              </button>
            ))}
          </div>
        </div>
        <div className="clause-list">
          {clauses?.map((clause, index) => (
            <article className={`clause-card ${clause.risk_level}`} key={index}>
              <div className="clause-top">
                <span className="clause-number">
                  {(index + 1).toString().padStart(2, "0")}
                </span>
                <SeverityBadge level={clause.risk_level} />
              </div>
              <blockquote>“{clause.clause}”</blockquote>
              <p>{clause.reason}</p>
            </article>
          ))}
        </div>
      </section>
      <section className="analysis-section next-steps-card">
        <div className="analysis-icon">
          <Lightbulb size={20} />
        </div>
        <div>
          <span className="section-index">03</span>
          <h2>{t.documents.next}</h2>
          <div className="checklist">
            {(document.next_steps ?? []).map((step, index) => {
              const done = checked.includes(index)
              return (
                <button
                  className={done ? "checked" : ""}
                  key={index}
                  onClick={() => toggleStep(index)}
                >
                  <span>{done ? <Check size={14} /> : index + 1}</span>
                  {step}
                </button>
              )
            })}
          </div>
        </div>
      </section>
      <p className="advice-note">
        <FileWarning size={15} />
        {t.documents.note}
      </p>
    </div>
  )
}
