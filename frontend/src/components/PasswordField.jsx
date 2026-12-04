import { Eye, EyeOff } from "lucide-react"
import { useState } from "react"
import { useApp } from "./AppProvider"

// 0 = too short ... 4 = strong. Only a guide for the user: the server enforces the real rules.
export function passwordStrength(password) {
  if (password.length < 8) return 0
  let score = 1
  if (/[a-z]/.test(password) && /[A-Z]/.test(password)) score++
  if (/\d/.test(password)) score++
  if (/[^A-Za-z0-9]/.test(password) || password.length >= 12) score++
  return Math.min(score, 4)
}

export function PasswordField({
  label,
  value,
  onChange,
  error,
  autoComplete,
  placeholder,
  showStrength = false,
  autoFocus = false,
}) {
  const { t } = useApp()
  const [show, setShow] = useState(false)
  const strength = passwordStrength(value)
  return (
    <label>
      {label}
      <div className="password-field">
        <input
          value={value}
          onChange={(e) => onChange(e.target.value)}
          type={show ? "text" : "password"}
          autoComplete={autoComplete}
          placeholder={placeholder}
          aria-invalid={!!error}
          autoFocus={autoFocus}
        />
        <button
          type="button"
          onClick={() => setShow((v) => !v)}
          aria-label={show ? t.auth.hide : t.auth.show}
        >
          {show ? <EyeOff size={18} /> : <Eye size={18} />}
        </button>
      </div>
      {showStrength && value && (
        <div className="strength" data-level={strength} aria-live="polite">
          <div className="strength-bars" aria-hidden="true">
            {[1, 2, 3, 4].map((n) => (
              <span key={n} className={n <= strength ? "on" : ""} />
            ))}
          </div>
          <small>
            {t.profile.strengthLabel}: {t.profile.strength[strength]}
          </small>
        </div>
      )}
      {error && <span className="field-error">{error}</span>}
    </label>
  )
}
