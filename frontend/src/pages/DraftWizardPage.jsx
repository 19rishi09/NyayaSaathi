import { ArrowLeft, Building2, FileQuestion, ShoppingBag } from "lucide-react"
import { useMemo, useState } from "react"
import { Link, useLocation, useNavigate } from "react-router"
import { useApp } from "../components/AppProvider"
import { PaperEditor, Stepper } from "../components/ModuleComponents"
import { api, listCache } from "../lib/api"
import { buildDraftContent } from "../lib/draftPreview"

const rtiFields = [
  "applicant_name",
  "address",
  "department",
  "subject",
  "information_sought",
]

const consumerFields = [
  "complainant_name",
  "address",
  "opposite_party",
  "product_or_service",
  "purchase_date",
  "amount_paid",
  "issue",
  "relief_sought",
]

export function DraftWizardPage() {
  const { t, lang, showToast } = useApp()
  const navigate = useNavigate()
  const location = useLocation()
  const sourceText = location.state?.sourceText
  const [step, setStep] = useState(sourceText ? 2 : 1)
  const [type, setType] = useState(sourceText ? "consumer_complaint" : null)
  const [details, setDetails] = useState(
    sourceText ? { issue: sourceText } : {},
  )
  const [errors, setErrors] = useState({})
  const [generating, setGenerating] = useState(false)
  const fields = type === "rti" ? rtiFields : consumerFields
  const content = useMemo(
    () => (type ? buildDraftContent(type, details, lang) : ""),
    [type, details, lang],
  )
  // Choosing a different type drops answers that belong to the other form
  const chooseType = (nextType) => {
    if (nextType === type) return
    const nextFields = nextType === "rti" ? rtiFields : consumerFields
    setType(nextType)
    setDetails((all) =>
      Object.fromEntries(
        Object.entries(all).filter(([key]) => nextFields.includes(key)),
      ),
    )
    setErrors({})
  }
  const next = () => {
    if (step === 1 && type) setStep(2)
    if (step === 2) {
      const invalid = {}
      fields.forEach((field) => {
        if (!details[field]?.trim()) invalid[field] = t.drafts.required
      })
      setErrors(invalid)
      if (Object.keys(invalid).length === 0) setStep(3)
    }
  }
  const generate = async (event) => {
    event.preventDefault()
    if (!type) return
    // Pressing Enter before the last step must not skip validation and the review
    if (step !== 3) return next()
    setGenerating(true)
    try {
      // send only this form's fields (trimmed) plus the language, so the saved draft
      // is written in the same language as the preview the user just saw
      const payload = {
        ...Object.fromEntries(
          fields.map((field) => [field, (details[field] || "").trim()]),
        ),
        language: lang,
      }
      const created = await api.generateDraft(type, payload)
      listCache.drafts = null
      navigate(`/app/drafts/${created.id}`)
    } catch (e) {
      setGenerating(false)
      showToast(e instanceof Error ? e.message : t.drafts.generateFailed)
    }
  }
  if (generating)
    return (
      <div className="generation-state fade-rise" role="status">
        <div className="paper-stack">
          <FileQuestion size={28} />
        </div>
        <h1>{t.drafts.generating}</h1>
        <div className="analysis-skeleton wide">
          <span />
          <span />
          <span />
        </div>
      </div>
    )
  return (
    <div className="module-page wizard-page fade-rise">
      <Link className="back-link" to="/app/drafts">
        <ArrowLeft size={16} />
        {t.drafts.title}
      </Link>
      <header className="wizard-header">
        <span className="eyebrow">{t.drafts.eyebrow}</span>
        <h1>{t.drafts.wizardTitle}</h1>
        <Stepper step={step} />
      </header>
      <form onSubmit={generate}>
        {step === 1 && (
          <section className="wizard-single">
            <h2>{t.drafts.chooseTitle}</h2>
            <div className="type-options">
              <button
                type="button"
                className={type === "rti" ? "selected" : ""}
                onClick={() => chooseType("rti")}
              >
                <span className="type-icon">
                  <Building2 size={25} />
                </span>
                <strong>{t.drafts.rti}</strong>
                <small>{t.drafts.rtiHelp}</small>
              </button>
              <button
                type="button"
                className={type === "consumer_complaint" ? "selected" : ""}
                onClick={() => chooseType("consumer_complaint")}
              >
                <span className="type-icon">
                  <ShoppingBag size={25} />
                </span>
                <strong>{t.drafts.consumer}</strong>
                <small>{t.drafts.consumerHelp}</small>
              </button>
            </div>
            <div className="wizard-actions end">
              <button
                className="button"
                type="button"
                disabled={!type}
                onClick={next}
              >
                {t.drafts.continue}
              </button>
            </div>
          </section>
        )}
        {step === 2 && type && (
          <div className="wizard-columns">
            <section className="wizard-form">
              <h2>{t.drafts.detailsTitle}</h2>
              <p>{t.drafts.detailsSub}</p>
              <div className="draft-fields">
                {fields.map((field) => {
                  const multiline = [
                    "information_sought",
                    "issue",
                    "relief_sought",
                  ].includes(field)
                  return (
                    <label key={field}>
                      <span>{t.drafts.fields[field]}</span>
                      {multiline ? (
                        <textarea
                          maxLength={5000}
                          value={details[field] || ""}
                          placeholder={t.drafts.placeholders[field]}
                          aria-invalid={!!errors[field]}
                          onChange={(event) => {
                            setDetails((all) => ({
                              ...all,
                              [field]: event.target.value,
                            }))
                            setErrors((all) => ({ ...all, [field]: "" }))
                          }}
                        />
                      ) : (
                        <input
                          maxLength={300}
                          type={field === "purchase_date" ? "date" : "text"}
                          value={details[field] || ""}
                          placeholder={t.drafts.placeholders[field]}
                          aria-invalid={!!errors[field]}
                          onChange={(event) => {
                            setDetails((all) => ({
                              ...all,
                              [field]: event.target.value,
                            }))
                            setErrors((all) => ({ ...all, [field]: "" }))
                          }}
                        />
                      )}
                      <small>{t.drafts.hints[field]}</small>
                      {errors[field] && (
                        <em className="field-error">{errors[field]}</em>
                      )}
                    </label>
                  )
                })}
              </div>
              <div className="wizard-actions">
                <button
                  className="button secondary"
                  type="button"
                  onClick={() => setStep(1)}
                >
                  {t.drafts.back}
                </button>
                <button className="button" type="button" onClick={next}>
                  {t.drafts.continue}
                </button>
              </div>
            </section>
            <aside className="live-preview">
              <span className="eyebrow">{t.drafts.preview}</span>
              <PaperEditor
                value={content}
                preview
                emptyText={t.drafts.previewEmpty}
              />
            </aside>
          </div>
        )}
        {step === 3 && type && (
          <div className="wizard-columns review-columns">
            <section className="wizard-form">
              <h2>{t.drafts.reviewTitle}</h2>
              <div className="review-list">
                {fields.map((field) => (
                  <div key={field}>
                    <span>{t.drafts.fields[field]}</span>
                    <p>{details[field]}</p>
                  </div>
                ))}
              </div>
              <div className="wizard-actions">
                <button
                  className="button secondary"
                  type="button"
                  onClick={() => setStep(2)}
                >
                  {t.drafts.back}
                </button>
                <button className="button" type="submit">
                  {t.drafts.generate}
                </button>
              </div>
            </section>
            <aside className="live-preview">
              <span className="eyebrow">{t.drafts.preview}</span>
              <PaperEditor value={content} preview />
            </aside>
          </div>
        )}
      </form>
    </div>
  )
}
