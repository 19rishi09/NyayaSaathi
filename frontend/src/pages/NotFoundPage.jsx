import { Link } from "react-router"
import { useApp } from "../components/AppProvider"
import { Brand } from "../components/Brand"
import { LanguageToggle, ThemeToggle } from "../components/Controls"

export function NotFoundPage() {
  const { t } = useApp()
  return (
    <div className="auth-page">
      <header className="auth-nav">
        <span />
        <div>
          <LanguageToggle />
          <ThemeToggle />
        </div>
      </header>
      <main className="auth-wrap fade-rise">
        <div className="auth-card">
          <Brand />
          <div className="gold-double" />
          <h1>{t.notFoundPage.title}</h1>
          <p className="auth-sub">{t.notFoundPage.body}</p>
          <Link className="button full" to="/">
            {t.notFoundPage.home}
          </Link>
        </div>
      </main>
    </div>
  )
}
