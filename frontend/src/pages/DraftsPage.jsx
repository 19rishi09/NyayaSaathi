import { CalendarDays, FilePenLine, Plus } from "lucide-react"
import { useEffect, useState } from "react"
import { Link } from "react-router"
import { useApp } from "../components/AppProvider"
import { ModuleEmpty, ModuleSkeleton } from "../components/ModuleComponents"
import { api, listCache } from "../lib/api"

export function DraftsPage() {
  const { t, lang, showToast } = useApp()
  const [drafts, setDrafts] = useState(listCache.drafts ?? [])
  const [loading, setLoading] = useState(listCache.drafts === null)
  const [loadFailed, setLoadFailed] = useState(false)
  const load = () => {
    setLoadFailed(false)
    api
      .listDrafts()
      .then((list) => {
        listCache.drafts = list
        setDrafts(list)
      })
      .catch((e) => {
        showToast(e.message)
        setLoadFailed(true)
      })
      .finally(() => setLoading(false))
  }
  useEffect(load, [])
  return (
    <div className="module-page fade-rise">
      <header className="module-header action-header">
        <div>
          <span className="eyebrow">{t.drafts.eyebrow}</span>
          <h1>{t.drafts.title}</h1>
          <p>{t.drafts.sub}</p>
        </div>
        <Link className="button" to="/app/drafts/new">
          <Plus size={17} />
          {t.drafts.new}
        </Link>
      </header>
      {loading ? (
        <ModuleSkeleton cards={2} />
      ) : loadFailed && drafts.length === 0 ? (
        <ModuleEmpty
          icon={<FilePenLine size={30} />}
          title={t.drafts.loadFailed}
          action={
            <button
              className="button secondary"
              onClick={() => {
                setLoading(true)
                load()
              }}
            >
              {t.drafts.retry}
            </button>
          }
        />
      ) : drafts.length === 0 ? (
        <ModuleEmpty
          icon={<FilePenLine size={30} />}
          title={t.drafts.empty}
          action={
            <Link className="button" to="/app/drafts/new">
              {t.drafts.new}
            </Link>
          }
        />
      ) : (
        <div className="draft-grid">
          {drafts.map((draft) => (
            <article className="draft-card" key={draft.id}>
              <div className="draft-card-top">
                <span className={`draft-type ${draft.draft_type}`}>
                  {t.drafts.types[draft.draft_type] ??
                    (draft.draft_type === "rti" ? t.drafts.rti : t.drafts.consumer)}
                </span>
                <FilePenLine size={20} />
              </div>
              <h2>{draft.title}</h2>
              <p>
                <CalendarDays size={13} />
                {new Intl.DateTimeFormat(lang === "hi" ? "hi-IN" : "en-IN", {
                  day: "numeric",
                  month: "long",
                  year: "numeric",
                }).format(new Date(draft.created_at))}
              </p>
              <Link className="card-link" to={`/app/drafts/${draft.id}`}>
                {t.drafts.open} <span>→</span>
              </Link>
            </article>
          ))}
        </div>
      )}
    </div>
  )
}
