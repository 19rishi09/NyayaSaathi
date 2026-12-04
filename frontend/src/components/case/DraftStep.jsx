import { ArrowLeft, Check, ExternalLink, FilePenLine, ShieldAlert } from "lucide-react"
import { useEffect, useState } from "react"
import { useNavigate } from "react-router"
import { api, caseErrorText, listCache, storage } from "../../lib/api"
import { prefillField, safeUrl } from "../../lib/caseUtils"
import { useApp } from "../AppProvider"
import { ModuleSkeleton } from "../ModuleComponents"

// Step 4: create the recommended document, then follow the filing steps.
export function DraftStep({ kase, onDraftCreated, goStep }) {
  const { t, lang, user, showToast } = useApp()
  const c = t.cases.draft
  const navigate = useNavigate()
  const analysis = kase.analysis
  const ready = !!analysis?.can_proceed
  const [templates, setTemplates] = useState(null) // null = loading, [] = none or failed
  const [guide, setGuide] = useState(undefined) // undefined = loading, null = failed
  const [guideAttempt, setGuideAttempt] = useState(0)
  const [openId, setOpenId] = useState(null)
  const [values, setValues] = useState({})
  const [creating, setCreating] = useState(null)

  useEffect(() => {
    if (!ready) return
    let cancelled = false
    api
      .listTemplates(lang)
      .then((list) => !cancelled && setTemplates(list ?? []))
      .catch(() => !cancelled && setTemplates([]))
    return () => {
      cancelled = true
    }
  }, [ready, kase.id, lang])

  useEffect(() => {
    if (!ready) return
    let cancelled = false
    setGuide(undefined)
    api
      .getFilingGuide(kase.id)
      .then((g) => !cancelled && setGuide(g))
      .catch(() => !cancelled && setGuide(null))
    return () => {
      cancelled = true
    }
  }, [ready, kase.id, guideAttempt])

  // ----- filing checklist (ticks are remembered per case on this device) -----
  const tickKey = `nyaya_filing_${kase.id}`
  const [ticked, setTicked] = useState(() => {
    try {
      return JSON.parse(storage.get(tickKey) || "[]")
    } catch {
      return []
    }
  })
  const toggle = (index) =>
    setTicked((list) => {
      const next = list.includes(index) ? list.filter((i) => i !== index) : [...list, index]
      storage.set(tickKey, JSON.stringify(next))
      return next
    })

  if (!ready)
    return (
      <div className="case-step">
        <section className="case-card-block center">
          <h2>{c.title}</h2>
          <p className="case-sub">{c.needAnalysis}</p>
          <button type="button" className="button" onClick={() => goStep(3)}>
            {c.goAnalysis}
          </button>
        </section>
      </div>
    )

  const recommended = analysis.recommended_documents ?? []
  const templateOf = (id) => templates?.find((tpl) => tpl.id === id)
  // fields the case does not cover yet: only these are asked for
  const split = (tpl) => {
    const missing = []
    const filled = []
    for (const field of tpl?.required_fields ?? []) {
      const value = prefillField(field.key, kase.facts, user?.name)
      ;(value ? filled : missing).push({ field, value })
    }
    return { missing, filled }
  }

  const create = async (templateId, overrides) => {
    if (creating) return
    setCreating(templateId)
    try {
      const draft = await api.createDraftFromCase(kase.id, templateId, overrides)
      listCache.drafts = null
      onDraftCreated(draft)
      navigate(`/app/drafts/${draft.id}`)
    } catch (e) {
      setCreating(null)
      showToast(e?.status ? caseErrorText(e, t) : c.createFailed)
    }
  }
  const start = (rec) => {
    const { missing } = split(templateOf(rec.template_id))
    if (missing.length === 0) create(rec.template_id)
    else {
      setOpenId(rec.template_id)
      setValues({})
    }
  }
  const submitForm = (event, templateId) => {
    event.preventDefault()
    const overrides = Object.fromEntries(
      Object.entries(values)
        .map(([k, v]) => [k, v.trim()])
        .filter(([, v]) => v),
    )
    create(templateId, overrides)
  }

  const existing = (kase.draft_ids ?? []).map((id, i) => ({
    id,
    title: listCache.drafts?.find((d) => d.id === id)?.title ?? c.draftNo.replace("{n}", i + 1),
  }))
  const guideUrl = guide ? safeUrl(guide.portal_url) : null

  return (
    <div className="case-step">
      <section className="case-card-block">
        <span className="section-index">01</span>
        <h2>{c.recommended}</h2>
        <p className="case-sub">{c.sub}</p>
        {templates === null ? (
          <ModuleSkeleton cards={1} delay={150} />
        ) : recommended.length === 0 ? (
          <p className="case-sub">{c.noRecs}</p>
        ) : (
          <div className="reco-list">
            {recommended.map((rec) => {
              const tpl = templateOf(rec.template_id)
              const { missing, filled } = split(tpl)
              const open = openId === rec.template_id
              return (
                <article className="reco-card" key={rec.template_id}>
                  <div className="reco-head">
                    <div>
                      <h3>{rec.title || tpl?.title}</h3>
                      {rec.reason && <p>{rec.reason}</p>}
                    </div>
                    {!open && (
                      <button
                        type="button"
                        className="button"
                        disabled={!!creating}
                        onClick={() => start(rec)}
                      >
                        <FilePenLine size={16} />
                        {creating === rec.template_id ? c.creating : c.create}
                      </button>
                    )}
                  </div>
                  {open && (
                    <form className="fill-form" onSubmit={(e) => submitForm(e, rec.template_id)}>
                      <h4 className="mini-heading">{c.fillTitle}</h4>
                      <p className="case-sub">{c.fillSub}</p>
                      <div className="draft-fields">
                        {missing.map(({ field }) => (
                          <label key={field.key}>
                            <span>{field.label}</span>
                            {field.type === "textarea" ? (
                              <textarea
                                maxLength={5000}
                                value={values[field.key] ?? ""}
                                onChange={(e) => setValues((v) => ({ ...v, [field.key]: e.target.value }))}
                              />
                            ) : (
                              <input
                                type={field.type === "date" ? "date" : "text"}
                                inputMode={field.type === "number" ? "decimal" : undefined}
                                maxLength={300}
                                value={values[field.key] ?? ""}
                                onChange={(e) => setValues((v) => ({ ...v, [field.key]: e.target.value }))}
                              />
                            )}
                            {field.help && <small>{field.help}</small>}
                          </label>
                        ))}
                      </div>
                      {filled.length > 0 && (
                        <details className="prefilled">
                          <summary>{c.prefilled}</summary>
                          <dl className="facts-grid">
                            {filled.map(({ field, value }) => (
                              <div key={field.key}>
                                <dt>{field.label}</dt>
                                <dd>{value}</dd>
                              </div>
                            ))}
                          </dl>
                        </details>
                      )}
                      <div className="step-nav">
                        <button type="button" className="button secondary" onClick={() => setOpenId(null)}>
                          {t.cases.cancel}
                        </button>
                        <button type="submit" className="button" disabled={!!creating}>
                          {creating ? c.creating : c.create}
                        </button>
                      </div>
                    </form>
                  )}
                </article>
              )
            })}
          </div>
        )}
        {existing.length > 0 && (
          <>
            <h3 className="mini-heading">{c.existing}</h3>
            <ul className="existing-drafts">
              {existing.map((d) => (
                <li key={d.id}>
                  <FilePenLine size={15} />
                  <span>{d.title}</span>
                  <button type="button" className="text-action" onClick={() => navigate(`/app/drafts/${d.id}`)}>
                    {c.openDraft} →
                  </button>
                </li>
              ))}
            </ul>
          </>
        )}
      </section>

      <section className="case-card-block">
        <span className="section-index">02</span>
        <h2>{c.filingTitle}</h2>
        {guide === undefined ? (
          <ModuleSkeleton cards={1} delay={150} />
        ) : guide === null ? (
          <div>
            <p className="case-sub">{c.guideFailed}</p>
            <button type="button" className="button secondary" onClick={() => setGuideAttempt((n) => n + 1)}>
              {t.cases.retry}
            </button>
          </div>
        ) : (
          <>
            <p className="case-sub">{c.filingSub}</p>
            {guide.verified === false && (
              <p className="unverified-badge" role="note">
                <ShieldAlert size={14} />
                {c.notVerified}
              </p>
            )}
            {guideUrl && (
              <a className="button secondary small" href={guideUrl} target="_blank" rel="noopener noreferrer">
                {c.portal}: {guide.portal_name || guideUrl}
                <ExternalLink size={14} />
              </a>
            )}
            <h3 className="mini-heading">{c.stepsTitle}</h3>
            <div className="checklist">
              {(guide.steps ?? []).map((step, index) => {
                const done = ticked.includes(index)
                return (
                  <button
                    type="button"
                    className={done ? "checked" : ""}
                    key={index}
                    aria-pressed={done}
                    onClick={() => toggle(index)}
                  >
                    <span>{done ? <Check size={14} /> : index + 1}</span>
                    {step}
                  </button>
                )
              })}
            </div>
            {(guide.documents_to_upload ?? []).length > 0 && (
              <>
                <h3 className="mini-heading">{c.uploadTitle}</h3>
                <ul className="hint-list">
                  {guide.documents_to_upload.map((d) => (
                    <li key={d}>
                      <span aria-hidden="true">
                        <Check size={12} />
                      </span>
                      {d}
                    </li>
                  ))}
                </ul>
              </>
            )}
            {(guide.fee_note || guide.helpline) && (
              <dl className="facts-grid">
                {guide.fee_note && (
                  <div>
                    <dt>{c.fee}</dt>
                    <dd>{guide.fee_note}</dd>
                  </div>
                )}
                {guide.helpline && (
                  <div>
                    <dt>{c.helpline}</dt>
                    <dd>{guide.helpline}</dd>
                  </div>
                )}
              </dl>
            )}
          </>
        )}
      </section>

      <p className="advice-note disclaimer">
        <ShieldAlert size={15} />
        {analysis.disclaimer || t.footer}
      </p>
      <div className="step-nav">
        <button type="button" className="button secondary" onClick={() => goStep(3)}>
          <ArrowLeft size={16} />
          {t.cases.previous}
        </button>
      </div>
    </div>
  )
}
