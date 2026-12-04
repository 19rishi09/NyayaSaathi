import { AlertTriangle, ArrowLeft, ArrowRight, Check, Trash2 } from "lucide-react"
import { useEffect, useRef, useState } from "react"
import { api, caseErrorText } from "../../lib/api"
import {
  ACCEPT,
  coerce,
  humanize,
  isAllowedFile,
  MAX_FILE_BYTES,
  MAX_FILES,
} from "../../lib/caseUtils"
import { useApp } from "../AppProvider"
import { ConfirmDialog, FileDropzone } from "../ModuleComponents"
import { EvidenceThumb } from "./CaseBits"

const DOC_TYPES = ["bill", "product_label", "shop_board", "notice", "other"]
const ITEM_KEYS = ["name", "quantity", "price_charged", "mrp_printed"]

// What the form edits: everything as text, so typing never fights a number input.
const toDraftState = (extracted = {}) => ({
  document_type: extracted.document_type ?? "other",
  fields: Object.entries(extracted.fields ?? {}).map(([k, v]) => [k, v == null ? "" : String(v)]),
  items: (extracted.items ?? []).map((it) =>
    Object.fromEntries(ITEM_KEYS.map((k) => [k, it?.[k] == null ? "" : String(it[k])])),
  ),
  notes: extracted.notes ?? "",
})

// Builds the object sent to the server. Numbers stay numbers where they were numbers.
const toExtracted = (state, original = {}) => ({
  document_type: state.document_type,
  fields: Object.fromEntries(state.fields.map(([k, v]) => [k, v.trim()])),
  items: state.items.map((row, i) => {
    const before = original.items?.[i] ?? {}
    return {
      name: row.name.trim(),
      quantity: coerce(before.quantity, row.quantity),
      price_charged: coerce(before.price_charged, row.price_charged),
      mrp_printed: coerce(before.mrp_printed, row.mrp_printed),
    }
  }),
  notes: state.notes,
})

