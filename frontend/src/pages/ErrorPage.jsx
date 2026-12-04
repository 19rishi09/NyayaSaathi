import { useRouteError } from "react-router"
import { useApp } from "../components/AppProvider"
import { Brand } from "../components/Brand"

// Shown when a page crashes unexpectedly, instead of a blank screen or a technical error dump
export function ErrorPage() {
  const { t } = useApp()
  const error = useRouteError()
  if (import.meta.env.DEV) console.error(error)
  return (
    <div className="auth-page">
      <main className="auth-wrap fade-rise">
        <div className="auth-card">
          <Brand />
          <div className="gold-double" />
          <h1>{t.errorPage.title}</h1>
          <p className="auth-sub">{t.errorPage.body}</p>
          <button
            className="button full"
            onClick={() => window.location.reload()}
          >
            {t.errorPage.reload}
          </button>
        </div>
      </main>
    </div>
  )
}
