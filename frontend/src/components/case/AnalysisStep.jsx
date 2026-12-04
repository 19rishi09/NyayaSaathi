import {
  ArrowLeft,
  ArrowRight,
  Check,
  ExternalLink,
  LifeBuoy,
  Users,
  Scale,
  ShieldAlert,
  Sparkles,
  X,
} from "lucide-react"
import { useNavigate } from "react-router"
import { safeUrl } from "../../lib/caseUtils"
import { useApp } from "../AppProvider"
import { CitationChip } from "../Citation"

const toCitation = (s) => ({
  act: s.act,
  section: s.section,
  title: s.heading,
  excerpt: s.excerpt,
})

function StatusMark({ status }) {
  if (status === "supported") return <Check size={15} />
  if (status === "contradicted") return <X size={15} />
  return <span aria-hidden="true">?</span>
}

// Shows the four stages while the single analyse call runs (it can take 10 to 30 seconds).
function Progress({ stage }) {
  const { t } = useApp()
  const stages = t.cases.analysis.stages
  return (
    <div className="analysis-progress" role="status" aria-live="polite">
      <div className="upload-loader">
        <Sparkles size={28} />
      </div>
      <h2>{t.cases.analysis.running}</h2>
      <ol className="stage-list">
        {stages.map((label, i) => (
          <li key={label} className={i < stage ? "done" : i === stage ? "current" : ""}>
            <span>{i < stage ? <Check size={13} /> : i + 1}</span>
            {label}
          </li>
        ))}
      </ol>
      <div className="progress-track">
        <span style={{ width: `${((stage + 1) / stages.length) * 100}%` }} />
      </div>
    </div>
  )
}

