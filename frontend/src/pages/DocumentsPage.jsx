import { CalendarDays, FileSearch, FileText, Trash2 } from "lucide-react"
import { useEffect, useState } from "react"
import { Link, useNavigate } from "react-router"
import { useApp } from "../components/AppProvider"
import {
  ConfirmDialog,
  FileDropzone,
  ModuleEmpty,
  ModuleSkeleton,
} from "../components/ModuleComponents"
import { api, listCache, makeSamplePdf } from "../lib/api"

// 850 bytes -> "1 KB", 340000 -> "332 KB", 2500000 -> "2.4 MB" (never "0.00 MB")
const formatSize = (bytes) =>
  bytes >= 1024 * 1024
    ? `${(bytes / 1024 / 1024).toFixed(1)} MB`
    : `${Math.max(1, Math.round(bytes / 1024))} KB`
export function DocumentsPage() {
  const { t, lang, showToast } = useApp()
  const navigate = useNavigate()
  const [documents, setDocuments] = useState(listCache.documents ?? [])
  const [busy, setBusy] = useState(false)
  const [analysing, setAnalysing] = useState(false)
  const [progress, setProgress] = useState(0)
  const [error, setError] = useState("")
  const [deleteId, setDeleteId] = useState(null)
  const [loadingList, setLoadingList] = useState(listCache.documents === null)
  const [loadFailed, setLoadFailed] = useState(false)
  const load = () => {
    setLoadFailed(false)
    api
      .listDocuments()
      .then((list) => {
        listCache.documents = list
        setDocuments(list)
      })
      .catch((e) => {
        showToast(e.message)
        setLoadFailed(true)
      })
      .finally(() => setLoadingList(false))
  }
  useEffect(load, [])
  const upload = async (file, filename) => {
    setError("")
    setBusy(true)
    setAnalysing(false)
    setProgress(0)
    try {
      const doc = await api.uploadDocument(file, filename, (pct) => {
        setProgress(pct)
        // bytes are sent; now the server is analysing the document
        if (pct >= 100) setAnalysing(true)
      })
      setAnalysing(true)
      listCache.documents = null // refetch next time the list opens
      navigate(`/app/documents/${doc.id}`)
    } catch (e) {
      setBusy(false)
      setError(e instanceof Error ? e.message : t.documents.wrongType)
    }
  }
  const onFile = (file) => {
    if (
      file.type !== "application/pdf" &&
      !file.name.toLowerCase().endsWith(".pdf")
    ) {
      setError(t.documents.wrongType)
      return
    }
    if (file.size > 10 * 1024 * 1024) {
      setError(t.documents.tooLarge)
      return
    }
    upload(file, file.name)
  }
  const remove = async () => {
    if (deleteId === null) return
    const id = deleteId
    setDeleteId(null)
    try {
      await api.deleteDocument(id)
      setDocuments((all) => {
        const next = all.filter((d) => d.id !== id)
        listCache.documents = next
        return next
      })
      showToast(t.documents.deleted)
    } catch (e) {
      showToast(e instanceof Error ? e.message : t.documents.deleteFailed)
    }
  }
  return (
    <div className="module-page fade-rise">
      <header className="module-header">
        <div>
          <span className="eyebrow">{t.documents.eyebrow}</span>
          <h1>{t.documents.title}</h1>
          <p>{t.documents.sub}</p>
        </div>
      </header>
      <FileDropzone
        busy={busy}
        progress={progress}
        analysing={analysing}
        error={error}
        onFile={onFile}
        onSample={() => upload(makeSamplePdf(), "sample-rental-agreement.pdf")}
      />
      <section className="module-list-section">
        <div className="section-heading">
          <h2>{t.documents.earlier}</h2>
          <span>{documents.length.toString().padStart(2, "0")}</span>
        </div>
        {loadingList ? (
          <ModuleSkeleton />
        ) : loadFailed && documents.length === 0 ? (
          <ModuleEmpty
            icon={<FileSearch size={28} />}
            title={t.documents.loadFailed}
            action={
              <button
                className="button secondary"
                onClick={() => {
                  setLoadingList(true)
                  load()
                }}
              >
                {t.documents.retry}
              </button>
            }
          />
        ) : documents.length === 0 ? (
          <ModuleEmpty
            icon={<FileSearch size={28} />}
            title={t.documents.empty}
          />
        ) : (
          <div className="document-list">
            {documents.map((document) => (
              <article className="document-row" key={document.id}>
                <div className="document-file-icon">
                  <FileText size={21} />
                  <small>PDF</small>
                </div>
                <div className="document-meta">
                  <h3>{document.filename}</h3>
                  <p>
                    {formatSize(document.size_bytes)}
                    <span />
                    <CalendarDays size={12} />
                    {new Intl.DateTimeFormat(
                      lang === "hi" ? "hi-IN" : "en-IN",
                      {
                        day: "numeric",
                        month: "short",
                        year: "numeric",
                      },
                    ).format(new Date(document.uploaded_at))}
                  </p>
                </div>
                <Link
                  className="text-action"
                  to={`/app/documents/${document.id}`}
                >
                  {t.documents.open}
                </Link>
                <button
                  className="icon-button delete-icon"
                  onClick={() => setDeleteId(document.id)}
                  aria-label={`${t.documents.delete} ${document.filename}`}
                >
                  <Trash2 size={17} />
                </button>
              </article>
            ))}
          </div>
        )}
      </section>
      {deleteId && (
        <ConfirmDialog
          title={t.documents.deleteTitle}
          body={t.documents.deleteBody}
          cancel={t.documents.cancel}
          confirm={t.documents.confirm}
          onCancel={() => setDeleteId(null)}
          onConfirm={remove}
        />
      )}
    </div>
  )
}
