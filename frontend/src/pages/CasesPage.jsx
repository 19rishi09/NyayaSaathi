import { CalendarDays, FolderOpen, Plus, Trash2 } from "lucide-react"
import { useEffect, useState } from "react"
import { Link } from "react-router"
import { useApp } from "../components/AppProvider"
import { StatusChip } from "../components/case/CaseBits"
import {
  ConfirmDialog,
  ModuleEmpty,
  ModuleSkeleton,
} from "../components/ModuleComponents"
import { api, caseErrorText, listCache } from "../lib/api"
import { formatDate } from "../lib/caseUtils"

export function CasesPage() {
  const { t, lang, showToast } = useApp()
  const [cases, setCases] = useState(listCache.cases ?? [])
  const [loading, setLoading] = useState(listCache.cases === null)
  const [loadFailed, setLoadFailed] = useState(false)
  const [deleteId, setDeleteId] = useState(null)
  const load = () => {
    setLoadFailed(false)
    api
      .listCases()
      .then((list) => {
        listCache.cases = list
        setCases(list)
      })
      .catch((e) => {
        showToast(caseErrorText(e, t))
        setLoadFailed(true)
      })
      .finally(() => setLoading(false))
  }
  useEffect(load, [])

  const remove = async () => {
    if (deleteId === null) return
    const id = deleteId
    setDeleteId(null)
    try {
      await api.deleteCase(id)
      listCache.caseDetails.delete(id)
      setCases((all) => {
        const next = all.filter((c) => c.id !== id)
        listCache.cases = next
        return next
      })
      showToast(t.cases.deleted)
    } catch (e) {
      showToast(e?.status ? caseErrorText(e, t) : t.cases.deleteFailed)
    }
  }
  const newButton = (
    <Link className="button" to="/app/cases/new">
      <Plus size={17} />
      {t.cases.new}
    </Link>
  )
  return (
    <div className="module-page fade-rise">
      <header className="module-header action-header">
        <div>
          <span className="eyebrow">{t.cases.eyebrow}</span>
          <h1>{t.cases.title}</h1>
          <p>{t.cases.sub}</p>
        </div>
        {newButton}
      </header>
      {loading ? (
        <ModuleSkeleton cards={2} />
      ) : loadFailed && cases.length === 0 ? (
        <ModuleEmpty
          icon={<FolderOpen size={30} />}
          title={t.cases.loadFailed}
          action={
            <button
              className="button secondary"
              onClick={() => {
                setLoading(true)
                load()
              }}
            >
              {t.cases.retry}
            </button>
          }
        />
      ) : cases.length === 0 ? (
        <ModuleEmpty
          icon={<FolderOpen size={30} />}
          title={t.cases.empty}
          action={newButton}
        />
      ) : (
        <div className="draft-grid case-grid">
          {cases.map((item) => (
            <article className="draft-card case-card" key={item.id}>
              <div className="draft-card-top">
                <StatusChip status={item.status} />
                <button
                  type="button"
                  className="icon-button delete-icon"
                  onClick={() => setDeleteId(item.id)}
                  aria-label={`${t.cases.delete}: ${item.title}`}
                >
                  <Trash2 size={16} />
                </button>
              </div>
              <h2>{item.title}</h2>
              <p>
                <CalendarDays size={13} />
                {t.cases.updated} {formatDate(item.updated_at, lang)}
              </p>
              <Link
                className="card-link"
                to={`/app/cases/${item.id}`}
              >
                {t.cases.open} <span>→</span>
              </Link>
            </article>
          ))}
        </div>
      )}
      {deleteId !== null && (
        <ConfirmDialog
          title={t.cases.deleteTitle}
          body={t.cases.deleteBody}
          cancel={t.cases.cancel}
          confirm={t.cases.confirm}
          onCancel={() => setDeleteId(null)}
          onConfirm={remove}
        />
      )}
    </div>
  )
}
