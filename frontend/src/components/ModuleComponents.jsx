import {
  AlertTriangle,
  Check,
  FileText,
  LoaderCircle,
  Trash2,
  UploadCloud,
  X,
} from "lucide-react"
import { useEffect, useRef, useState } from "react"
import { useApp } from "./AppProvider"

export function SeverityBadge({ level }) {
  const { t } = useApp()
  return (
    <span className={`severity-badge ${level}`}>
      <span />
      {t.documents[level]} {t.documents.risk}
    </span>
  )
}

// By default: one PDF (documents page). Pass accept / onFiles / title / sub / browse to take
// several files of other types (the case proof step does this). The sample button only shows
// when onSample is given.
export function FileDropzone({
  busy,
  progress,
  analysing,
  error,
  onFile,
  onFiles,
  onSample,
  accept = "application/pdf,.pdf",
  title,
  sub,
  browse,
}) {
  const { t } = useApp()
  const inputRef = useRef(null)
  const [dragging, setDragging] = useState(false)
  const take = (fileList) => {
    const files = Array.from(fileList ?? [])
    if (files.length === 0) return
    if (onFiles) onFiles(files)
    else onFile?.(files[0])
  }
  const select = (event) => {
    take(event.target.files)
    event.target.value = ""
  }
  const drop = (event) => {
    event.preventDefault()
    setDragging(false)
    take(event.dataTransfer.files)
  }
  if (busy)
    return (
      <div className="upload-state" role="status">
        <div className="upload-loader">
          {analysing ? <LoaderCircle size={31} /> : <UploadCloud size={31} />}
        </div>
        <h2>{analysing ? t.documents.analysing : t.documents.uploading}</h2>
        <p>
          {analysing ? t.documents.analysingSub : `${Math.round(progress)}%`}
        </p>
        <div className="progress-track">
          <span style={{ width: `${progress}%` }} />
        </div>
        <div className="analysis-skeleton">
          <span />
          <span />
          <span />
        </div>
      </div>
    )
  return (
    <div>
      <div
        className={`file-dropzone ${dragging ? "dragging" : ""}`}
        onDragEnter={(event) => {
          event.preventDefault()
          setDragging(true)
        }}
        onDragOver={(event) => event.preventDefault()}
        onDragLeave={() => setDragging(false)}
        onDrop={drop}
        onClick={() => inputRef.current?.click()}
        role="button"
        tabIndex={0}
        onKeyDown={(event) => {
          if (event.key === "Enter" || event.key === " ")
            inputRef.current?.click()
        }}
      >
        <input
          ref={inputRef}
          type="file"
          accept={accept}
          multiple={!!onFiles}
          onChange={select}
          hidden
        />
        <div className="drop-icon">
          <UploadCloud size={27} />
        </div>
        <h2>{title ?? t.documents.dropTitle}</h2>
        <p>{sub ?? t.documents.dropSub}</p>
        <span className="button secondary">{browse ?? t.documents.browse}</span>
      </div>
      {error && (
        <div className="upload-error" role="alert">
          <AlertTriangle size={16} />
          {error}
        </div>
      )}
      {onSample && (
        <button className="sample-button" onClick={onSample}>
          <FileText size={16} />
          {t.documents.sample}
        </button>
      )}
    </div>
  )
}

// Three draft steps by default. Pass `labels` for another flow, and `onStep` to let the user jump
// to a step (the case screen does both).
export function Stepper({ step, labels, onStep, ariaLabel }) {
  const { t } = useApp()
  const items = labels ?? [t.drafts.stepType, t.drafts.stepDetails, t.drafts.stepReview]
  return (
    <ol className="stepper" aria-label={ariaLabel ?? "Draft progress"}>
      {items.map((label, index) => {
        const inner = (
          <>
            <span>{step > index + 1 ? <Check size={14} /> : index + 1}</span>
            <small>{label}</small>
          </>
        )
        return (
          <li
            key={label}
            style={{ width: `${100 / items.length}%` }}
            aria-current={step === index + 1 ? "step" : undefined}
            className={
              step === index + 1 ? "current" : step > index + 1 ? "done" : ""
            }
          >
            {onStep ? (
              <button
                type="button"
                className="step-hit"
                onClick={() => onStep(index + 1)}
              >
                {inner}
              </button>
            ) : (
              inner
            )}
          </li>
        )
      })}
    </ol>
  )
}

export function PaperEditor({ value, onChange, preview = false, emptyText }) {
  if (preview)
    return (
      <div className="paper-editor preview" aria-live="polite">
        {value ? <pre>{value}</pre> : <p>{emptyText}</p>}
      </div>
    )
  return (
    <textarea
      className="paper-editor"
      value={value}
      onChange={(event) => onChange?.(event.target.value)}
      aria-label="Draft letter content"
    />
  )
}

export function ConfirmDialog({
  title,
  body,
  cancel,
  confirm,
  onCancel,
  onConfirm,
}) {
  useEffect(() => {
    const onKey = (event) => {
      if (event.key === "Escape") onCancel()
    }
    document.addEventListener("keydown", onKey)
    return () => document.removeEventListener("keydown", onKey)
  }, [onCancel])
  return (
    <div
      className="dialog-layer"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) onCancel() // click on the dark backdrop
      }}
    >
      <div className="confirm-dialog" role="alertdialog" aria-modal="true">
        <button className="dialog-close" onClick={onCancel} aria-label={cancel}>
          <X size={18} />
        </button>
        <div className="dialog-icon">
          <Trash2 size={21} />
        </div>
        <h2>{title}</h2>
        <p>{body}</p>
        <div>
          <button className="button secondary" onClick={onCancel} autoFocus>
            {cancel}
          </button>
          <button className="button danger-button" onClick={onConfirm}>
            {confirm}
          </button>
        </div>
      </div>
    </div>
  )
}

export function ModuleEmpty({ icon, title, action }) {
  return (
    <div className="module-empty">
      <div>{icon}</div>
      <p>{title}</p>
      {action}
    </div>
  )
}
// Waits a moment before appearing, so a quick load never flashes a skeleton; then fades in.
export function ModuleSkeleton({ cards = 3, delay = 250 }) {
  const [visible, setVisible] = useState(false)
  useEffect(() => {
    const timer = window.setTimeout(() => setVisible(true), delay)
    return () => window.clearTimeout(timer)
  }, [delay])
  if (!visible) return null
  return (
    <div className="module-skeleton" role="status" aria-label="Loading">
      {Array.from({ length: cards }, (_, index) => (
        <div key={index}>
          <span />
          <span />
          <span />
        </div>
      ))}
    </div>
  )
}
