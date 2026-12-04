import { animate } from "framer-motion"
import {
  Download,
  KeyRound,
  Palette,
  ShieldAlert,
  Trash2,
  UserRound,
  X,
} from "lucide-react"
import { useEffect, useRef, useState } from "react"
import { useNavigate } from "react-router"
import { useApp } from "../components/AppProvider"
import { PasswordField } from "../components/PasswordField"
import { api, ApiError } from "../lib/api"

// Numbers count up from 0 when they first appear
function CountUp({ value }) {
  const [shown, setShown] = useState(0)
  useEffect(() => {
    const controls = animate(0, value, {
      duration: 0.8,
      ease: "easeOut",
      onUpdate: (latest) => setShown(Math.round(latest)),
    })
    return () => controls.stop()
  }, [value])
  return <>{shown}</>
}

const bytes = (text) => new TextEncoder().encode(text).length

export function ProfilePage() {
  const {
    t,
    lang,
    setLang,
    theme,
    setTheme,
    user,
    updateProfile,
    changePassword,
    logout,
    showToast,
    leavingRef,
  } = useApp()
  const navigate = useNavigate()
  const mounted = useRef(true)
  useEffect(() => {
    mounted.current = true
    return () => {
      mounted.current = false
    }
  }, [])

  // ----- activity numbers -----
  const [stats, setStats] = useState(null)
  const [statsFailed, setStatsFailed] = useState(false)
  useEffect(() => {
    let cancelled = false
    api
      .getStats()
      .then((s) => !cancelled && setStats(s))
      .catch(() => !cancelled && setStatsFailed(true))
    return () => {
      cancelled = true
    }
  }, [])

  // ----- account details -----
  const [name, setName] = useState(user.name)
  const [nameError, setNameError] = useState("")
  const [savingName, setSavingName] = useState(false)
  const nameChanged = name.trim().replace(/\s+/g, " ") !== user.name
  const saveName = async (e) => {
    e.preventDefault()
    const clean = name.trim().replace(/\s+/g, " ")
    if (clean.length < 2) return setNameError(t.profile.nameError)
    setNameError("")
    setSavingName(true)
    try {
      await updateProfile(clean)
      if (mounted.current) setName(clean)
      showToast(t.profile.saved)
    } catch (err) {
      if (mounted.current) setNameError(err.message)
    } finally {
      if (mounted.current) setSavingName(false)
    }
  }

  // ----- password -----
  const [pw, setPw] = useState({ current: "", next: "", confirm: "" })
  const [pwErrors, setPwErrors] = useState({})
  const [savingPw, setSavingPw] = useState(false)
  const setPwField = (key) => (value) => {
    setPw((p) => ({ ...p, [key]: value }))
    setPwErrors((e) => ({ ...e, [key]: undefined, form: undefined }))
  }
  const savePassword = async (e) => {
    e.preventDefault()
    if (savingPw) return
    const errors = {}
    if (!pw.current) errors.current = t.profile.currentRequired
    if (pw.next.length < 8) errors.next = t.auth.passwordError
    else if (bytes(pw.next) > 72) errors.next = t.auth.passwordLong
    else if (pw.next === pw.current) errors.next = t.profile.sameAsOld
    if (pw.confirm !== pw.next) errors.confirm = t.profile.mismatch
    setPwErrors(errors)
    if (Object.keys(errors).length) return
    setSavingPw(true)
    try {
      await changePassword(pw.current, pw.next)
      if (!mounted.current) return
      setPw({ current: "", next: "", confirm: "" })
      showToast(t.profile.changed)
    } catch (err) {
      if (!mounted.current) return
      if (err instanceof ApiError && err.status === 400)
        setPwErrors({ current: t.profile.wrongCurrent })
      else setPwErrors({ form: err.message })
    } finally {
      if (mounted.current) setSavingPw(false)
    }
  }

  // ----- export -----
  const [exporting, setExporting] = useState(false)
  const exportData = async () => {
    setExporting(true)
    try {
      const data = await api.exportData()
      const blob = new Blob([JSON.stringify(data, null, 2)], {
        type: "application/json",
      })
      const url = URL.createObjectURL(blob)
      const link = document.createElement("a")
      link.href = url
      link.download = "nyayasaathi-my-data.json"
      document.body.appendChild(link)
      link.click()
      link.remove()
      URL.revokeObjectURL(url)
      showToast(t.profile.exported)
    } catch (err) {
      showToast(err.message)
    } finally {
      if (mounted.current) setExporting(false)
    }
  }

  // ----- delete account -----
  const [deleting, setDeleting] = useState(false)
  const [deletePassword, setDeletePassword] = useState("")
  const [deleteError, setDeleteError] = useState("")
  const [deleteBusy, setDeleteBusy] = useState(false)
  const closeDelete = () => {
    if (deleteBusy) return
    setDeleting(false)
    setDeletePassword("")
    setDeleteError("")
  }
  useEffect(() => {
    if (!deleting) return
    const onKey = (e) => e.key === "Escape" && closeDelete()
    window.addEventListener("keydown", onKey)
    return () => window.removeEventListener("keydown", onKey)
  })
  const confirmDelete = async (e) => {
    e.preventDefault()
    if (!deletePassword || deleteBusy) return
    setDeleteBusy(true)
    setDeleteError("")
    try {
      await api.deleteAccount(deletePassword)
      // tell the app this is a deliberate exit, so it goes home instead of to the login page
      leavingRef.current = true
      navigate("/", { replace: true })
      logout()
      showToast(t.profile.deleted)
    } catch (err) {
      if (!mounted.current) return
      setDeleteError(
        err instanceof ApiError && err.status === 400
          ? t.profile.wrongCurrent
          : err.message,
      )
      setDeleteBusy(false)
    }
  }

  const memberSince = new Date(user.created_at).toLocaleDateString(
    lang === "hi" ? "hi-IN" : "en-IN",
    { year: "numeric", month: "long", day: "numeric" },
  )
  const tiles = [
    ["chats", t.profile.chats],
    ["messages", t.profile.messages],
    ["documents", t.profile.documents],
    ["drafts", t.profile.drafts],
    ["cases", t.profile.cases],
  ]

  return (
    <div className="module-page profile-page fade-rise">
      <header className="profile-hero">
        <div className="profile-avatar" aria-hidden="true">
          {user.name.charAt(0).toUpperCase()}
        </div>
        <div>
          <span className="eyebrow">{t.profile.title}</span>
          <h1>{user.name}</h1>
          <p>
            {user.email}
            <span className="dot" />
            {t.profile.memberSince} {memberSince}
          </p>
        </div>
      </header>

      <section className="profile-stats" aria-label={t.profile.activity}>
        {tiles.map(([key, text]) => (
          <div className="stat-tile" key={key}>
            <strong>
              {stats ? <CountUp value={stats[key] ?? 0} /> : statsFailed ? "–" : "…"}
            </strong>
            <span>{text}</span>
          </div>
        ))}
      </section>
      {statsFailed && <p className="profile-note">{t.profile.statsFailed}</p>}

      <div className="profile-grid">
        <section className="profile-card" aria-labelledby="pf-account">
          <h2 id="pf-account">
            <UserRound size={19} />
            {t.profile.account}
          </h2>
          <p className="profile-sub">{t.profile.accountSub}</p>
          <form className="profile-form" onSubmit={saveName} noValidate>
            <label>
              {t.profile.name}
              <input
                value={name}
                onChange={(e) => {
                  setName(e.target.value)
                  setNameError("")
                }}
                autoComplete="name"
                maxLength={100}
                aria-invalid={!!nameError}
              />
              {nameError && <span className="field-error">{nameError}</span>}
            </label>
            <label>
              {t.profile.email}
              <input value={user.email} disabled readOnly />
              <small className="field-hint">{t.profile.emailNote}</small>
            </label>
            <div className="profile-actions">
              <button
                className="button"
                disabled={!nameChanged || savingName}
              >
                {savingName ? t.profile.saving : t.profile.save}
              </button>
            </div>
          </form>
        </section>

        <section className="profile-card" aria-labelledby="pf-security">
          <h2 id="pf-security">
            <KeyRound size={19} />
            {t.profile.security}
          </h2>
          <p className="profile-sub">{t.profile.securitySub}</p>
          <form className="profile-form" onSubmit={savePassword} noValidate>
            <PasswordField
              label={t.profile.current}
              value={pw.current}
              onChange={setPwField("current")}
              error={pwErrors.current}
              autoComplete="current-password"
            />
            <PasswordField
              label={t.profile.newPassword}
              value={pw.next}
              onChange={setPwField("next")}
              error={pwErrors.next}
              autoComplete="new-password"
              placeholder={t.auth.passwordPlaceholder}
              showStrength
            />
            <PasswordField
              label={t.profile.confirm}
              value={pw.confirm}
              onChange={setPwField("confirm")}
              error={pwErrors.confirm}
              autoComplete="new-password"
            />
            <p className="profile-note">{t.profile.tips}</p>
            {pwErrors.form && (
              <p className="form-error" role="alert">
                {pwErrors.form}
              </p>
            )}
            <div className="profile-actions">
              <button className="button" disabled={savingPw}>
                {savingPw ? t.profile.updating : t.profile.update}
              </button>
            </div>
          </form>
        </section>

        <section className="profile-card" aria-labelledby="pf-prefs">
          <h2 id="pf-prefs">
            <Palette size={19} />
            {t.profile.preferences}
          </h2>
          <p className="profile-sub">{t.profile.preferencesSub}</p>
          <div className="pref-row">
            <span>{t.profile.language}</span>
            <div className="segmented" role="group" aria-label={t.profile.language}>
              <button
                type="button"
                className={lang === "en" ? "active" : ""}
                aria-pressed={lang === "en"}
                onClick={() => setLang("en")}
              >
                English
              </button>
              <button
                type="button"
                className={lang === "hi" ? "active" : ""}
                aria-pressed={lang === "hi"}
                onClick={() => setLang("hi")}
              >
                हिंदी
              </button>
            </div>
          </div>
          <div className="pref-row">
            <span>{t.profile.appearance}</span>
            <div className="segmented" role="group" aria-label={t.profile.appearance}>
              <button
                type="button"
                className={theme === "light" ? "active" : ""}
                aria-pressed={theme === "light"}
                onClick={() => setTheme("light")}
              >
                {t.profile.light}
              </button>
              <button
                type="button"
                className={theme === "dark" ? "active" : ""}
                aria-pressed={theme === "dark"}
                onClick={() => setTheme("dark")}
              >
                {t.profile.dark}
              </button>
            </div>
          </div>
        </section>

        <section className="profile-card" aria-labelledby="pf-data">
          <h2 id="pf-data">
            <Download size={19} />
            {t.profile.data}
          </h2>
          <p className="profile-sub">{t.profile.dataSub}</p>
          <div className="profile-actions left">
            <button
              className="button secondary"
              onClick={exportData}
              disabled={exporting}
            >
              <Download size={16} />
              {exporting ? t.profile.exporting : t.profile.export}
            </button>
          </div>
        </section>

        <section className="profile-card danger-card" aria-labelledby="pf-danger">
          <h2 id="pf-danger">
            <ShieldAlert size={19} />
            {t.profile.danger}
          </h2>
          <p className="profile-sub">{t.profile.dangerSub}</p>
          <div className="profile-actions left">
            <button
              className="button danger-outline"
              onClick={() => setDeleting(true)}
            >
              <Trash2 size={16} />
              {t.profile.deleteButton}
            </button>
          </div>
        </section>
      </div>

      {deleting && (
        <div
          className="dialog-layer"
          onMouseDown={(e) => e.target === e.currentTarget && closeDelete()}
        >
          <form
            className="confirm-dialog"
            role="alertdialog"
            aria-modal="true"
            aria-labelledby="delete-title"
            onSubmit={confirmDelete}
          >
            <button
              type="button"
              className="dialog-close"
              onClick={closeDelete}
              aria-label={t.profile.cancel}
            >
              <X size={18} />
            </button>
            <div className="dialog-icon">
              <Trash2 size={22} />
            </div>
            <h2 id="delete-title">{t.profile.deleteTitle}</h2>
            <p>{t.profile.deleteBody}</p>
            <div className="dialog-field profile-form">
              <PasswordField
                label={t.profile.deletePassword}
                value={deletePassword}
                onChange={(v) => {
                  setDeletePassword(v)
                  setDeleteError("")
                }}
                error={deleteError}
                autoComplete="current-password"
                autoFocus
              />
            </div>
            <div>
              <button
                type="button"
                className="button secondary"
                onClick={closeDelete}
                disabled={deleteBusy}
              >
                {t.profile.cancel}
              </button>
              <button
                className="button danger-button"
                disabled={!deletePassword || deleteBusy}
              >
                {deleteBusy ? t.auth.loading : t.profile.deleteConfirm}
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  )
}