// Step 3: run the analysis and show laws, proof checks and the forum.
export function AnalysisStep({ kase, analysing, stage, error, onRun, goStep, onCitation }) {
  const { t } = useApp()
  const navigate = useNavigate()
  const c = t.cases.analysis
  const analysis = kase.analysis
  // the lawyers page opens already filtered to the kind of problem this case is about
  const category = kase.facts?.category ?? ""
  const specialty = category.startsWith("consumer_") ? "consumer" : category === "rti_no_reply" ? "rti" : category === "online_fraud" ? "cyber" : ""
  const lawyerButton = (
    <button type="button" className="button secondary" onClick={() => navigate(`/app/lawyers${specialty ? `?specialty=${specialty}` : ""}`)}>
      <Users size={16} />
      {c.findLawyer}
    </button>
  )
  const evidenceById = new Map((kase.evidence ?? []).map((e) => [e.id, e]))

  if (analysing) return <div className="case-step"><Progress stage={stage} /></div>

  if (!analysis)
    return (
      <div className="case-step">
        <section className="case-card-block center">
          <div className="upload-loader">
            <Scale size={28} />
          </div>
          <h2>{c.title}</h2>
          <p className="case-sub">{c.sub}</p>
          {error && (
            <p className="field-error" role="alert">
              {error}
            </p>
          )}
          <button type="button" className="button" onClick={onRun}>
            <Sparkles size={16} />
            {c.run}
          </button>
        </section>
        <div className="step-nav between">
          <button type="button" className="button secondary" onClick={() => goStep(2)}>
            <ArrowLeft size={16} />
            {t.cases.previous}
          </button>
        </div>
      </div>
    )

  const sections = analysis.sections ?? []
  const checks = analysis.verification ?? []
  const forum = analysis.forum
  const portalUrl = forum ? safeUrl(forum.portal_url) : null

  return (
    <div className="case-step">
      {error && (
        <p className="upload-error" role="alert">
          {error}
        </p>
      )}
      {!analysis.can_proceed ? (
        <section className="case-card-block calm" role="status">
          <div className="analysis-icon">
            <ShieldAlert size={20} />
          </div>
          <div>
            <h2>{c.abstainTitle}</h2>
            {analysis.abstained_reason && <p>{analysis.abstained_reason}</p>}
            <p className="legal-aid">
              <LifeBuoy size={15} />
              {c.legalAid}
            </p>
            <div className="step-nav">
              <button type="button" className="button secondary" onClick={() => goStep(1)}>
                {c.editCase}
              </button>
              {lawyerButton}
            </div>
          </div>
        </section>
      ) : (
        <>
          <section className="case-card-block flat">
            <div className="section-heading">
              <h2>{c.lawsTitle}</h2>
              <span>{String(sections.length).padStart(2, "0")}</span>
            </div>
            {sections.length === 0 ? (
              <p className="case-sub">{c.noLaws}</p>
            ) : (
              <div className="law-list">
                {sections.map((s) => (
                  <article className="law-card" key={`${s.act_id}-${s.section}`}>
                    <div className="law-top">
                      <span className="law-act">{s.act}</span>
                      <span className={`confidence-badge ${s.confidence}`}>
                        <span />
                        {c.confidence[s.confidence] ?? s.confidence}
                      </span>
                    </div>
                    <h3>
                      {t.chat.sec} {s.section}: {s.heading}
                    </h3>
                    <p className="why-label">{c.whyApplies}</p>
                    <p className="why-text">{s.why_applies}</p>
                    <CitationChip citation={toCitation(s)} onOpen={() => onCitation(toCitation(s))} />
                  </article>
                ))}
              </div>
            )}
          </section>

          <section className="case-card-block flat">
            <div className="section-heading">
              <h2>{c.proofTitle}</h2>
              <span>{String(checks.length).padStart(2, "0")}</span>
            </div>
            {checks.length === 0 ? (
              <p className="case-sub">{c.noChecks}</p>
            ) : (
              <ul className="verify-list">
                {checks.map((v) => {
                  const ev = v.evidence_id != null ? evidenceById.get(v.evidence_id) : null
                  return (
                    <li className={`verify-row ${v.status}`} key={v.id}>
                      <span className="verify-mark">
                        <StatusMark status={v.status} />
                      </span>
                      <div>
                        <strong>{v.label}</strong>
                        <p>{v.detail}</p>
                        {ev && <small>{c.fromEvidence.replace("{name}", ev.filename)}</small>}
                      </div>
                      <span className="verify-status">{c.status[v.status] ?? v.status}</span>
                    </li>
                  )
                })}
              </ul>
            )}
          </section>

          {forum && (
            <section className="case-card-block forum-card">
              <span className="section-index">→</span>
              <h2>{c.forumTitle}</h2>
              <h3 className="forum-name">{forum.name}</h3>
              {forum.notes && <p>{forum.notes}</p>}
              {!forum.verified && (
                <p className="unverified-badge" role="note">
                  <ShieldAlert size={14} />
                  {c.notVerified}
                </p>
              )}
              {portalUrl && (
                <a className="button" href={portalUrl} target="_blank" rel="noopener noreferrer">
                  {c.openPortal.replace("{portal}", forum.portal_name || portalUrl)}
                  <ExternalLink size={15} />
                </a>
              )}
            </section>
          )}
          {analysis.limitation_note && (
            <p className="limitation-note" role="note">
              <strong>{c.limitationTitle}:</strong> {analysis.limitation_note}
            </p>
          )}
        </>
      )}

      <p className="advice-note disclaimer">
        <ShieldAlert size={15} />
        {analysis.disclaimer || t.footer}
      </p>

      <div className="step-nav between">
        <button type="button" className="button secondary" onClick={() => goStep(2)}>
          <ArrowLeft size={16} />
          {t.cases.previous}
        </button>
        <div className="step-nav-group">
          <button type="button" className="button secondary" onClick={onRun}>
            {c.rerun}
          </button>
          {analysis.can_proceed && lawyerButton}
          {analysis.can_proceed && (
            <button type="button" className="button" onClick={() => goStep(4)}>
              {c.toDraft}
              <ArrowRight size={16} />
            </button>
          )}
        </div>
      </div>
    </div>
  )
}
