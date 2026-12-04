import { Link } from "react-router"

export function ScalesMark({ large = false }) {
  return (
    <svg
      className={large ? "scales large" : "scales"}
      viewBox="0 0 64 64"
      aria-hidden="true"
    >
      <path d="M32 8v44M18 54h28M23 14h18M32 8l-5 6M32 8l5 6M13 22h38M17 22 9 38h16l-8-16Zm30 0-8 16h16l-8-16Z" />
      <path d="M9 38c1 5 15 5 16 0M39 38c1 5 15 5 16 0" />
    </svg>
  )
}

export function Brand({ compact = false }) {
  return (
    <Link to="/" className="brand" aria-label="NyayaSaathi home">
      <ScalesMark />
      <span>{compact ? "NS" : "NyayaSaathi"}</span>
    </Link>
  )
}
