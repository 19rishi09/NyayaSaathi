import {
  ArrowLeft,
  Copy,
  Download,
  FileWarning,
  Pencil,
  Printer,
  Save,
  Trash2,
} from "lucide-react"
import { useEffect, useRef, useState } from "react"
import { Link, useBlocker, useNavigate, useParams } from "react-router"
import { useApp } from "../components/AppProvider"
import {
  ConfirmDialog,
  ModuleEmpty,
  ModuleSkeleton,
  PaperEditor,
} from "../components/ModuleComponents"
import { useAnnexures } from "../components/case/useAnnexures"
import { api, listCache } from "../lib/api"
import { annexureLetter } from "../lib/caseUtils"
import { copyText } from "../lib/clipboard"

export function DraftEditorPage() {
  const { draftId } = useParams()
  const { t, showToast } = useApp()
  const navigate = useNavigate()
  const id = Number(draftId)
  // Opened from the list? Then we already have it: show it at once and refresh quietly.
  const cachedDraft = () => listCache.drafts?.find((d) => d.id === id) ?? null
  const [draft, setDraft] = useState(cachedDraft)
  const [title, setTitle] = useState(() => cachedDraft()?.title ?? "")
  const [content, setContent] = useState(() => cachedDraft()?.content ?? "")
  const [renaming, setRenaming] = useState(false)
  const [confirming, setConfirming] = useState(false)
  const [saving, setSaving] = useState(false)
  const [loading, setLoading] = useState(() => cachedDraft() === null)
  const [loadError, setLoadError] = useState(false)
  const [attempt, setAttempt] = useState(0)
  const edited = useRef(false) // the user has typed: do not overwrite their text with the refreshed copy
  const leaving = useRef(false) // set when we navigate away on purpose (after delete)
  const saveRef = useRef(() => {})
  // A draft made from a case prints that case's proof photos as annexures
  const { items: annexures, loading: annexLoading } = useAnnexures(draft)
  const dirty =
    !!draft && (content !== draft.content || title.trim() !== draft.title)

  useEffect(() => {
    let cancelled = false
    const cached = cachedDraft()
    edited.current = false
    setDraft(cached)
    setTitle(cached?.title ?? "")
    setContent(cached?.content ?? "")
    setLoading(cached === null)
    setLoadError(false)
    api
      .getDraft(id)
      .then((d) => {
        if (cancelled) return
        setDraft(d)
        if (!edited.current) {
          setTitle(d.title)
          setContent(d.content)
        }
      })
      .catch((e) => {
        if (cancelled) return
        // Only a missing draft shows "not found"; other errors keep what is on screen
        if (e.status === 404 || e.status === 422) setDraft(null)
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

  // Protect unsaved work: browser close/refresh, and leaving this page inside the app
  useEffect(() => {
    if (!dirty) return
    const warn = (event) => {
      event.preventDefault()
      event.returnValue = ""
    }
    window.addEventListener("beforeunload", warn)
    return () => window.removeEventListener("beforeunload", warn)
  }, [dirty])
  const blocker = useBlocker(
    ({ currentLocation, nextLocation }) =>
      dirty &&
      !leaving.current &&
      currentLocation.pathname !== nextLocation.pathname,
  )
  // Ctrl+S / Cmd+S saves
  useEffect(() => {
    const onKey = (event) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "s") {
        event.preventDefault()
        saveRef.current()
      }
    }
    document.addEventListener("keydown", onKey)
    return () => document.removeEventListener("keydown", onKey)
  }, [])
  if (loading)
    return (
      <div className="module-page">
        <ModuleSkeleton cards={4} />
      </div>
    )
  if (!draft && loadError)
    return (
      <ModuleEmpty
        icon={<FileWarning size={30} />}
        title={t.drafts.loadFailed}
        action={
          <button
            className="button secondary"
            onClick={() => {
              setLoading(true)
              setAttempt((n) => n + 1)
            }}
          >
            {t.drafts.retry}
          </button>
        }
      />
    )
  if (!draft)
    return (
      <ModuleEmpty
        icon={<FileWarning size={30} />}
        title={t.drafts.notFound}
        action={
          <Link className="button secondary" to="/app/drafts">
            {t.drafts.title}
          </Link>
        }
      />
    )
  const save = async () => {
    if (saving || !dirty) return
    setSaving(true)
    try {
      const updated = await api.updateDraft(draft.id, {
        title: title.trim() || draft.title,
        content,
      })
      listCache.drafts = null
      setDraft(updated)
      setTitle(updated.title)
      setRenaming(false)
      showToast(t.drafts.saved)
    } catch (e) {
      showToast(e instanceof Error ? e.message : t.drafts.saveFailed)
    } finally {
      setSaving(false)
    }
  }
  saveRef.current = save
  const copy = async () => {
    const ok = await copyText(content)
    showToast(ok ? t.drafts.copied : t.chat.copyFailed)
  }
  const download = () => {
    const blob = new Blob([content], { type: "text/plain;charset=utf-8" })
    const url = URL.createObjectURL(blob)
    const link = window.document.createElement("a")
    link.href = url
    link.download = `${title.replace(/[\\/:*?"<>|]+/g, "_").trim() || "draft"}.txt`
    window.document.body.appendChild(link) // Firefox needs the link to be in the page
    link.click()
    link.remove()
    URL.revokeObjectURL(url)
    showToast(t.drafts.downloadToast)
  }
  const remove = async () => {
    try {
      await api.deleteDraft(draft.id)
      listCache.drafts = null
      leaving.current = true
      showToast(t.drafts.deleted)
      navigate("/app/drafts")
    } catch (e) {
      setConfirming(false)
      showToast(e instanceof Error ? e.message : t.drafts.deleteFailed)
    }
  }
  return (
    <div className="module-page editor-page fade-rise">
      <Link className="back-link" to="/app/drafts">
        <ArrowLeft size={16} />
        {t.drafts.title}
      </Link>
      <header className="editor-header">
        <div>
          <span className="eyebrow">{t.drafts.editTitle}</span>
          {renaming ? (
            <input
              className="title-input"
              value={title}
              onChange={(event) => {
                edited.current = true
                setTitle(event.target.value)
              }}
              autoFocus
              onKeyDown={(event) => {
                if (event.key === "Enter") save()
              }}
            />
          ) : (
            <h1>{title}</h1>
          )}
        </div>
        <button
          className="text-action"
          onClick={() => setRenaming((value) => !value)}
        >
          <Pencil size={15} />
          {t.drafts.rename}
        </button>
      </header>
      {content.startsWith("[DEMO DRAFT") && (
        <div className="demo-banner">
          <FileWarning size={16} />
          {t.drafts.demoBanner}
        </div>
      )}
      <div className="editor-toolbar">
        <button className="button" onClick={save} disabled={saving || !dirty}>
          <Save size={16} />
          {t.drafts.save}
        </button>
        <button className="button secondary" onClick={copy}>
          <Copy size={16} />
          {t.drafts.copy}
        </button>
        <button className="button secondary" onClick={download}>
          <Download size={16} />
          {t.drafts.download}
        </button>
        <button
          className="button secondary"
          onClick={() => window.print()}
          disabled={annexLoading}
        >
          <Printer size={16} />
          {t.drafts.print}
        </button>
        <button
          className="button editor-delete"
          onClick={() => setConfirming(true)}
        >
          <Trash2 size={16} />
          {t.drafts.delete}
        </button>
      </div>
      {dirty && <p className="unsaved-note">{t.drafts.unsaved}</p>}
      {annexures.length > 0 && (
        <p className="annexure-note">
          {t.drafts.annexureNote.replace("{n}", annexures.length)}
        </p>
      )}
      <PaperEditor
        value={content}
        onChange={(value) => {
          edited.current = true
          setContent(value)
        }}
      />
      {/* Only visible when printing or saving as PDF: the letter, without the app around it */}
      <div className="print-sheet" aria-hidden="true">
        <h1>{title}</h1>
        <pre>{content}</pre>
        {annexures.length > 0 && (
          <section className="print-annexures">
            <h2>{t.drafts.annexures}</h2>
            {annexures.map((a, i) => (
              <figure className="print-annexure" key={a.id}>
                {a.url ? (
                  <img src={a.url} alt="" />
                ) : (
                  <div className="annexure-pdf">
                    {a.filename} ({t.drafts.annexurePdf})
                  </div>
                )}
                <figcaption>
                  {t.drafts.annexure} {annexureLetter(i)}:{" "}
                  {t.cases.proof.docTypes[a.type] ?? a.type}, {a.filename}
                </figcaption>
              </figure>
            ))}
          </section>
        )}
      </div>
      {blocker.state === "blocked" && (
        <ConfirmDialog
          title={t.drafts.unsavedTitle}
          body={t.drafts.unsavedBody}
          cancel={t.drafts.stay}
          confirm={t.drafts.leave}
          onCancel={() => blocker.reset()}
          onConfirm={() => blocker.proceed()}
        />
      )}
      {confirming && (
        <ConfirmDialog
          title={t.drafts.deleteTitle}
          body={t.drafts.deleteBody}
          cancel={t.drafts.cancel}
          confirm={t.drafts.confirm}
          onCancel={() => setConfirming(false)}
          onConfirm={remove}
        />
      )}
    </div>
  )
}
