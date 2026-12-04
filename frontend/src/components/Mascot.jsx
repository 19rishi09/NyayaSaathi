import { useApp } from "./AppProvider"

// Billu: an orange tabby cat in an advocate's black coat and white neck bands.
// An original character drawn for NyayaSaathi. Everything is plain SVG, so it stays sharp at any size and needs no image files.
//
// mood: "idle" | "wave" | "talking" | "thinking" | "happy" | "oops"
// `decorative` hides it from screen readers (use when the text next to it already says everything).
const FUR = "#f2993d"
const FUR_DARK = "#cf7424"
const CREAM = "#fff1dc"
const COAT = "#1c2233"
const COAT_LIGHT = "#2c3550"
const INK = "#1b2438"
const GOLD = "#e0a82e"

function Arm({ side }) {
  const flip = side === "right"
  return (
    <g transform={flip ? "translate(200 0) scale(-1 1)" : undefined}>
      <path d="M54 142 C40 160 40 188 50 198 L68 193 C63 177 65 160 71 148 Z" fill={COAT} />
      <rect x="46" y="191" width="22" height="6" rx="3" fill="#fbf7ef" transform="rotate(-6 57 194)" />
      <ellipse cx="57" cy="200" rx="10" ry="8" fill={FUR} />
      <path d="M52 205 v-4 M57 206 v-4 M62 205 v-4" stroke={FUR_DARK} strokeWidth="1.6" strokeLinecap="round" />
    </g>
  )
}

