import { ArrowLeft, FileWarning } from "lucide-react"
import { useCallback, useEffect, useRef, useState } from "react"
import { Link, useParams, useSearchParams } from "react-router"
import { useApp } from "../components/AppProvider"
import { AnalysisStep } from "../components/case/AnalysisStep"
import { BilluTip } from "../components/BilluBits"
import { StatusChip } from "../components/case/CaseBits"
import { DescribeStep } from "../components/case/DescribeStep"
import { DraftStep } from "../components/case/DraftStep"
import { ProofStep } from "../components/case/ProofStep"
import { CitationPanel } from "../components/Citation"
import { ModuleEmpty, ModuleSkeleton, Stepper } from "../components/ModuleComponents"
import { api, caseErrorText, listCache } from "../lib/api"
import { stepForStatus } from "../lib/caseUtils"

export function CaseDetailPage() {
  const { caseId } = useParams()
  const id = Number(caseId)
  const { t, showToast } = useApp()
  const [params, setParams] = useSearchParams()
  const cached = () => listCache.caseDetails.get(id) ?? null
  const [kase, setKase] = useState(cached)
  const [loading, setLoading] = useState(() => cached() === null)
  const [missing, setMissing] = useState(false)
  const [loadError, setLoadError] = useState(false)
  const [attempt, setAttempt] = useState(0)
  const [citation, setCitation] = useState(null)
  // the analysis runs here, not inside its step, so moving between steps never loses it
  const [analysing, setAnalysing] = useState(false)
  const [stage, setStage] = useState(0)
  const [analysisError, setAnalysisError] = useState("")
  const pageRef = useRef(null)
  const mounted = useRef(true)
  const loadedFor = useRef(null)
  // Counts every change to the case. A background re-read that finishes after a newer change
  // is stale and must not overwrite it (several uploads in a row would otherwise lose files).
  const version = useRef(0)
  useEffect(() => {
    mounted.current = true
    return () => {
      mounted.current = false
    }
  }, [])

  const store = useCallback((next) => {
    version.current += 1
    listCache.caseDetails.set(next.id, next)
    listCache.cases = null
    if (mounted.current) setKase(next)
  }, [])

  // Load (or reload) the case from the server
  useEffect(() => {
    let cancelled = false
    const hit = cached()
    setKase(hit)
    setLoading(hit === null)
    setMissing(false)
    setLoadError(false)
    setAnalysisError("")
    api
      .getCase(id)
      .then((c) => {
        if (cancelled) return
        loadedFor.current = id
        store(c)
      })
      .catch((e) => {
        if (cancelled) return
        if (e.status === 404 || e.status === 422) {
          listCache.caseDetails.delete(id)
          setKase(null)
          setMissing(true)
        } else {
          setLoadError(true)
          showToast(caseErrorText(e, t))
        }
      })
      .finally(() => !cancelled && setLoading(false))
    return () => {
      cancelled = true
    }
  }, [id, attempt])

  // The step lives in the address (?step=2), so reloading or sharing the tab restores it.
  // With no step in the address, open where the server says the case has got to.
  const stepParam = Number(params.get("step"))
  const step = stepParam >= 1 && stepParam <= 4 ? stepParam : stepForStatus(kase?.status)
  const goStep = useCallback(
    (n) => {
      setParams({ step: String(n) })
      pageRef.current?.scrollTo({ top: 0 })
    },
    [setParams],
  )

  // Quietly re-read the case (status and hints change on the server after proof changes)
  const refresh = useCallback(() => {
    const seen = version.current
    api
      .getCase(id)
      .then((c) => {
        if (version.current === seen) store(c)
      })
      .catch(() => {})
  }, [id, store])

  const onEvidenceChange = useCallback(
    (change) => {
      version.current += 1
      setKase((k) => {
        if (!k) return k
        const list = k.evidence ?? []
        const evidence =
          change.type === "added"
            ? [...list, change.evidence]
            : change.type === "removed"
              ? list.filter((e) => e.id !== change.id)
              : list.map((e) => (e.id === change.evidence.id ? change.evidence : e))
        // The server clears the analysis whenever the proof changes (it would describe a different
        // case), so drop it here straight away; the refresh below brings the exact state.
        const next = { ...k, evidence, analysis: change.type === "updated" ? k.analysis : null }
        listCache.caseDetails.set(next.id, next)
        return next
      })
      refresh()
    },
    [refresh],
  )

  const runAnalysis = useCallback(async () => {
    if (analysing) return
    setAnalysing(true)
    setStage(0)
    setAnalysisError("")
    // the server does the stages in one call, so the line advances on a timer
    const timer = window.setInterval(() => setStage((s) => Math.min(s + 1, 3)), 5000)
    try {
      const updated = await api.analyzeCase(id)
      store(updated)
      if (mounted.current) setStage(3)
    } catch (e) {
      if (mounted.current) {
        const text = e?.status ? caseErrorText(e, t) : t.cases.analysis.failed
        setAnalysisError(text)
        showToast(text)
      }
    } finally {
      window.clearInterval(timer)
      if (mounted.current) setAnalysing(false)
    }
  }, [analysing, id, store, showToast, t])

  if (loading)
    return (
      <div className="module-page">
        <ModuleSkeleton cards={4} />
      </div>
    )
  if (!kase && loadError)
    return (
      <ModuleEmpty
        icon={<FileWarning size={30} />}
        title={t.cases.loadFailed}
        action={
          <button
            className="button secondary"
            onClick={() => {
              setLoading(true)
              setAttempt((n) => n + 1)
            }}
          >
            {t.cases.retry}
          </button>
        }
      />
    )
  if (!kase || missing)
    return (
      <ModuleEmpty
        icon={<FileWarning size={30} />}
        title={t.cases.notFound}
        action={
          <Link className="button secondary" to="/app/cases">
            {t.cases.back}
          </Link>
        }
      />
    )

  return (
    <div className="module-page detail-page case-page fade-rise" ref={pageRef}>
      <Link className="back-link" to="/app/cases">
        <ArrowLeft size={16} />
        {t.cases.back}
      </Link>
      <header className="case-header">
        <div>
          <span className="eyebrow">{t.cases.eyebrow}</span>
          <h1>{kase.title}</h1>
        </div>
        <StatusChip status={kase.status} />
      </header>
      <Stepper
        step={step}
        labels={t.cases.steps}
        onStep={goStep}
        ariaLabel={t.cases.stepsLabel}
      />
      <BilluTip
        size={56}
        mood={step === 3 && kase.analysis ? (kase.analysis.can_proceed ? "happy" : "oops") : analysing ? "thinking" : "idle"}
      >
        {step === 3 && kase.analysis
          ? kase.analysis.can_proceed
            ? t.mascot.tipGood
            : t.mascot.tipStuck
          : t.mascot.tips[step - 1]}
      </BilluTip>
      {step === 1 && <DescribeStep key={kase.id} kase={kase} onUpdate={store} goStep={goStep} />}
      {step === 2 && (
        <ProofStep key={kase.id} kase={kase} onEvidenceChange={onEvidenceChange} goStep={goStep} />
      )}
      {step === 3 && (
        <AnalysisStep
          kase={kase}
          analysing={analysing}
          stage={stage}
          error={analysisError}
          onRun={runAnalysis}
          goStep={goStep}
          onCitation={setCitation}
        />
      )}
      {step === 4 && (
        <DraftStep
          key={kase.id}
          kase={kase}
          goStep={goStep}
          onDraftCreated={(draft) => {
            const next = {
              ...kase,
              status: "drafted",
              draft_ids: [...(kase.draft_ids ?? []), draft.id],
            }
            store(next)
          }}
        />
      )}
      <CitationPanel citation={citation} onClose={() => setCitation(null)} />
    </div>
  )
}
