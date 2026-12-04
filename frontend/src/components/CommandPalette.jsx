import { AnimatePresence, motion } from "framer-motion"
import {
  Briefcase,
  Users,
  FilePlus2,
  FileText,
  Languages,
  LogOut,
  MessageSquarePlus,
  MessageSquareText,
  Moon,
  PenLine,
  Search,
  Sun,
  Upload,
  UserRound,
} from "lucide-react"
import { useEffect, useMemo, useRef, useState } from "react"
import { useNavigate } from "react-router"
import { api, listCache } from "../lib/api"
import { useApp } from "./AppProvider"

// Ctrl/Cmd + K: jump anywhere, run a command, or find a chat or draft by its title
export function CommandPalette({ open, onClose, onLogout }) {
  const { t, lang, setLang, theme, toggleTheme } = useApp()
  const navigate = useNavigate()
  const [query, setQuery] = useState("")
  const [index, setIndex] = useState(0)
  const [chats, setChats] = useState(listCache.chats ?? [])
  const [drafts, setDrafts] = useState(listCache.drafts ?? [])
  const [cases, setCases] = useState(listCache.cases ?? [])
  const inputRef = useRef(null)
  const listRef = useRef(null)

  // Each time it opens it must start empty, even if it is reopened while the closing animation is
  // still playing. Resetting during render (before anything is painted) guarantees that.
  const [wasOpen, setWasOpen] = useState(false)
  if (open !== wasOpen) {
    setWasOpen(open)
    if (open) {
      setQuery("")
      setIndex(0)
    }
  }

  // Each time it opens: refresh the chat and draft lists
  useEffect(() => {
    if (!open) return
    setChats(listCache.chats ?? [])
    setDrafts(listCache.drafts ?? [])
    setCases(listCache.cases ?? [])
    let cancelled = false
    api
      .listChats()
      .then((list) => !cancelled && (setChats(list), (listCache.chats = list)))
      .catch(() => {})
    api
      .listDrafts()
      .then((list) => !cancelled && (setDrafts(list), (listCache.drafts = list)))
      .catch(() => {})
    api
      .listCases()
      .then((list) => !cancelled && (setCases(list), (listCache.cases = list)))
      .catch(() => {})
    return () => {
      cancelled = true
    }
  }, [open])

  const items = useMemo(() => {
    const go = (path) => () => navigate(path)
    const actions = [
      { id: "new-chat", group: "actions", label: t.palette.newChat, icon: MessageSquarePlus, run: go("/app/chat") },
      { id: "ask-billu", group: "actions", label: t.palette.askBillu, icon: MessageSquareText, run: go("/app/chat") },
      { id: "new-case", group: "actions", label: t.palette.newCase, icon: Briefcase, run: go("/app/cases/new") },
      { id: "new-draft", group: "actions", label: t.palette.newDraft, icon: FilePlus2, run: go("/app/drafts/new") },
      { id: "upload", group: "actions", label: t.palette.uploadDoc, icon: Upload, run: go("/app/documents") },
      {
        id: "theme",
        group: "actions",
        label: theme === "dark" ? t.palette.themeLight : t.palette.themeDark,
        icon: theme === "dark" ? Sun : Moon,
        run: toggleTheme,
      },
      {
        id: "lang",
        group: "actions",
        label: lang === "en" ? t.palette.toHindi : t.palette.toEnglish,
        icon: Languages,
        run: () => setLang(lang === "en" ? "hi" : "en"),
      },
      { id: "logout", group: "actions", label: t.palette.logout, icon: LogOut, run: onLogout },
      { id: "p-chat", group: "pages", label: t.palette.goChat, icon: MessageSquareText, run: go("/app/chat") },
      { id: "p-lawyers", group: "pages", label: t.palette.goLawyers, icon: Users, run: go("/app/lawyers") },
      { id: "p-cases", group: "pages", label: t.palette.goCases, icon: Briefcase, run: go("/app/cases") },
      { id: "p-docs", group: "pages", label: t.palette.goDocs, icon: FileText, run: go("/app/documents") },
      { id: "p-drafts", group: "pages", label: t.palette.goDrafts, icon: PenLine, run: go("/app/drafts") },
      { id: "p-profile", group: "pages", label: t.palette.goProfile, icon: UserRound, run: go("/app/profile") },
    ]
    const q = query.trim().toLowerCase()
    const match = (label) => !q || label.toLowerCase().includes(q)
    const found = [
      ...actions.filter((a) => match(a.label)),
      // Chats and drafts only show once the user starts typing, so the list stays short
      ...(q
        ? chats
            .filter((c) => match(c.title))
            .slice(0, 6)
            .map((c) => ({
              id: `c-${c.id}`,
              group: "chats",
              label: c.title,
              icon: MessageSquareText,
              run: go(`/app/chat?id=${c.id}`),
            }))
        : []),
      ...(q
        ? cases
            .filter((c) => match(c.title))
            .slice(0, 6)
            .map((c) => ({
              id: `k-${c.id}`,
              group: "cases",
              label: c.title,
              icon: Briefcase,
              run: go(`/app/cases/${c.id}`),
            }))
        : []),
      ...(q
        ? drafts
            .filter((d) => match(d.title))
            .slice(0, 6)
            .map((d) => ({
              id: `d-${d.id}`,
              group: "drafts",
              label: d.title,
              icon: PenLine,
              run: go(`/app/drafts/${d.id}`),
            }))
        : []),
    ]
    return found
  }, [query, chats, drafts, cases, t, lang, theme, navigate, toggleTheme, setLang, onLogout])

  // Always put the cursor in the box when it opens, and let Escape close it from anywhere
  useEffect(() => {
    if (!open) return
    const focus = requestAnimationFrame(() => inputRef.current?.focus())
    const onEscape = (e) => e.key === "Escape" && onClose()
    window.addEventListener("keydown", onEscape)
    return () => {
      cancelAnimationFrame(focus)
      window.removeEventListener("keydown", onEscape)
    }
  }, [open, onClose])

  useEffect(() => setIndex(0), [query])
  // keep the highlighted row visible when moving with the arrow keys
  useEffect(() => {
    listRef.current
      ?.querySelector('[aria-selected="true"]')
      ?.scrollIntoView({ block: "nearest" })
  }, [index])

  const choose = (item) => {
    onClose()
    item.run()
  }
  const onKeyDown = (e) => {
    if (e.key === "ArrowDown") {
      e.preventDefault()
      setIndex((i) => (items.length ? (i + 1) % items.length : 0))
    } else if (e.key === "ArrowUp") {
      e.preventDefault()
      setIndex((i) => (items.length ? (i - 1 + items.length) % items.length : 0))
    } else if (e.key === "Enter") {
      e.preventDefault()
      if (items[index]) choose(items[index])
    } else if (e.key === "Escape") {
      e.preventDefault()
      onClose()
    }
  }

  const groupNames = {
    actions: t.palette.actions,
    pages: t.palette.pages,
    chats: t.palette.chats,
    cases: t.palette.cases,
    drafts: t.palette.drafts,
  }

  return (
    <AnimatePresence>
      {open && (
        <motion.div
          className="palette-layer"
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          transition={{ duration: 0.15 }}
          onMouseDown={(e) => e.target === e.currentTarget && onClose()}
        >
          <motion.div
            className="palette"
            role="dialog"
            aria-modal="true"
            aria-label={t.app.search}
            initial={{ opacity: 0, y: -12, scale: 0.98 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: -8, scale: 0.98 }}
            transition={{ duration: 0.18, ease: "easeOut" }}
          >
            <div className="palette-input">
              <Search size={18} />
              <input
                ref={inputRef}
                autoFocus
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                onKeyDown={onKeyDown}
                placeholder={t.palette.placeholder}
                role="combobox"
                aria-expanded="true"
                aria-controls="palette-list"
                aria-activedescendant={items[index] ? `palette-${items[index].id}` : undefined}
              />
              <kbd>Esc</kbd>
            </div>
            <div className="palette-list" id="palette-list" role="listbox" ref={listRef}>
              {items.length === 0 && <p className="palette-empty">{t.palette.empty}</p>}
              {items.map((item, i) => {
                const Icon = item.icon
                const showGroup = i === 0 || items[i - 1].group !== item.group
                return (
                  <div key={item.id}>
                    {showGroup && <div className="palette-group">{groupNames[item.group]}</div>}
                    <button
                      id={`palette-${item.id}`}
                      role="option"
                      aria-selected={i === index}
                      className={`palette-item ${i === index ? "active" : ""}`}
                      onMouseMove={() => setIndex(i)}
                      onClick={() => choose(item)}
                    >
                      <Icon size={17} />
                      <span>{item.label}</span>
                    </button>
                  </div>
                )
              })}
            </div>
            <div className="palette-foot">{t.palette.hint}</div>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  )
}
