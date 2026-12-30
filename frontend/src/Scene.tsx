/** Decorative hero illustration: an airliner climbing out at sunrise. */
export default function Scene() {
  const windows = Array.from({ length: 21 }, (_, i) => 262 + i * 17)
  return (
    <svg className="scene" viewBox="0 0 1440 760" preserveAspectRatio="xMaxYMax slice" aria-hidden="true">
      <defs>
        <linearGradient id="sky" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#0f4c81" />
          <stop offset=".5" stopColor="#4f94c4" />
          <stop offset=".8" stopColor="#f6c9a0" />
          <stop offset="1" stopColor="#f9b080" />
        </linearGradient>
        <linearGradient id="body" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#ffffff" />
          <stop offset=".6" stopColor="#eef4f8" />
          <stop offset="1" stopColor="#a9c0d1" />
        </linearGradient>
      </defs>
      <rect width="1440" height="760" fill="url(#sky)" />
      <circle cx="1130" cy="590" r="74" fill="#fff0d2" />
      <g fill="#fff" opacity=".5">
        <path d="M720 150q30-34 72-18 26-40 74-18 40-12 56 22 44 0 52 22H690q4-10 30-8z" />
        <path d="M1160 470q24-26 56-14 24-30 62-10 36-8 46 20 30 0 38 16h-226q4-12 24-12z" />
        <path d="M80 540q30-32 70-16 28-34 72-12 40-8 54 22 36 0 44 18H50q4-14 30-12z" />
      </g>
      <path d="M0 662q180-60 380-20t380-20 380 10 300-26v154H0z" fill="#8d8fa3" />
      <path d="M0 700q240-34 520-12t920-16v88H0z" fill="#3d5570" />
      <g fill="#22394f">
        <path d="M1290 704l8-120h24l8 120z" />
        <path d="M1278 552h64l-9 34h-46zM1284 542h52v8h-52zM1308 512h4v30h-4z" />
        <path d="M900 704v-34q110-44 220 0t150 0v34z" />
        <path d="M0 704h1440v56H0z" />
      </g>
      <path d="M1284 558h52l-4 14h-44z" fill="#ffd9a0" />
      <path d="M918 682h340v8H918z" fill="#ffd9a0" />
      <g fill="#fff" opacity=".8">
        {Array.from({ length: 12 }, (_, i) => <rect key={i} x={i * 124 + 20} y="732" width="62" height="4" />)}
      </g>
      <g transform="translate(690 262) rotate(-11 380 130)">
        {/* far wing, tail, body, near wing with engine */}
        <path d="M400 112L500 34l28 2-44 80z" fill="#8ba6ba" />
        <path d="M112 104L48-32h52q14 0 22 12l84 116z" fill="#e5482d" />
        <path d="M78-32h22q14 0 22 12l84 116h-30z" fill="#c33a22" />
        <path d="M44 112Q120 88 220 86h400q64 2 104 40 10 10-8 18-44 20-120 20H260Q130 160 44 112z" fill="url(#body)" />
        <path d="M44 112q86 48 216 52h336q76 0 120-20-60 8-130 8H270Q150 146 44 112z" fill="#0f4c81" />
        <path d="M660 97q26 8 42 20l-34 1q-10-8-8-21z" fill="#17334b" />
        {windows.map((x) => <rect key={x} x={x} y="107" width="8" height="12" rx="4" fill="#17334b" />)}
        <path d="M236 98h11v30h-11zM632 98h11v32h-11z" fill="none" stroke="#a9c0d1" strokeWidth="2" />
        <path d="M130 116L54 134l-22-2 52-26z" fill="#c8d8e3" />
        <path d="M392 188h76q14 2 14 18t-14 18h-70q-18-6-18-18t12-18z" fill="#dbe6ed" />
        <path d="M464 188q18 0 18 18t-18 18q-8-18 0-36z" fill="#17334b" />
        <path d="M468 142L270 250l-34 2 110-112z" fill="#c8d8e3" />
        <path d="M468 142L270 250l-34 2 4-4 24-4 170-102z" fill="#8ba6ba" />
      </g>
    </svg>
  )
}