export function Mascot({ mood = "idle", size = 120, decorative = false, className = "" }) {
  const { t } = useApp()
  const happy = mood === "happy"
  const oops = mood === "oops"
  const thinking = mood === "thinking"
  const talking = mood === "talking"
  const wave = mood === "wave"
  const look = thinking ? "translate(4 -4)" : undefined

  return (
    <svg
      className={`mascot mood-${mood} ${className}`}
      width={size}
      height={size * 1.1}
      viewBox="0 0 200 220"
      role={decorative ? undefined : "img"}
      aria-label={decorative ? undefined : t.mascot.name}
      aria-hidden={decorative ? "true" : undefined}
      focusable="false"
    >
      {/* tail, behind everything */}
      <g className="m-tail">
        <path d="M140 200 C186 204 196 150 170 124" fill="none" stroke={FUR} strokeWidth="15" strokeLinecap="round" />
        <path d="M172 130 C166 124 166 120 168 116" fill="none" stroke={FUR_DARK} strokeWidth="15" strokeLinecap="round" opacity="0.9" />
      </g>

      {/* coat and shirt */}
      <ellipse cx="100" cy="214" rx="64" ry="5" fill="#000" opacity="0.1" />
      <path d="M44 208 C42 170 52 142 80 128 L120 128 C148 142 158 170 156 208 Q100 222 44 208 Z" fill={COAT} />
      <path d="M86 128 L114 128 L100 168 Z" fill="#fbf7ef" />
      <path d="M80 128 L100 172 L84 180 L68 142 Z" fill={COAT_LIGHT} />
      <path d="M120 128 L100 172 L116 180 L132 142 Z" fill={COAT_LIGHT} />
      {/* the two white bands advocates wear at the neck */}
      <g>
        <rect x="91" y="134" width="8" height="28" rx="1.5" fill="#ffffff" stroke="#d9d4c7" strokeWidth="0.8" />
        <rect x="101" y="134" width="8" height="28" rx="1.5" fill="#ffffff" stroke="#d9d4c7" strokeWidth="0.8" />
        <path d="M95 140v18M105 140v18" stroke="#e6e1d4" strokeWidth="0.8" />
      </g>
      {/* little gold scales-of-justice badge */}
      <g transform="translate(131 164)">
        <circle r="8" fill={GOLD} />
        <path d="M-4.5 -2.5h9M0 -5v9.5M-2.5 4.5h5" stroke={COAT} strokeWidth="1.3" fill="none" strokeLinecap="round" />
        <path d="M-4.5 -2.5 -6.3 1.4h3.6zM4.5 -2.5 2.7 1.4h3.6z" fill={COAT} />
      </g>

      {/* arms */}
      <Arm side="left" />
      {wave ? (
        <g className="m-wave-arm">
          <path d="M138 150 C164 148 176 128 171 104" fill="none" stroke={COAT} strokeWidth="21" strokeLinecap="round" />
          <rect x="160" y="96" width="22" height="7" rx="3" fill="#fbf7ef" />
          <ellipse cx="171" cy="87" rx="11" ry="10" fill={FUR} />
          <path d="M165 82 v-4 M171 81 v-5 M177 82 v-4" stroke={FUR_DARK} strokeWidth="1.7" strokeLinecap="round" />
        </g>
      ) : (
        <Arm side="right" />
      )}

      {/* ears */}
      <g transform={oops ? "rotate(-14 72 64)" : undefined}>
        <g className="m-ear-l">
          <path d="M52 72 L55 26 L94 48 Z" fill={FUR} stroke={FUR} strokeWidth="6" strokeLinejoin="round" />
          <path d="M61 62 L62 38 L81 50 Z" fill="#f6b0a0" />
        </g>
      </g>
      <g transform={oops ? "rotate(14 128 64)" : undefined}>
        <g className="m-ear-r">
          <path d="M148 72 L145 26 L106 48 Z" fill={FUR} stroke={FUR} strokeWidth="6" strokeLinejoin="round" />
          <path d="M139 62 L138 38 L119 50 Z" fill="#f6b0a0" />
        </g>
      </g>

      {/* head */}
      <ellipse cx="100" cy="88" rx="55" ry="47" fill={FUR} />
      <path d="M100 42 v13 M87 45 l3 10 M113 45 l-3 10" stroke={FUR_DARK} strokeWidth="4.5" strokeLinecap="round" />
      <path d="M48 92 l9 2 M48 100 l9 -1 M152 92 l-9 2 M152 100 l-9 -1" stroke={FUR_DARK} strokeWidth="3.5" strokeLinecap="round" />
      <ellipse cx="100" cy="106" rx="23" ry="17" fill={CREAM} />

      {/* eyes */}
      <g className="m-eyes" transform={look}>
        {happy ? (
          <g fill="none" stroke={INK} strokeWidth="4" strokeLinecap="round">
            <path d="M69 88 Q78 76 87 88" />
            <path d="M113 88 Q122 76 131 88" />
          </g>
        ) : (
          <g className="m-blink">
            {[78, 122].map((x) => (
              <g key={x}>
                <ellipse cx={x} cy="86" rx={oops ? 6 : 8} ry={oops ? 7.5 : 9.5} fill={INK} />
                <circle cx={x - 2.6} cy="82.5" r="2.8" fill="#fff" />
                <circle cx={x + 2.6} cy="89.5" r="1.3" fill="#fff" />
              </g>
            ))}
          </g>
        )}
      </g>
      {/* brows */}
      {thinking && <path d="M66 70 Q76 63 88 68" stroke={FUR_DARK} strokeWidth="3.5" fill="none" strokeLinecap="round" />}
      {oops && (
        <g stroke={FUR_DARK} strokeWidth="3.5" fill="none" strokeLinecap="round">
          <path d="M66 72 L88 64" />
          <path d="M134 72 L112 64" />
        </g>
      )}
      {/* round gold glasses */}
      <g fill="rgba(255,255,255,0.14)" stroke={GOLD} strokeWidth="2.4">
        <circle cx="78" cy="86" r="14" />
        <circle cx="122" cy="86" r="14" />
      </g>
      <path d="M91 84 Q100 79 109 84 M64 82 L55 78 M136 82 L145 78" fill="none" stroke={GOLD} strokeWidth="2.2" strokeLinecap="round" />
      {happy && <g fill="#f08a8a" opacity="0.55"><ellipse cx="62" cy="104" rx="7" ry="4.5" /><ellipse cx="138" cy="104" rx="7" ry="4.5" /></g>}

      {/* nose, mouth, whiskers */}
      <path d="M95 99 Q100 94 105 99 Q100 105 95 99 Z" fill="#e07a7a" />
      {talking ? (
        <g className="m-mouth-talk">
          <path d="M91 108 Q100 124 109 108 Z" fill="#7a3b22" />
          <ellipse cx="100" cy="115" rx="5" ry="3" fill="#e98a8a" />
        </g>
      ) : oops ? (
        <path d="M89 113 q4 -5 8 0 t8 0 t8 0" fill="none" stroke="#7a3b22" strokeWidth="2.4" strokeLinecap="round" />
      ) : happy ? (
        <path d="M100 104 v3 M88 108 Q100 124 112 108 Q100 114 88 108 Z" fill="#7a3b22" stroke="#7a3b22" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
      ) : thinking ? (
        <path d="M100 104 v3 M92 112 Q100 110 108 112" fill="none" stroke="#7a3b22" strokeWidth="2.4" strokeLinecap="round" />
      ) : (
        <path d="M100 104 v3 M100 107 Q93 114 86 109 M100 107 Q107 114 114 109" fill="none" stroke="#7a3b22" strokeWidth="2.4" strokeLinecap="round" />
      )}
      <g stroke="#fff8ec" strokeWidth="1.7" strokeLinecap="round" opacity="0.95">
        <path d="M76 104 L42 98 M76 109 L40 110 M77 114 L44 122" />
        <path d="M124 104 L158 98 M124 109 L160 110 M123 114 L156 122" />
      </g>

      {/* extras for some moods */}
      {thinking && (
        <g className="m-thought">
          <circle cx="152" cy="40" r="3" fill="#cdd6e6" />
          <circle cx="161" cy="30" r="4.5" fill="#cdd6e6" />
          <ellipse cx="178" cy="16" rx="17" ry="12" fill="#e6ecf7" stroke="#cdd6e6" strokeWidth="1.5" />
          <g fill={COAT_LIGHT}><circle cx="170" cy="16" r="2.2" /><circle cx="178" cy="16" r="2.2" /><circle cx="186" cy="16" r="2.2" /></g>
        </g>
      )}
      {oops && <path className="m-drop" d="M150 50 C143 60 145 69 151 69 C157 69 158 60 150 50 Z" fill="#8fd3f4" stroke="#5db7e0" strokeWidth="1" />}
    </svg>
  )
}
