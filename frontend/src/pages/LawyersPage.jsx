import {
  ExternalLink,
  Globe,
  LifeBuoy,
  Mail,
  MapPin,
  Phone,
  Search,
  ShieldCheck,
  X,
} from "lucide-react"
import { useEffect, useRef, useState } from "react"
import { createPortal } from "react-dom"
import { useSearchParams } from "react-router"
import { useApp } from "../components/AppProvider"
import { BilluTip } from "../components/BilluBits"
import { ModuleEmpty, ModuleSkeleton } from "../components/ModuleComponents"
import { api } from "../lib/api"
import { safeUrl } from "../lib/caseUtils"

const PAGE = 12
const EXPERIENCE = [5, 10, 15, 20]

const telHref = (phone) => `tel:${String(phone).replace(/[^\d+]/g, "")}`
const emailOk = (value) => /^[^\s@<>]+@[^\s@<>]+\.[^\s@<>]+$/.test(value || "")
const initials = (name) =>
  name
    .replace(/^(adv\.?|advocate|dr\.?)\s+/i, "")
    .split(/\s+/)
    .slice(0, 2)
    .map((w) => w.charAt(0).toUpperCase())
    .join("")
const validPoint = (l) =>
  Number.isFinite(l.lat) && Number.isFinite(l.lon) && Math.abs(l.lat) <= 90 && Math.abs(l.lon) <= 180
const googleMaps = (query) =>
  `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(query)}`
const osmEmbed = (lat, lon) =>
  `https://www.openstreetmap.org/export/embed.html?bbox=${lon - 0.012}%2C${lat - 0.007}%2C${lon + 0.012}%2C${lat + 0.007}&layer=mapnik&marker=${lat}%2C${lon}`
const osmLink = (lat, lon) =>
  `https://www.openstreetmap.org/?mlat=${lat}&mlon=${lon}#map=15/${lat}/${lon}`

function Badges({ lawyer }) {
  const { t } = useApp()
  const b = t.lawyers.badges
  return (
    <div className="lawyer-badges">
      {lawyer.is_demo ? (
        <span className="badge demo">{b.demo}</span>
      ) : lawyer.verified ? (
        <span className="badge ok">
          <ShieldCheck size={12} />
          {b.verified}
        </span>
      ) : (
        <span className="badge warn">{b.unverified}</span>
      )}
    </div>
  )
}

function HelpCard({ item }) {
  const { t } = useApp()
  const site = safeUrl(item.website)
  return (
    <article className="help-card">
      <span className="help-kind">{t.lawyers.kinds[item.kind] ?? item.kind}</span>
      <h3>{item.name}</h3>
      <p>{item.description}</p>
      <div className="help-actions">
        {item.phone && (
          <a className="button small" href={telHref(item.phone)}>
            <Phone size={14} />
            {t.lawyers.call} {item.phone}
          </a>
        )}
        {site && (
          <a className="button secondary small" href={site} target="_blank" rel="noopener noreferrer">
            <Globe size={14} />
            {t.lawyers.website}
          </a>
        )}
      </div>
    </article>
  )
}

