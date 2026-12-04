import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react"
import {
  api,
  ApiError,
  prefetch,
  setUnauthorizedHandler,
  storage,
  tokenStore,
} from "../lib/api"
import { en } from "../i18n/en"
import { hi } from "../i18n/hi"

const AppContext = createContext(null)
export function AppProvider({ children }) {
  // Language and theme are remembered between visits (and never crash if storage is blocked)
  const [lang, setLangState] = useState(() =>
    storage.get("lang") === "hi" ? "hi" : "en",
  )
  // First visit: follow the device's light/dark setting. After that, remember the user's choice.
  const [theme, setTheme] = useState(() => {
    const saved = storage.get("theme")
    if (saved === "dark" || saved === "light") return saved
    return window.matchMedia?.("(prefers-color-scheme: dark)").matches
      ? "dark"
      : "light"
  })
  const [user, setUser] = useState(null)
  const [authLoading, setAuthLoading] = useState(() => !!tokenStore.get())
  // true when a saved login exists but the server could not be reached to check it
  const [bootError, setBootError] = useState(false)
  const [bootAttempt, setBootAttempt] = useState(0)
  const [toast, setToast] = useState("")
  const userRef = useRef(null)
  userRef.current = user
  // true while the user is deliberately leaving (logout, deleted account): the app then goes to the
  // home page instead of the login page
  const leavingRef = useRef(false)
  const tRef = useRef(en)
  tRef.current = lang === "en" ? en : hi
  const toastTimer = useRef(0)
  useEffect(() => {
    document.documentElement.dataset.theme = theme
    storage.set("theme", theme)
  }, [theme])

  useEffect(() => {
    document.documentElement.lang = lang
  }, [lang])

  // As soon as we know who is logged in, load their lists in the background so pages open instantly
  useEffect(() => {
    if (user) prefetch.all()
  }, [user?.id])
  // On first load: if a token is saved, check it is still valid and fetch the user
  useEffect(() => {
    if (!tokenStore.get()) return
    let cancelled = false
    setAuthLoading(true)
    setBootError(false)
    api
      .me()
      .then((u) => !cancelled && setUser(u))
      .catch((e) => {
        if (cancelled) return
        // Only a rejected login (401) signs the user out. If the server is just unreachable,
        // keep the saved login and offer a retry instead of throwing it away.
        if (e instanceof ApiError && e.status === 401) tokenStore.clear()
        else setBootError(true)
      })
      .finally(() => !cancelled && setAuthLoading(false))
    return () => {
      cancelled = true
    }
  }, [bootAttempt])
  const logout = useCallback(() => {
    tokenStore.clear()
    setUser(null)
  }, [])
  const setLang = useCallback((next) => {
    setLangState(next)
    storage.set("lang", next)
  }, [])
  const showToast = useCallback((message) => {
    setToast(message)
    window.clearTimeout(toastTimer.current)
    toastTimer.current = window.setTimeout(() => setToast(""), 2200)
  }, [])
  // Any 401 from a protected endpoint (e.g. an expired token) signs the user out and says why
  useEffect(() => {
    setUnauthorizedHandler(() => {
      const wasLoggedIn = !!userRef.current
      tokenStore.clear()
      setUser(null)
      if (wasLoggedIn) showToast(tRef.current.auth.sessionExpired)
    })
    return () => setUnauthorizedHandler(null)
  }, [showToast])
  // ----- profile actions (the profile page calls these) -----
  const updateProfile = useCallback(async (name) => {
    const updated = await api.updateProfile(name)
    setUser(updated)
  }, [])
  const changePassword = useCallback(async (current, next) => {
    // The server signs out every other device and sends back a fresh token for this one
    const res = await api.changePassword(current, next)
    tokenStore.set(res.access_token)
    setUser(res.user)
  }, [])
  const login = useCallback(async (email, password) => {
    const res = await api.login(email.trim(), password)
    leavingRef.current = false
    tokenStore.set(res.access_token)
    setUser(res.user)
  }, [])
  const signup = useCallback(async (name, email, password) => {
    const res = await api.signup(name.trim(), email.trim(), password)
    leavingRef.current = false
    tokenStore.set(res.access_token)
    setUser(res.user)
  }, [])
  const value = useMemo(
    () => ({
      lang,
      setLang,
      theme,
      setTheme,
      toggleTheme: () => setTheme((v) => (v === "light" ? "dark" : "light")),
      t: lang === "en" ? en : hi,
      user,
      isLoggedIn: !!user,
      authLoading,
      bootError,
      leavingRef,
      retryBoot: () => setBootAttempt((n) => n + 1),
      updateProfile,
      changePassword,
      login,
      signup,
      logout,
      toast,
      showToast,
    }),
    [
      lang,
      theme,
      user,
      authLoading,
      bootError,
      toast,
      setLang,
      updateProfile,
      changePassword,
      login,
      signup,
      logout,
      showToast,
    ],
  )
  return (
    <AppContext.Provider value={value}>
      {children}
      {toast && (
        <div className="toast" role="status">
          {toast}
        </div>
      )}
    </AppContext.Provider>
  )
}

export const useApp = () => {
  const value = useContext(AppContext)
  if (!value) throw new Error("useApp must be used within AppProvider")
  return value
}
