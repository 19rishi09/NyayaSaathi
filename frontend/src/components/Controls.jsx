import { Check, ChevronDown, Moon, Sun } from "lucide-react"
import { useEffect, useRef, useState } from "react"
import { useApp } from "./AppProvider"

// Small flags drawn in the code itself, so the language menu never depends on another website
function Flag({ code }) {
  if (code === "in")
    return (
      <svg className="flag-svg" viewBox="0 0 30 20" aria-hidden="true">
        <rect width="30" height="6.67" fill="#FF9933" />
        <rect y="6.67" width="30" height="6.66" fill="#FFFFFF" />
        <rect y="13.33" width="30" height="6.67" fill="#138808" />
        <circle cx="15" cy="10" r="2.6" fill="none" stroke="#000080" strokeWidth=".6" />
        <circle cx="15" cy="10" r=".7" fill="#000080" />
      </svg>
    )
  return (
    <svg className="flag-svg" viewBox="0 0 60 40" preserveAspectRatio="none" aria-hidden="true">
      <rect width="60" height="40" fill="#012169" />
      <path d="M0 0L60 40M60 0L0 40" stroke="#fff" strokeWidth="7" />
      <path d="M0 0L60 40M60 0L0 40" stroke="#C8102E" strokeWidth="2.5" />
      <path d="M30 0V40M0 20H60" stroke="#fff" strokeWidth="11" />
      <path d="M30 0V40M0 20H60" stroke="#C8102E" strokeWidth="6.5" />
    </svg>
  )
}

export function LanguageToggle() {
  const { lang, setLang } = useApp()
  const [open, setOpen] = useState(false)
  const dropdownRef = useRef(null)
  const languages = [
    { code: "en", label: "English", flag: "gb", country: "United Kingdom" },
    { code: "hi", label: "हिंदी", flag: "in", country: "India" },
  ]
  const selected = languages.find((language) => language.code === lang) ?? languages[0]

  useEffect(() => {
    const closeOnOutsideClick = (event) => {
      if (!dropdownRef.current?.contains(event.target)) setOpen(false)
    }
    const closeOnEscape = (event) => event.key === "Escape" && setOpen(false)
    document.addEventListener("mousedown", closeOnOutsideClick)
    document.addEventListener("keydown", closeOnEscape)
    return () => {
      document.removeEventListener("mousedown", closeOnOutsideClick)
      document.removeEventListener("keydown", closeOnEscape)
    }
  }, [])

  return (
    <div className="language-dropdown" ref={dropdownRef}>
      <button
        type="button"
        className="language-trigger"
        aria-expanded={open}
        aria-haspopup="listbox"
        aria-label="Choose language"
        onClick={() => setOpen((value) => !value)}
      >
        <Flag code={selected.flag} />
        <span>{selected.label}</span>
        <ChevronDown size={14} />
      </button>
      {open && (
        <div className="language-menu" role="listbox" aria-label="Languages">
          {languages.map((language) => (
            <button
              type="button"
              key={language.code}
              role="option"
              aria-selected={language.code === lang}
              className={`language-option ${language.code === lang ? "selected" : ""}`}
              onClick={() => {
                setLang(language.code)
                setOpen(false)
              }}
            >
              <Flag code={language.flag} />
              <span>{language.label}</span>
              {language.code === lang && <Check size={14} />}
            </button>
          ))}
        </div>
      )}
    </div>
  )
}

export function ThemeToggle() {
  const { theme, toggleTheme } = useApp()
  return (
    <button
      className="icon-button"
      onClick={toggleTheme}
      aria-label={
        theme === "light" ? "Switch to dark mode" : "Switch to light mode"
      }
    >
      {theme === "light" ? <Moon size={18} /> : <Sun size={18} />}
    </button>
  )
}

export function LegalFooter() {
  const { t } = useApp()
  return <footer className="legal-footer">{t.footer}</footer>
}