function LawyerPanel({ lawyer, onClose }) {
  const { t } = useApp()
  const c = t.lawyers
  const site = safeUrl(lawyer.website)
  const point = validPoint(lawyer)
  const query = [lawyer.name, lawyer.address, lawyer.city, lawyer.state].filter(Boolean).join(", ")
  useEffect(() => {
    const onKey = (e) => e.key === "Escape" && onClose()
    document.addEventListener("keydown", onKey)
    return () => document.removeEventListener("keydown", onKey)
  }, [onClose])
  // A portal: the page around it fades in with a transform, which would otherwise make "fixed" mean "fixed to the page"
  return createPortal(
    <>
      <button className="panel-scrim" aria-label={c.close} onClick={onClose} />
      <aside className="lawyer-panel" role="dialog" aria-label={lawyer.name}>
        <header>
          <div className="lawyer-initials big">{initials(lawyer.name)}</div>
          <div>
            <h2>{lawyer.name}</h2>
            <p>{[lawyer.city, lawyer.state].filter(Boolean).join(", ")}</p>
            <Badges lawyer={lawyer} />
          </div>
          <button className="icon-button" onClick={onClose} aria-label={c.close}>
            <X size={19} />
          </button>
        </header>
        <div className="lawyer-panel-body">
          <div className="chip-row">
            {lawyer.specialties.map((s) => (
              <span className="chip" key={s.key}>
                {s.label}
              </span>
            ))}
          </div>
          <dl className="facts-grid">
            {lawyer.years_experience != null && (
              <div>
                <dt>{c.experience}</dt>
                <dd>{c.years.replace("{n}", lawyer.years_experience)}</dd>
              </div>
            )}
            {lawyer.languages.length > 0 && (
              <div>
                <dt>{c.languages}</dt>
                <dd>{lawyer.languages.join(", ")}</dd>
              </div>
            )}
            {lawyer.bar_council_no && (
              <div>
                <dt>{c.barNo}</dt>
                <dd>{lawyer.bar_council_no}</dd>
              </div>
            )}
            {lawyer.address && (
              <div>
                <dt>{c.address}</dt>
                <dd>{lawyer.address}</dd>
              </div>
            )}
          </dl>
          {lawyer.bio && (
            <>
              <h3 className="mini-heading">{c.about}</h3>
              <p className="lawyer-bio">{lawyer.bio}</p>
            </>
          )}
          <div className="help-actions">
            {lawyer.phone && (
              <a className="button small" href={telHref(lawyer.phone)}>
                <Phone size={14} />
                {c.call} {lawyer.phone}
              </a>
            )}
            {emailOk(lawyer.email) && (
              <a className="button secondary small" href={`mailto:${lawyer.email}`}>
                <Mail size={14} />
                {c.email}
              </a>
            )}
            {site && (
              <a className="button secondary small" href={site} target="_blank" rel="noopener noreferrer">
                <Globe size={14} />
                {c.website}
              </a>
            )}
          </div>
          <h3 className="mini-heading">{c.viewMap}</h3>
          {point ? (
            <>
              <iframe
                className="lawyer-map"
                title={c.mapTitle.replace("{name}", lawyer.name)}
                src={osmEmbed(lawyer.lat, lawyer.lon)}
                loading="lazy"
                referrerPolicy="no-referrer"
                sandbox="allow-scripts allow-same-origin"
              />
              {!lawyer.coords_exact && <p className="case-sub">{c.mapApprox}</p>}
              <div className="help-actions">
                <a className="button secondary small" href={osmLink(lawyer.lat, lawyer.lon)} target="_blank" rel="noopener noreferrer">
                  <ExternalLink size={14} />
                  {c.openOsm}
                </a>
                <a className="button secondary small" href={googleMaps(query)} target="_blank" rel="noopener noreferrer">
                  <ExternalLink size={14} />
                  {c.openMaps}
                </a>
              </div>
            </>
          ) : (
            <>
              <p className="case-sub">{c.noMap}</p>
              <div className="help-actions">
                <a className="button secondary small" href={googleMaps(query)} target="_blank" rel="noopener noreferrer">
                  <ExternalLink size={14} />
                  {c.openMaps}
                </a>
              </div>
            </>
          )}
          <p className="advice-note disclaimer">{c.disclaimer}</p>
        </div>
      </aside>
    </>,
    document.body,
  )
}

