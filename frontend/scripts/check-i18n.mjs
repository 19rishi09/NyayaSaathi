// Checks that English and Hindi have exactly the same keys (and the same array lengths).
// Run with: npm run check:i18n
import { en } from "../src/i18n/en.js"
import { hi } from "../src/i18n/hi.js"

const problems = []
const walk = (a, b, path) => {
  const isObj = (v) => v && typeof v === "object" && !Array.isArray(v)
  if (Array.isArray(a) || Array.isArray(b)) {
    if (!Array.isArray(a) || !Array.isArray(b)) return problems.push(`${path}: one side is not a list`)
    if (a.length !== b.length)
      problems.push(`${path}: list length differs (en ${a.length}, hi ${b.length})`)
    a.forEach((item, i) => {
      if (i < b.length && (typeof item === "object") !== (typeof b[i] === "object"))
        problems.push(`${path}[${i}]: shape differs`)
      else if (typeof item === "object" && i < b.length) walk(item, b[i], `${path}[${i}]`)
    })
    return
  }
  if (isObj(a) && isObj(b)) {
    for (const key of Object.keys(a)) {
      if (!(key in b)) problems.push(`${path}.${key}: missing in Hindi`)
      else walk(a[key], b[key], `${path}.${key}`)
    }
    for (const key of Object.keys(b))
      if (!(key in a)) problems.push(`${path}.${key}: missing in English`)
    return
  }
  if (typeof a !== typeof b) problems.push(`${path}: type differs`)
  else if (typeof a === "string" && !a.trim() !== !b.trim())
    problems.push(`${path}: empty in one language only`)
  // placeholders such as {n} or {name} must match on both sides
  else if (typeof a === "string") {
    const ph = (s) => (s.match(/\{[a-z]+\}/g) || []).sort().join(",")
    if (ph(a) !== ph(b)) problems.push(`${path}: placeholders differ (${ph(a)} vs ${ph(b)})`)
  }
}
walk(en, hi, "t")
if (problems.length) {
  console.error(`Translation check FAILED (${problems.length} problems):`)
  problems.forEach((p) => console.error("  - " + p))
  process.exit(1)
}
console.log("Translation check passed: English and Hindi have the same keys.")
