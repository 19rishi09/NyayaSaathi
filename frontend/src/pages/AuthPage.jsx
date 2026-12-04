import { ArrowLeft, Eye, EyeOff } from "lucide-react"
import { useState } from "react"
import { Link, Navigate, useLocation, useNavigate } from "react-router"
import { ApiError } from "../lib/api"
import { useApp } from "../components/AppProvider"
import { Brand } from "../components/Brand"
import { LanguageToggle, ThemeToggle } from "../components/Controls"

export function AuthPage({ mode }) {
  const { t, login, signup, isLoggedIn, authLoading } = useApp()
  const navigate = useNavigate()
  // AppShell sends logged-out visitors here and remembers the page they wanted
  const wanted = useLocation().state?.from
  const target =
    typeof wanted === "string" && wanted.startsWith("/app") ? wanted : "/app/chat"
  const [form, setForm] = useState({ name: "", email: "", password: "" })
  const [show, setShow] = useState(false)
  const [loading, setLoading] = useState(false)
  const [errors, setErrors] = useState({})
  const submit = async (e) => {
    e.preventDefault()
    const next = {}
    if (mode === "signup" && form.name.trim().length < 2)
      next.name = t.auth.nameError
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(form.email.trim()))
      next.email = t.auth.emailError
    // The server hashes passwords with bcrypt, which accepts at most 72 bytes
    // (a Hindi letter takes 3 bytes), so check bytes, not characters.
    if (mode === "signup" && form.password.length < 8)
      next.password = t.auth.passwordError
    else if (new TextEncoder().encode(form.password).length > 72)
      next.password = t.auth.passwordLong
    else if (!form.password) next.password = t.auth.passwordError
    setErrors(next)
    if (Object.keys(next).length) return
    setLoading(true)
    try {
      if (mode === "signup") await signup(form.name, form.email, form.password)
      else await login(form.email, form.password)
      navigate(target, { replace: true })
    } catch (err) {
      setLoading(false)
      const status = err instanceof ApiError ? err.status : 0
      const message = err instanceof Error ? err.message : ""
      // Map backend responses onto the field the message belongs to
      if (status === 409) setErrors({ email: t.auth.taken })
      else if (status === 401) setErrors({ password: t.auth.wrong })
      else if (status === 422) setErrors({ form: message })
      else
        setErrors({
          form: message || t.auth.genericError,
        })
    }
  }
  const field = (key, value) => {
    setForm((v) => ({ ...v, [key]: value }))
    setErrors((v) => ({ ...v, [key]: "" }))
  }
  if (!authLoading && isLoggedIn) return <Navigate to={target} replace />
  return (
    <div className="auth-page">
      <header className="auth-nav">
        <Link to="/" className="back-link">
          <ArrowLeft size={17} />
          {t.auth.home}
        </Link>
        <div>
          <LanguageToggle />
          <ThemeToggle />
        </div>
      </header>
      <main className="auth-wrap fade-rise">
        <div className="auth-card">
          <Brand />
          <div className="gold-double" />
          <h1>{mode === "login" ? t.auth.loginTitle : t.auth.signupTitle}</h1>
          <p className="auth-sub">
            {mode === "login" ? t.auth.loginSub : t.auth.signupSub}
          </p>
          <form onSubmit={submit} noValidate>
            {mode === "signup" && (
              <label>
                {t.auth.name}
                <input
                  value={form.name}
                  onChange={(e) => field("name", e.target.value)}
                  autoComplete="name"
                  placeholder={t.auth.namePlaceholder}
                  aria-invalid={!!errors.name}
                />
                {errors.name && (
                  <span className="field-error">{errors.name}</span>
                )}
              </label>
            )}
            <label>
              {t.auth.email}
              <input
                value={form.email}
                onChange={(e) => field("email", e.target.value)}
                type="email"
                autoComplete="email"
                placeholder="you@example.com"
                aria-invalid={!!errors.email}
              />
              {errors.email && (
                <span className="field-error">{errors.email}</span>
              )}
            </label>
            <label>
              {t.auth.password}
              <div className="password-field">
                <input
                  value={form.password}
                  onChange={(e) => field("password", e.target.value)}
                  type={show ? "text" : "password"}
                  autoComplete={
                    mode === "login" ? "current-password" : "new-password"
                  }
                  placeholder={t.auth.passwordPlaceholder}
                  aria-invalid={!!errors.password}
                />
                <button
                  type="button"
                  onClick={() => setShow((v) => !v)}
                  aria-label={show ? t.auth.hide : t.auth.show}
                >
                  {show ? <EyeOff size={18} /> : <Eye size={18} />}
                </button>
              </div>
              {errors.password && (
                <span className="field-error">{errors.password}</span>
              )}
            </label>
            {errors.form && (
              <span className="field-error" role="alert">
                {errors.form}
              </span>
            )}
            <button className="button full auth-submit" disabled={loading}>
              {loading ? (
                <>
                  <span className="spinner" />
                  {t.auth.loading}
                </>
              ) : mode === "login" ? (
                t.auth.login
              ) : (
                t.auth.signup
              )}
            </button>
          </form>
          <p className="auth-switch">
            {mode === "login" ? t.auth.new : t.auth.existing}{" "}
            <Link to={mode === "login" ? "/signup" : "/login"}>
              {mode === "login" ? t.auth.create : t.auth.back}
            </Link>
          </p>
        </div>
      </main>
    </div>
  )
}