export function LawyersPage() {
  const { t, lang, showToast } = useApp()
  const c = t.lawyers
  const [params, setParams] = useSearchParams()
  const [options, setOptions] = useState({ specialties: [], cities: [], languages: [] })
  const [aid, setAid] = useState([])
  // what the person has chosen in the form, and what was last searched
  const [form, setForm] = useState(() => ({
    specialty: params.get("specialty") ?? "",
    city: params.get("city") ?? "",
    min_experience: params.get("min_experience") ?? "",
    language: params.get("language") ?? "",
    q: params.get("q") ?? "",
  }))
  const [applied, setApplied] = useState(form)
  const [items, setItems] = useState([])
  const [total, setTotal] = useState(0)
  const [loading, setLoading] = useState(true)
  const [loadingMore, setLoadingMore] = useState(false)
  const [failed, setFailed] = useState(false)
  const [selected, setSelected] = useState(null)
  const run = useRef(0)

  useEffect(() => {
    let alive = true
    api.lawyerOptions(lang).then((o) => alive && setOptions(o)).catch(() => {})
    api.legalAid(lang).then((a) => alive && setAid(a)).catch(() => {})
    return () => {
      alive = false
    }
  }, [lang])

  const search = (filters, append = false, offset = 0) => {
    const mine = ++run.current
    append ? setLoadingMore(true) : setLoading(true)
    setFailed(false)
    return api
      .listLawyers({ ...filters, limit: PAGE, offset }, lang)
      .then((res) => {
        if (mine !== run.current) return
        setTotal(res.total)
        setItems((old) => (append ? [...old, ...res.items] : res.items))
      })
      .catch((e) => {
        if (mine !== run.current) return
        setFailed(true)
        showToast(e?.message || c.loadFailed)
      })
      .finally(() => {
        if (mine === run.current) {
          setLoading(false)
          setLoadingMore(false)
        }
      })
  }
  useEffect(() => {
    search(applied)
  }, [applied, lang])

  const apply = (next) => {
    setApplied(next)
    const clean = Object.fromEntries(Object.entries(next).filter(([, v]) => v))
    setParams(clean, { replace: true })
  }
  const set = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.value }))
  const specialtyLabel = options.specialties.find((s) => s.key === applied.specialty)?.label

  return (
    <div className="module-page lawyers-page fade-rise">
      <header className="module-header">
        <div>
          <span className="eyebrow">{c.eyebrow}</span>
          <h1>{c.title}</h1>
          <p>{c.sub}</p>
        </div>
      </header>

      <BilluTip mood="idle">{c.billuSays}</BilluTip>

      {aid.length > 0 && (
        <section className="free-help">
          <div className="free-help-head">
            <LifeBuoy size={22} />
            <div>
              <h2>{c.freeTitle}</h2>
              <p>{c.freeSub}</p>
            </div>
          </div>
          <div className="help-grid">
            {aid.map((item) => (
              <HelpCard item={item} key={item.id} />
            ))}
          </div>
          {aid.some((i) => !i.verified) && <p className="unverified-badge">{c.freeNote}</p>}
        </section>
      )}

      <form
        className="lawyer-filters"
        onSubmit={(e) => {
          e.preventDefault()
          apply(form)
        }}
      >
        <h2>{c.filters.title}</h2>
        <div className="filter-grid">
          <label>
            <span>{c.filters.specialty}</span>
            <select value={form.specialty} onChange={set("specialty")}>
              <option value="">{c.filters.any}</option>
              {options.specialties.map((s) => (
                <option key={s.key} value={s.key}>
                  {s.label}
                </option>
              ))}
            </select>
          </label>
          <label>
            <span>{c.filters.city}</span>
            <select value={form.city} onChange={set("city")}>
              <option value="">{c.filters.any}</option>
              {options.cities.map((city) => (
                <option key={city} value={city}>
                  {city}
                </option>
              ))}
            </select>
          </label>
          <label>
            <span>{c.filters.experience}</span>
            <select value={form.min_experience} onChange={set("min_experience")}>
              <option value="">{c.filters.any}</option>
              {EXPERIENCE.map((years, i) => (
                <option key={years} value={years}>
                  {c.experienceOptions[i]}
                </option>
              ))}
            </select>
          </label>
          <label>
            <span>{c.filters.language}</span>
            <select value={form.language} onChange={set("language")}>
              <option value="">{c.filters.any}</option>
              {options.languages.map((l) => (
                <option key={l.key} value={l.key}>
                  {l.label}
                </option>
              ))}
            </select>
          </label>
          <label className="wide">
            <span>{c.filters.keywords}</span>
            <input
              value={form.q}
              maxLength={100}
              onChange={set("q")}
              placeholder={c.filters.keywordsPlaceholder}
            />
          </label>
        </div>
        <div className="step-nav">
          <button type="submit" className="button">
            <Search size={16} />
            {c.filters.search}
          </button>
          <button
            type="button"
            className="button secondary"
            onClick={() => {
              const empty = { specialty: "", city: "", min_experience: "", language: "", q: "" }
              setForm(empty)
              apply(empty)
            }}
          >
            {c.filters.reset}
          </button>
        </div>
      </form>

      <section className="lawyer-results" aria-live="polite">
        <div className="section-heading">
          <h2>{c.resultsTitle}</h2>
          <span>{loading ? "…" : c.count.replace("{n}", total)}</span>
        </div>
        {loading ? (
          <ModuleSkeleton cards={3} />
        ) : failed && items.length === 0 ? (
          <ModuleEmpty
            icon={<Search size={30} />}
            title={c.loadFailed}
            action={
              <button className="button secondary" onClick={() => search(applied)}>
                {c.retry}
              </button>
            }
          />
        ) : items.length === 0 ? (
          <div className="lawyer-empty">
            <BilluTip mood="thinking">
              {c.none} {c.noneSub}
            </BilluTip>
            <div className="help-actions">
              <a
                className="button secondary"
                href={googleMaps(`${specialtyLabel ?? ""} lawyer ${applied.city ? `in ${applied.city}` : "near me"}`.trim())}
                target="_blank"
                rel="noopener noreferrer"
              >
                <MapPin size={15} />
                {c.mapSearch}
              </a>
              <a
                className="button secondary"
                href={googleMaps(`District Bar Association ${applied.city || ""}`.trim())}
                target="_blank"
                rel="noopener noreferrer"
              >
                <ExternalLink size={15} />
                {c.barSearch}
              </a>
            </div>
          </div>
        ) : (
          <>
            <div className="lawyer-grid">
              {items.map((l) => (
                <article className="lawyer-card" key={l.id}>
                  <div className="lawyer-card-top">
                    <div className="lawyer-initials" aria-hidden="true">
                      {initials(l.name)}
                    </div>
                    <div>
                      <h3>{l.name}</h3>
                      <p>
                        <MapPin size={12} />
                        {[l.city, l.state].filter(Boolean).join(", ")}
                      </p>
                    </div>
                  </div>
                  <div className="chip-row">
                    {l.specialties.slice(0, 3).map((s) => (
                      <span className="chip" key={s.key}>
                        {s.label}
                      </span>
                    ))}
                  </div>
                  <p className="lawyer-meta">
                    {l.years_experience != null && c.years.replace("{n}", l.years_experience)}
                    {l.years_experience != null && l.languages.length > 0 && " · "}
                    {l.languages.join(", ")}
                  </p>
                  <Badges lawyer={l} />
                  <button className="card-link" onClick={() => setSelected(l)}>
                    {c.view} <span>→</span>
                  </button>
                </article>
              ))}
            </div>
            {items.length < total && (
              <div className="step-nav end">
                <button
                  className="button secondary"
                  disabled={loadingMore}
                  onClick={() => search(applied, true, items.length)}
                >
                  {c.showMore}
                </button>
              </div>
            )}
          </>
        )}
      </section>

      <section className="lawyer-tips">
        <h2>{c.tipsTitle}</h2>
        <ul className="hint-list">
          {c.tips.map((tip) => (
            <li key={tip}>
              <span aria-hidden="true">✓</span>
              {tip}
            </li>
          ))}
        </ul>
        <p className="advice-note disclaimer">{c.disclaimer}</p>
      </section>

      {selected && <LawyerPanel lawyer={selected} onClose={() => setSelected(null)} />}
    </div>
  )
}
