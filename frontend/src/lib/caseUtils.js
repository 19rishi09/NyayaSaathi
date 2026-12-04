// Small pure helpers for the Cases screens.

export const MAX_FILES = 8
export const MAX_FILE_BYTES = 10 * 1024 * 1024
export const ALLOWED_TYPES = [
  "image/jpeg",
  "image/png",
  "image/webp",
  "application/pdf",
]
export const ACCEPT = "image/jpeg,image/png,image/webp,application/pdf,.jpg,.jpeg,.png,.webp,.pdf"

// The file picker's MIME type can be empty on some systems, so fall back to the extension.
export const isAllowedFile = (file) =>
  ALLOWED_TYPES.includes(file.type) ||
  /\.(jpe?g|png|webp|pdf)$/i.test(file.name || "")

// "consumer_overcharge_mrp" -> "Consumer overcharge mrp" (used when a label is not translated)
export const humanize = (key = "") => {
  const text = String(key).replace(/[_.]+/g, " ").trim()
  return text ? text.charAt(0).toUpperCase() + text.slice(1) : ""
}

export const formatMoney = (value) => {
  if (value === null || value === undefined || value === "") return ""
  const n = Number(value)
  return Number.isFinite(n)
    ? `₹${new Intl.NumberFormat("en-IN", { maximumFractionDigits: 2 }).format(n)}`
    : String(value)
}

export const formatDate = (iso, lang, withTime = false) => {
  if (!iso) return ""
  // "2026-11-16" is a calendar date: read it as local so it never shifts a day
  const d = /^\d{4}-\d{2}-\d{2}$/.test(iso) ? new Date(`${iso}T00:00:00`) : new Date(iso)
  if (Number.isNaN(d.getTime())) return String(iso)
  return new Intl.DateTimeFormat(lang === "hi" ? "hi-IN" : "en-IN", {
    day: "numeric",
    month: "short",
    year: "numeric",
    ...(withTime ? { hour: "2-digit", minute: "2-digit" } : {}),
  }).format(d)
}

// Only ever link to http(s) addresses (a link from the server must not run script)
export const safeUrl = (value) => {
  try {
    const u = new URL(String(value))
    return u.protocol === "https:" || u.protocol === "http:" ? u.href : null
  } catch {
    return null
  }
}

// 0 -> "A", 1 -> "B" ... 26 -> "AA"
export const annexureLetter = (index) => {
  let n = index
  let out = ""
  do {
    out = String.fromCharCode(65 + (n % 26)) + out
    n = Math.floor(n / 26) - 1
  } while (n >= 0)
  return out
}

// Step the user should see when they open a case, from what the server has saved
export const stepForStatus = (status) =>
  ({ intake: 1, evidence: 2, analysed: 3, drafted: 4 })[status] ?? 1

// Keeps a number a number when the user edits it (the server may compare prices as numbers)
export const coerce = (original, text) => {
  const clean = String(text ?? "").trim()
  if (typeof original === "number") {
    if (clean === "") return null
    const n = Number(clean.replace(/,/g, ""))
    return Number.isFinite(n) ? n : clean
  }
  return clean
}

// Best-effort pre-fill for a template field from the facts of the case. The server also fills
// fields from the facts; this only decides which fields are still missing so the form can ask.
export const prefillField = (key, facts = {}, userName = "") => {
  const k = key.toLowerCase()
  const extra = facts.extra ?? {}
  if (extra[key]) return String(extra[key])
  // addresses are never in the facts (and must not be mistaken for the party's name)
  if (/address/.test(k)) return ""
  // these are set by the server from the proof (price charged, MRP printed) or typed by the person
  if (/^(reply_days|registration_number|subject|information_sought)$/.test(k)) return ""
  const parties = facts.parties ?? {}
  const amounts = facts.amounts ?? {}
  const dates = facts.dates ?? {}
  if (/opposite|seller|shop|trader|respondent|authority|department/.test(k))
    return parties.opposite_party ?? ""
  if (/complainant|applicant|sender|^name$|_name$/.test(k))
    return parties.user || userName || ""
  if (/claim|refund|relief_amount/.test(k)) return amounts.claimed != null ? String(amounts.claimed) : ""
  if (/amount|paid|price/.test(k)) return amounts.paid != null ? String(amounts.paid) : ""
  if (/date/.test(k)) return dates.event ?? ""
  if (/issue|facts|narrative|problem|grievance|summary/.test(k)) return facts.summary ?? ""
  return ""
}
