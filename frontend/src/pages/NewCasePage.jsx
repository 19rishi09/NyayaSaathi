import { ArrowLeft, Scale } from "lucide-react"
import { useState } from "react"
import { Link, useLocation, useNavigate } from "react-router"
import { useApp } from "../components/AppProvider"
import { api, caseErrorText, listCache } from "../lib/api"

const MAX = 2000
const MIN = 10

export function NewCasePage() {
  const { t, lang, showToast } = useApp()
  const navigate = useNavigate()
  const location = useLocation()
  // "Start a case from this" in the chat sends the question here
  const [problem, setProblem] = useState(() =>
    String(location.state?.problem ?? "").slice(0, MAX),
  )
  const [error, setError] = useState("")
  const [creating, setCreating] = useState(false)

  const submit = async (event) => {
    event.preventDefault()
    if (creating) return
    const text = problem.trim()
    if (text.length < MIN) {
      setError(t.cases.tooShort)
      return
    }
    setError("")
    setCreating(true)
    try {
      // the case is written in the language the interface is showing
      const created = await api.createCase(text, lang)
      listCache.cases = null
      listCache.caseDetails.set(created.id, created)
      navigate(`/app/cases/${created.id}`, { replace: true })
    } catch (e) {
      setCreating(false)
      showToast(caseErrorText(e, t))
    }
  }

  if (creating)
    return (
      <div className="generation-state fade-rise" role="status">
        <div className="paper-stack">
          <Scale size={28} />
        </div>
        <h1>{t.cases.starting}</h1>
        <p className="case-sub">{t.cases.startingSub}</p>
        <div className="analysis-skeleton wide">
          <span />
          <span />
          <span />
        </div>
      </div>
    )

  return (
    <div className="module-page wizard-page fade-rise">
      <Link className="back-link" to="/app/cases">
        <ArrowLeft size={16} />
        {t.cases.back}
      </Link>
      <form className="new-case" onSubmit={submit} noValidate>
        <span className="eyebrow">{t.cases.eyebrow}</span>
        <h1>{t.cases.newTitle}</h1>
        <p className="case-sub">{t.cases.newSub}</p>
        <textarea
          className="case-textarea"
          value={problem}
          maxLength={MAX}
          autoFocus
          placeholder={t.cases.placeholder}
          aria-label={t.cases.newTitle}
          aria-invalid={!!error}
          onChange={(e) => {
            setProblem(e.target.value)
            setError("")
          }}
        />
        <div className="new-case-foot">
          {error ? (
            <em className="field-error" role="alert">
              {error}
            </em>
          ) : (
            <span />
          )}
          <span className={problem.length > MAX - 100 ? "danger-text" : ""}>
            {problem.length} / {MAX} {t.cases.chars}
          </span>
        </div>
        <div className="example-block">
          <span className="eyebrow">{t.cases.examplesLabel}</span>
          <div className="example-chips">
            {t.cases.examples.map(([label, text]) => (
              <button
                type="button"
                key={label}
                onClick={() => {
                  setProblem(text)
                  setError("")
                }}
              >
                {label}
              </button>
            ))}
          </div>
        </div>
        <div className="step-nav end">
          <button className="button" type="submit">
            {t.cases.start}
          </button>
        </div>
      </form>
    </div>
  )
}