function EvidenceCard({ caseId, evidence, onSaved, onRemove }) {
  const { t, showToast } = useApp()
  const c = t.cases.proof
  const ITEM_LABELS = {
    name: c.itemName,
    quantity: c.quantity,
    price_charged: c.priceCharged,
    mrp_printed: c.mrpPrinted,
  }
  const [form, setForm] = useState(() => toDraftState(evidence.extracted))
  const [saved, setSaved] = useState(() => JSON.stringify(toDraftState(evidence.extracted)))
  const [saving, setSaving] = useState(false)
  const dirty = JSON.stringify(form) !== saved
  const failed = evidence.status === "failed"

  const save = async () => {
    if (saving || !dirty) return
    setSaving(true)
    try {
      const updated = await api.patchEvidence(
        caseId,
        evidence.id,
        toExtracted(form, evidence.extracted),
      )
      const next = toDraftState(updated.extracted)
      setForm(next)
      setSaved(JSON.stringify(next))
      onSaved(updated)
      showToast(c.saved)
    } catch (e) {
      showToast(e?.status ? caseErrorText(e, t) : c.saveFailed)
    } finally {
      setSaving(false)
    }
  }
  const setField = (index, value) =>
    setForm((f) => ({
      ...f,
      fields: f.fields.map((pair, i) => (i === index ? [pair[0], value] : pair)),
    }))
  const setItem = (index, key, value) =>
    setForm((f) => ({
      ...f,
      items: f.items.map((row, i) => (i === index ? { ...row, [key]: value } : row)),
    }))

  return (
    <article className={`evidence-card ${failed ? "failed" : ""}`}>
      <header>
        <EvidenceThumb caseId={caseId} evidence={evidence} />
        <div>
          <h3>{evidence.filename}</h3>
          {!failed && (
            <label className="type-select">
              <span className="sr-only">{c.listTitle}</span>
              <select
                value={form.document_type}
                onChange={(e) => setForm((f) => ({ ...f, document_type: e.target.value }))}
              >
                {DOC_TYPES.map((d) => (
                  <option key={d} value={d}>
                    {c.docTypes[d]}
                  </option>
                ))}
              </select>
            </label>
          )}
        </div>
        <button
          type="button"
          className="icon-button delete-icon"
          onClick={() => onRemove(evidence)}
          aria-label={`${c.remove} ${evidence.filename}`}
        >
          <Trash2 size={17} />
        </button>
      </header>

      {failed ? (
        <p className="evidence-failed" role="alert">
          <AlertTriangle size={15} />
          {c.failedRead}
        </p>
      ) : (
        <>
          <p className="evidence-hint">{c.checkRead}</p>
          <h4 className="mini-heading">{c.fieldsTitle}</h4>
          {form.fields.length === 0 ? (
            <p className="case-sub">{c.noFields}</p>
          ) : (
            <div className="evidence-fields">
              {form.fields.map(([key, value], i) => (
                <label key={key}>
                  <span>{humanize(key)}</span>
                  <input
                    value={value}
                    maxLength={500}
                    onChange={(e) => setField(i, e.target.value)}
                  />
                </label>
              ))}
            </div>
          )}
          {form.items.length > 0 && (
            <>
              <h4 className="mini-heading">{c.itemsTitle}</h4>
              <div className="items-scroll">
                <table className="items-table">
                  <thead>
                    <tr>
                      <th>{c.itemName}</th>
                      <th>{c.quantity}</th>
                      <th>{c.priceCharged}</th>
                      <th>{c.mrpPrinted}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {form.items.map((row, i) => (
                      <tr key={i}>
                        {ITEM_KEYS.map((k) => (
                          <td key={k}>
                            <input
                              aria-label={`${ITEM_LABELS[k]} ${i + 1}`}
                              inputMode={k === "name" ? undefined : "decimal"}
                              value={row[k]}
                              maxLength={200}
                              onChange={(e) => setItem(i, k, e.target.value)}
                            />
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          )}
          {form.notes && (
            <p className="evidence-notes">
              <strong>{c.notes}:</strong> {form.notes}
            </p>
          )}
          <div className="step-nav">
            <button
              type="button"
              className="button secondary small"
              onClick={save}
              disabled={saving || !dirty}
            >
              {saving ? c.saving : c.save}
            </button>
          </div>
        </>
      )}
    </article>
  )
}

// Step 2: what proof helps, upload it, and let the user correct what was read.
export function ProofStep({ kase, onEvidenceChange, goStep }) {
  const { t, showToast } = useApp()
  const c = t.cases.proof
  const evidence = kase.evidence ?? []
  const hints = kase.evidence_hints ?? []
  const [uploads, setUploads] = useState([]) // files being sent right now
  const [error, setError] = useState("")
  const [removing, setRemoving] = useState(null)
  const mounted = useRef(true)
  useEffect(() => {
    mounted.current = true
    return () => {
      mounted.current = false
    }
  }, [])

  const patchUpload = (key, patch) =>
    mounted.current &&
    setUploads((list) => list.map((u) => (u.key === key ? { ...u, ...patch } : u)))

  const onFiles = async (files) => {
    setError("")
    let room = MAX_FILES - evidence.length - uploads.filter((u) => !u.error).length
    const accepted = []
    for (const file of files) {
      if (!isAllowedFile(file)) {
        setError(c.wrongType)
        continue
      }
      if (file.size > MAX_FILE_BYTES) {
        setError(c.tooLarge)
        continue
      }
      if (room <= 0) {
        setError(c.tooManyFiles)
        break
      }
      room -= 1
      accepted.push(file)
    }
    const queued = accepted.map((file, i) => ({
      key: `${Date.now()}-${i}-${file.name}`,
      file,
      name: file.name,
      progress: 0,
      reading: false,
      error: "",
    }))
    if (queued.length === 0) return
    setUploads((list) => [...list, ...queued])
    // one after the other, so the server never reads many files at once
    for (const item of queued) {
      try {
        const ev = await api.uploadEvidence(kase.id, item.file, (pct) =>
          patchUpload(item.key, { progress: pct, reading: pct >= 100 }),
        )
        if (mounted.current) {
          setUploads((list) => list.filter((u) => u.key !== item.key))
          onEvidenceChange({ type: "added", evidence: ev })
        }
      } catch (e) {
        patchUpload(item.key, {
          reading: false,
          error: e?.status ? caseErrorText(e, t) : c.uploadFailed,
        })
      }
    }
  }

  const confirmRemove = async () => {
    const ev = removing
    setRemoving(null)
    try {
      await api.deleteEvidence(kase.id, ev.id)
      onEvidenceChange({ type: "removed", id: ev.id })
      showToast(c.removed)
    } catch (e) {
      showToast(caseErrorText(e, t))
    }
  }

  return (
    <div className="case-step">
      <section className="case-card-block">
        <span className="section-index">01</span>
        <h2>{c.title}</h2>
        <p className="case-sub">{c.sub}</p>
        {hints.length > 0 && (
          <>
            <h3 className="mini-heading">{c.hintsTitle}</h3>
            <ul className="hint-list">
              {hints.map((hint) => (
                <li key={hint}>
                  <span aria-hidden="true">
                    <Check size={12} />
                  </span>
                  {hint}
                </li>
              ))}
            </ul>
          </>
        )}
      </section>

      <FileDropzone
        accept={ACCEPT}
        onFiles={onFiles}
        title={c.dropTitle}
        sub={c.dropSub}
        browse={c.browse}
        error={error}
      />

      {uploads.length > 0 && (
        <div className="upload-list" role="status">
          {uploads.map((u) => (
            <div className={`upload-row ${u.error ? "has-error" : ""}`} key={u.key}>
              <strong>{u.name}</strong>
              {u.error ? (
                <>
                  <span className="field-error">{u.error}</span>
                  <button
                    type="button"
                    className="text-action"
                    onClick={() => setUploads((list) => list.filter((x) => x.key !== u.key))}
                  >
                    {t.cases.cancel}
                  </button>
                </>
              ) : (
                <>
                  <span>
                    {u.reading ? c.reading : `${c.uploading} ${Math.round(u.progress)}%`}
                  </span>
                  <div className="progress-track">
                    <span style={{ width: `${u.reading ? 100 : u.progress}%` }} />
                  </div>
                </>
              )}
            </div>
          ))}
        </div>
      )}

      <section className="case-card-block flat">
        <div className="section-heading">
          <h2>{c.listTitle}</h2>
          <span>{String(evidence.length).padStart(2, "0")}</span>
        </div>
        {evidence.length === 0 ? (
          <p className="case-sub">{c.none}</p>
        ) : (
          <div className="evidence-grid">
            {evidence.map((ev) => (
              <EvidenceCard
                key={ev.id}
                caseId={kase.id}
                evidence={ev}
                onSaved={(updated) => onEvidenceChange({ type: "updated", evidence: updated })}
                onRemove={setRemoving}
              />
            ))}
          </div>
        )}
      </section>

      <div className="step-nav between">
        <button type="button" className="button secondary" onClick={() => goStep(1)}>
          <ArrowLeft size={16} />
          {t.cases.previous}
        </button>
        <button
          type="button"
          className="button"
          onClick={() => goStep(3)}
          disabled={uploads.some((u) => !u.error)}
        >
          {c.toAnalysis}
          <ArrowRight size={16} />
        </button>
      </div>

      {removing && (
        <ConfirmDialog
          title={c.removeTitle}
          body={c.removeBody}
          cancel={t.cases.cancel}
          confirm={c.removeConfirm}
          onCancel={() => setRemoving(null)}
          onConfirm={confirmRemove}
        />
      )}
    </div>
  )
}
