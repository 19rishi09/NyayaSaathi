import { ArrowRight, Check, CircleAlert } from "lucide-react"
import { useState } from "react"
import { api, caseErrorText, storage } from "../../lib/api"
import { formatDate, formatMoney, humanize } from "../../lib/caseUtils"
import { useApp } from "../AppProvider"

const inputKind = (field = "") => {
  if (/date/i.test(field)) return "date"
  if (/amount|paid|claimed|price|sum/i.test(field)) return "amount"
  return "text"
}

// Step 1: what the system understood, plus the follow-up questions for facts that are missing.
export function DescribeStep({ kase, onUpdate, goStep }) {
  const { t, lang, showToast } = useApp()
  const c = t.cases.describe
  const facts = kase.facts ?? {}
  const questions = kase.questions ?? []
  const skipKey = `nyaya_skipped_${kase.id}`
  const [skipped, setSkipped] = useState(() => {
    try {
      return JSON.parse(storage.get(skipKey) || "[]")
    } catch {
      return []
    }
  })
  const [answers, setAnswers] = useState({})
  const [saving, setSaving] = useState(false)

  const setSkippedSaved = (next) => {
    setSkipped(next)
    storage.set(skipKey, JSON.stringify(next))
  }
  const visible = questions.filter((q) => !skipped.includes(q.id))
  const hiddenCount = questions.filter((q) => skipped.includes(q.id)).length
  const filled = Object.entries(answers).filter(([, v]) => v.trim())

  const save = async () => {
    if (saving || filled.length === 0) return
    setSaving(true)
    try {
      const updated = await api.answerQuestions(
        kase.id,
        Object.fromEntries(filled.map(([id, v]) => [id, v.trim()])),
      )
      setAnswers({})
      onUpdate(updated)
      showToast(c.saved)
    } catch (e) {
      showToast(caseErrorText(e, t))
    } finally {
      setSaving(false)
    }
  }

  const rows = [
    [c.category, facts.category ? t.cases.categories[facts.category] ?? humanize(facts.category) : ""],
    [c.you, facts.parties?.user],
    [c.opposite, facts.parties?.opposite_party],
    [c.eventDate, formatDate(facts.dates?.event, lang)],
    [c.paid, formatMoney(facts.amounts?.paid)],
    [c.claimed, formatMoney(facts.amounts?.claimed)],
    ...Object.entries(facts.extra ?? {}).map(([k, v]) => [humanize(k), v]),
  ].filter(([, value]) => value)

  return (
    <div className="case-step">
      <section className="case-card-block">
        <span className="section-index">01</span>
        <h2>{c.title}</h2>
        <p className="case-sub">{c.sub}</p>
        <blockquote className="case-problem">“{kase.problem}”</blockquote>
        {facts.summary ? (
          <>
            <h3 className="mini-heading">{c.summary}</h3>
            <p className="case-summary">{facts.summary}</p>
          </>
        ) : null}
        {rows.length > 0 ? (
          <dl className="facts-grid">
            {rows.map(([label, value]) => (
              <div key={label}>
                <dt>{label}</dt>
                <dd>{value}</dd>
              </div>
            ))}
          </dl>
        ) : (
          !facts.summary && <p className="case-sub">{c.noFacts}</p>
        )}
      </section>

      <section className="case-card-block">
        <span className="section-index">02</span>
        <h2>{c.questionsTitle}</h2>
        {questions.length === 0 ? (
          <p className="case-sub">
            <Check size={14} /> {c.noQuestions}
          </p>
        ) : (
          <>
            <p className="case-sub">{c.questionsSub}</p>
            <div className="question-list">
              {visible.map((q) => {
                const kind = inputKind(q.field)
                return (
                  <article className="question-card" key={q.id}>
                    <label>
                      <span>
                        <CircleAlert size={15} />
                        {q.text}
                      </span>
                      <input
                        type={kind === "date" ? "date" : "text"}
                        inputMode={kind === "amount" ? "decimal" : undefined}
                        maxLength={500}
                        value={answers[q.id] ?? ""}
                        placeholder={c.answerPlaceholder}
                        onChange={(e) =>
                          setAnswers((all) => ({ ...all, [q.id]: e.target.value }))
                        }
                      />
                    </label>
                    <button
                      type="button"
                      className="text-action"
                      onClick={() => setSkippedSaved([...skipped, q.id])}
                    >
                      {c.skip}
                    </button>
                  </article>
                )
              })}
            </div>
            {hiddenCount > 0 && (
              <button
                type="button"
                className="text-action"
                onClick={() => setSkippedSaved([])}
              >
                {c.skipped.replace("{n}", hiddenCount)} · {c.showSkipped}
              </button>
            )}
            <div className="step-nav">
              <button
                type="button"
                className="button secondary"
                onClick={save}
                disabled={saving || filled.length === 0}
              >
                {saving ? c.saving : c.save}
              </button>
            </div>
          </>
        )}
      </section>

      <div className="step-nav end">
        <button type="button" className="button" onClick={() => goStep(2)}>
          {c.toProof}
          <ArrowRight size={16} />
        </button>
      </div>
    </div>
  )
}
