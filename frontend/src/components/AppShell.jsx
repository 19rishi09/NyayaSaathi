import { MotionConfig, motion } from "framer-motion"
import {
  Briefcase,
  FileText,
  LogOut,
  Menu,
  MessageSquareText,
  PenLine,
  Search,
  Users,
  WifiOff,
  X,
} from "lucide-react"
import { useCallback, useEffect, useRef, useState } from "react"
import {
  Link,
  Navigate,
  NavLink,
  Outlet,
  useLocation,
  useNavigate,
} from "react-router"
import { prefetch } from "../lib/api"
import { useOnline } from "../lib/useOnline"
import { useApp } from "./AppProvider"
import { BilluLauncher } from "./BilluBits"
import { ScalesMark } from "./Brand"
import { CommandPalette } from "./CommandPalette"
import { LanguageToggle, LegalFooter, ThemeToggle } from "./Controls"

// Start loading a page's data as soon as the pointer, focus or finger reaches its link
const warm = (load) => ({
  onMouseEnter: load,
  onFocus: load,
  onTouchStart: load,
})

const isDesktop = () => !window.matchMedia("(max-width: 900px)").matches
const isMac = /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent)

export function AppShell() {
  const {
    t,
    user,
    logout,
    authLoading,
    bootError,
    retryBoot,
    showToast,
    leavingRef,
  } = useApp()
  const navigate = useNavigate()
  const location = useLocation()
  // pinned: opened with the menu button (and the drawer on phones). It moves the page over.
  // hovered: desktop only, while the pointer or keyboard focus is in the sidebar. It overlays the page.
  const [pinned, setPinned] = useState(false)
  const [hovered, setHovered] = useState(false)
  const [paletteOpen, setPaletteOpen] = useState(false)
  const open = pinned || hovered
  const online = useOnline()
  const wasOffline = useRef(false)
  // When the user chooses to leave (logout), the guard below sends them home instead of to /login
  const leave = useCallback(() => {
    leavingRef.current = true
    logout()
    navigate("/", { replace: true })
  }, [logout, navigate, leavingRef])

  // "Back online" message once the connection returns
  useEffect(() => {
    if (!online) wasOffline.current = true
    else if (wasOffline.current) {
      wasOffline.current = false
      showToast(t.app.online)
    }
  }, [online, showToast, t])

  // Ctrl/Cmd + K opens the command palette from anywhere in the app
  useEffect(() => {
    const onKey = (e) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault()
        setPaletteOpen((v) => !v)
      } else if (e.key === "Escape") setPinned(false)
    }
    window.addEventListener("keydown", onKey)
    return () => window.removeEventListener("keydown", onKey)
  }, [])

  const closePalette = useCallback(() => setPaletteOpen(false), [])
  const closeDrawer = () => {
    if (!isDesktop()) setPinned(false)
  }

  // Route guard: checking saved login -> spinner; not logged in -> login page
  if (authLoading)
    return (
      <div className="generation-state" role="status">
        <span className="spinner" />
      </div>
    )
  // A saved login exists but the server did not answer: do not log the user out, let them retry
  if (!user && bootError)
    return (
      <div className="offline-state" role="alert">
        <h1>{t.app.offlineTitle}</h1>
        <p>{t.app.offlineBody}</p>
        <button className="button" onClick={retryBoot}>
          {t.app.retry}
        </button>
      </div>
    )
  // Remember the page that was asked for, so login can bring the user back to it
  if (!user)
    return (
      <Navigate
        to={leavingRef.current ? "/" : "/login"}
        replace
        state={
          leavingRef.current
            ? undefined
            : { from: `${location.pathname}${location.search}` }
        }
      />
    )

  const label = (text) => (
    <motion.span
      animate={{ opacity: open ? 1 : 0, width: open ? "auto" : 0 }}
      transition={{ duration: 0.15 }}
    >
      {text}
    </motion.span>
  )

  return (
    <MotionConfig reducedMotion="user">
      <div className={`app-shell ${pinned ? "sidebar-open" : ""}`}>
        {pinned && (
          <button
            className="mobile-scrim"
            aria-label={t.app.closeMenu}
            onClick={() => setPinned(false)}
          />
        )}
        <motion.aside
          className={`app-sidebar ${open ? "open" : ""}`}
          animate={{ width: open ? 300 : 60 }}
          transition={{ duration: 0.25, ease: "easeInOut" }}
          onMouseEnter={() => isDesktop() && setHovered(true)}
          onMouseLeave={() => setHovered(false)}
          onFocus={() => isDesktop() && setHovered(true)}
          onBlur={(e) => {
            if (!e.currentTarget.contains(e.relatedTarget)) setHovered(false)
          }}
        >
          <div className="sidebar-top">
            <Link to="/" className="brand" aria-label="NyayaSaathi home">
              <ScalesMark />
              {label("NyayaSaathi")}
            </Link>
            <button
              type="button"
              className="icon-button mobile-only sidebar-close"
              onClick={() => setPinned(false)}
              aria-label={t.app.closeMenu}
            >
              <X size={20} />
            </button>
          </div>
          <nav className="app-nav">
            <NavLink
              to="/app/chat"
              onClick={closeDrawer}
              {...warm(prefetch.chats)}
            >
              <MessageSquareText size={19} />
              {label(t.app.chat)}
            </NavLink>
            <NavLink
              to="/app/cases"
              onClick={closeDrawer}
              {...warm(prefetch.cases)}
            >
              <Briefcase size={19} />
              {label(t.app.cases)}
            </NavLink>
            <NavLink to="/app/lawyers" onClick={closeDrawer}>
              <Users size={19} />
              {label(t.app.lawyers)}
            </NavLink>
            <NavLink
              to="/app/documents"
              onClick={closeDrawer}
              {...warm(prefetch.documents)}
            >
              <FileText size={19} />
              {label(t.app.documents)}
            </NavLink>
            <NavLink
              to="/app/drafts"
              onClick={closeDrawer}
              {...warm(prefetch.drafts)}
            >
              <PenLine size={19} />
              {label(t.app.drafts)}
            </NavLink>
          </nav>
          <NavLink
            to="/app/profile"
            className="sidebar-user"
            onClick={closeDrawer}
            title={t.app.profile}
            aria-label={`${t.app.profile}: ${user.name}`}
          >
            <div className="avatar">{user.name.charAt(0).toUpperCase()}</div>
            <motion.div
              animate={{ opacity: open ? 1 : 0, width: open ? "auto" : 0 }}
              transition={{ duration: 0.15 }}
            >
              <strong>{user.name}</strong>
              <small>{user.email}</small>
            </motion.div>
          </NavLink>
          <button
            type="button"
            className="icon-button sidebar-logout"
            onClick={leave}
            aria-label={t.app.logout}
          >
            <LogOut size={19} />
            {label(t.app.logout)}
          </button>
        </motion.aside>
        <main className="app-main">
          {!online && (
            <div className="offline-banner" role="status">
              <WifiOff size={14} />
              {t.app.offline}
            </div>
          )}
          <header className="app-topbar">
            <button
              type="button"
              className="icon-button"
              onClick={() => setPinned((value) => !value)}
              aria-label={pinned ? t.app.closeMenu : t.app.menu}
            >
              <Menu size={20} />
            </button>
            <div className="topbar-search">
              <button
                type="button"
                className="search-trigger"
                onClick={() => setPaletteOpen(true)}
                aria-label={t.app.search}
              >
                <Search size={15} />
                <span>{t.app.search}</span>
                <kbd>{isMac ? "⌘K" : "Ctrl K"}</kbd>
              </button>
            </div>
            <LanguageToggle />
            <ThemeToggle />
            <Link
              to="/app/profile"
              className="topbar-avatar"
              aria-label={t.app.profile}
              title={t.app.profile}
            >
              {user.name.charAt(0).toUpperCase()}
            </Link>
          </header>
          <div className="app-content">
            <motion.div
              key={location.pathname}
              className="route-fade"
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.25, ease: "easeOut" }}
            >
              <Outlet />
            </motion.div>
          </div>
          <LegalFooter />
        </main>
        <BilluLauncher />
        <CommandPalette
          open={paletteOpen}
          onClose={closePalette}
          onLogout={leave}
        />
      </div>
    </MotionConfig>
  )
}
