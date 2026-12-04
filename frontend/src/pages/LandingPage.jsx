import {
  ArrowRight,
  BookOpenCheck,
  FileSearch,
  Lock,
  MessageCircleQuestion,
  PenLine,
  ShieldCheck,
} from "lucide-react"
import { Link } from "react-router"
import { useApp } from "../components/AppProvider"
import { Brand, ScalesMark } from "../components/Brand"
import { Mascot } from "../components/Mascot"
import {
  LanguageToggle,
  LegalFooter,
  ThemeToggle,
} from "../components/Controls"

export function LandingPage() {
  const { t, isLoggedIn } = useApp()
  const icons = [MessageCircleQuestion, FileSearch, PenLine]
  return (
    <div className="site-page">
      <header className="site-nav">
        <Brand />
        <nav className="desktop-nav">
          <a href="#features">{t.nav.home}</a>
          <a href="#how">{t.nav.how}</a>
          <a href="#trust">{t.nav.trust}</a>
        </nav>
        <div className="nav-actions">
          <LanguageToggle />
          <ThemeToggle />
          {isLoggedIn ? (
            <Link className="button small" to="/app/chat">
              {t.nav.open}
            </Link>
          ) : (
            <>
              <Link className="text-link desktop-only" to="/login">
                {t.nav.login}
              </Link>
              <Link className="button small" to="/signup">
                {t.nav.signup}
              </Link>
            </>
          )}
        </div>
      </header>
      <main>
        <section className="hero fade-rise">
          <div className="hero-copy">
            <div className="eyebrow">{t.landing.eyebrow}</div>
            <h1>{t.landing.title}</h1>
            <p>{t.landing.sub}</p>
            <div className="hero-actions">
              <Link
                className="button"
                to={isLoggedIn ? "/app/cases/new" : "/signup"}
              >
                {t.landing.ask}
                <ArrowRight size={17} />
              </Link>
              <Link
                className="button secondary"
                to={isLoggedIn ? "/app/drafts" : "/login"}
              >
                {t.landing.draft}
              </Link>
            </div>
            <div className="hero-proof">
              <ShieldCheck size={18} />
              <span>{t.landing.proofActs}</span>
              <span className="dot" />
              <span>{t.landing.proofCited}</span>
            </div>
          </div>
          <div className="hero-art">
            <div className="arch">
              <span className="arch-label">सत्यमेव</span>
              <Mascot mood="wave" size={188} />
              <span className="arch-rule" />
              <p>
                {t.landing.quote[0]}
                <br />
                {t.landing.quote[1]}
              </p>
            </div>
            <div className="floating-note">
              <BookOpenCheck size={19} />
              <span>
                <strong>{t.landing.noteTitle}</strong>
                <small>{t.landing.noteSub}</small>
              </span>
            </div>
          </div>
        </section>
        <section id="features" className="section">
          <div className="eyebrow">{t.landing.featuresEyebrow}</div>
          <h2>{t.landing.featuresTitle}</h2>
          <div className="feature-grid">
            {t.landing.features.map(([title, body], i) => {
              const Icon = icons[i]
              return (
                <article className="feature-card" key={title}>
                  <div className="feature-icon">
                    <Icon size={23} />
                  </div>
                  <h3>{title}</h3>
                  <p>{body}</p>
                  <span className="card-arrow">→</span>
                </article>
              )
            })}
          </div>
        </section>
        <section id="how" className="section how-section">
          <div>
            <div className="eyebrow">{t.landing.howEyebrow}</div>
            <h2>{t.landing.howTitle}</h2>
          </div>
          <div className="steps">
            {t.landing.steps.map(([title, body], i) => (
              <div className="step" key={title}>
                <span>0{i + 1}</span>
                <div>
                  <h3>{title}</h3>
                  <p>{body}</p>
                </div>
              </div>
            ))}
          </div>
        </section>
        <section id="trust" className="trust-strip">
          <div>
            <div className="eyebrow">{t.landing.trustTitle}</div>
            <h2>
              {t.landing.trustHeading[0]}
              <br />
              {t.landing.trustHeading[1]}
            </h2>
          </div>
          <div>
            {t.landing.trust.map((item) => (
              <p key={item}>
                <ShieldCheck size={18} />
                {item}
              </p>
            ))}
            <div className="privacy-note">
              <Lock size={18} />
              <div>
                <strong>{t.landing.privacyTitle}</strong>
                <small>{t.landing.privacyBody}</small>
              </div>
            </div>
          </div>
        </section>
      </main>
      <LegalFooter />
    </div>
  )
}
