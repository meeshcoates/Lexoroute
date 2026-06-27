import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'

const C = {
  ink: '#0D1117',
  ink2: '#111A24',
  navy: '#1B2A3B',
  parchment: '#E8DFC8',
  parchmentDim: '#c9c0a8',
  copper: '#B87333',
  copperBright: '#d98e4a',
  slate: '#8FA3B1',
  slateDim: '#5d6e7a',
  hairline: 'rgba(143,163,177,0.12)',
}

type GlobeOpts = { speed?: number; startAngle?: number }

function drawGlobe(canvas: HTMLCanvasElement, opts: GlobeOpts): () => void {
  const ctx = canvas.getContext('2d')
  if (!ctx) return () => {}
  const dpr = Math.min(window.devicePixelRatio || 1, 2)
  const size = canvas.clientWidth || 480
  canvas.width = size * dpr
  canvas.height = size * dpr
  ctx.scale(dpr, dpr)
  const R = size * 0.42
  const cx = size / 2
  const cy = size / 2
  let angle = opts.startAngle ?? 0
  const speed = opts.speed ?? 0.18
  let raf = 0

  function project(lat: number, lng: number, rot: number) {
    const phi = (lat * Math.PI) / 180
    const lam = ((lng + rot) * Math.PI) / 180
    return {
      x: cx + R * Math.cos(phi) * Math.sin(lam),
      y: cy - R * Math.sin(phi),
      z: R * Math.cos(phi) * Math.cos(lam),
    }
  }

  type P = { x: number; y: number; z: number }
  function strokeSegs(pts: P[], color: string, w: number) {
    let run: P[] = []
    const flush = () => {
      if (run.length > 1 && ctx) {
        ctx.beginPath()
        ctx.moveTo(run[0].x, run[0].y)
        for (let i = 1; i < run.length; i++) ctx.lineTo(run[i].x, run[i].y)
        ctx.strokeStyle = color
        ctx.lineWidth = w
        ctx.stroke()
      }
      run = []
    }
    pts.forEach((p) => (p.z > 0 ? run.push(p) : flush()))
    flush()
  }

  const arc = [
    { lat: 51.5, lng: -0.1 },
    { lat: 41.9, lng: 12.5 },
    { lat: 41.4, lng: 60.6 },
    { lat: 41.5, lng: 60.6 },
  ]

  function frame() {
    if (!ctx) return
    ctx.clearRect(0, 0, size, size)
    const grad = ctx.createRadialGradient(cx - R * 0.3, cy - R * 0.3, R * 0.05, cx, cy, R)
    grad.addColorStop(0, 'rgba(30,52,72,0.55)')
    grad.addColorStop(1, 'rgba(10,21,32,0.15)')
    ctx.beginPath()
    ctx.arc(cx, cy, R, 0, Math.PI * 2)
    ctx.fillStyle = grad
    ctx.fill()

    for (let lat = -60; lat <= 60; lat += 30) {
      const pts: P[] = []
      for (let lng = 0; lng <= 360; lng += 4) pts.push(project(lat, lng, angle))
      strokeSegs(pts, 'rgba(143,163,177,0.13)', 0.6)
    }
    for (let lng = 0; lng < 360; lng += 30) {
      const pts: P[] = []
      for (let lat = -90; lat <= 90; lat += 4) pts.push(project(lat, lng, angle))
      strokeSegs(pts, 'rgba(143,163,177,0.13)', 0.6)
    }

    const ap = arc.map((p) => project(p.lat, p.lng, angle))
    strokeSegs(ap, 'rgba(217,142,74,0.8)', 1.4)
    ap.forEach((p, i) => {
      if (p.z <= 0) return
      ctx.beginPath()
      ctx.arc(p.x, p.y, 2.6, 0, Math.PI * 2)
      ctx.fillStyle = i === ap.length - 1 ? C.copperBright : C.parchment
      ctx.fill()
    })

    ctx.beginPath()
    ctx.arc(cx, cy, R, 0, Math.PI * 2)
    ctx.strokeStyle = 'rgba(143,163,177,0.22)'
    ctx.lineWidth = 1
    ctx.stroke()

    angle += speed
    raf = requestAnimationFrame(frame)
  }

  const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches
  if (reduce) {
    angle = opts.startAngle ?? 0
    frame()
    cancelAnimationFrame(raf)
  } else {
    frame()
  }

  return () => cancelAnimationFrame(raf)
}

const JOURNEY = [
  { word: 'algorithm', tag: 'en', meta: 'English · c. 1690 · 51.5°N 0.1°W' },
  { word: 'algorismus', tag: 'la', meta: 'Medieval Latin · c. 1230 · 41.9°N 12.5°E' },
  { word: 'al-Khwārizmī', tag: 'ar', meta: 'Arabic · c. 820 · 41.4°N 60.6°E' },
  { word: 'الخوارزمي', tag: 'Khwarazm', meta: 'place of origin · the Aral delta' },
]

const FEATURES = [
  {
    num: '01',
    title: 'Routes on a real map',
    body: 'Each ancestor is placed where its language was spoken. Great-circle arcs connect the chain across the globe.',
    icon: (
      <>
        <circle cx="20" cy="20" r="15" stroke={C.copper} strokeWidth="1.2" />
        <path d="M5 20 H35 M20 5 Q30 20 20 35 Q10 20 20 5" stroke={C.slate} strokeWidth="0.8" />
        <circle cx="14" cy="16" r="2" fill={C.parchment} />
        <circle cx="26" cy="24" r="2" fill={C.parchment} />
        <path d="M14 16 Q20 8 26 24" stroke={C.copperBright} strokeWidth="1" />
      </>
    ),
  },
  {
    num: '02',
    title: 'Dated by attestation',
    body: 'Nodes carry an approximate first-attestation era, so the journey reads as a timeline as much as a path.',
    icon: (
      <>
        <line x1="6" y1="30" x2="34" y2="30" stroke={C.slate} strokeWidth="0.8" />
        <line x1="10" y1="30" x2="10" y2="14" stroke={C.copper} strokeWidth="1.2" />
        <line x1="20" y1="30" x2="20" y2="20" stroke={C.copper} strokeWidth="1.2" />
        <line x1="30" y1="30" x2="30" y2="10" stroke={C.copper} strokeWidth="1.2" />
        <circle cx="10" cy="14" r="2.2" fill={C.parchment} />
        <circle cx="20" cy="20" r="2.2" fill={C.parchment} />
        <circle cx="30" cy="10" r="2.2" fill={C.copperBright} />
      </>
    ),
  },
  {
    num: '03',
    title: 'Sourced, not invented',
    body: 'Data is pulled live from Wikidata and Wiktionary, merged and deduplicated — every link traces back to a source.',
    icon: (
      <>
        <rect x="7" y="9" width="11" height="22" rx="1.5" stroke={C.slate} strokeWidth="1" />
        <rect x="22" y="9" width="11" height="22" rx="1.5" stroke={C.copper} strokeWidth="1.2" />
        <line x1="10" y1="14" x2="15" y2="14" stroke={C.slateDim} strokeWidth="1" />
        <line x1="10" y1="18" x2="15" y2="18" stroke={C.slateDim} strokeWidth="1" />
        <line x1="25" y1="14" x2="30" y2="14" stroke={C.parchment} strokeWidth="1" />
        <line x1="25" y1="18" x2="30" y2="18" stroke={C.parchment} strokeWidth="1" />
        <path d="M18 20 L22 20" stroke={C.copperBright} strokeWidth="1.2" />
      </>
    ),
  },
  {
    num: '04',
    title: 'Stories & comics, by AI',
    body: "Turn any word's journey into an illustrated story or a comic strip — AI narrates the route and draws the panels.",
    icon: (
      <>
        <rect x="5" y="8" width="13" height="13" rx="1.5" stroke={C.copper} strokeWidth="1.2" />
        <rect x="22" y="8" width="13" height="13" rx="1.5" stroke={C.slate} strokeWidth="1" />
        <rect x="5" y="25" width="30" height="7" rx="1.5" stroke={C.slate} strokeWidth="1" />
        <circle cx="11.5" cy="13.5" r="2" fill={C.parchment} />
        <path d="M24 18 L33 11" stroke={C.slateDim} strokeWidth="0.8" />
        <path d="M20 4.5 L21 7 L23.5 8 L21 9 L20 11.5 L19 9 L16.5 8 L19 7 Z" fill={C.copperBright} />
      </>
    ),
  },
]

export function Landing() {
  const navigate = useNavigate()
  const heroGlobe = useRef<HTMLCanvasElement>(null)
  const ctaGlobe = useRef<HTMLCanvasElement>(null)
  const ctaInput = useRef<HTMLInputElement>(null)
  const ctaSearch = useRef<HTMLFormElement>(null)
  const [word, setWord] = useState('')

  useEffect(() => {
    const stops: Array<() => void> = []
    if (heroGlobe.current) stops.push(drawGlobe(heroGlobe.current, { speed: 0.16, startAngle: 20 }))
    if (ctaGlobe.current) stops.push(drawGlobe(ctaGlobe.current, { speed: 0.1, startAngle: 200 }))
    return () => stops.forEach((s) => s())
  }, [])

  useEffect(() => {
    const observed = document.querySelectorAll<HTMLElement>('[data-reveal]')
    const io = new IntersectionObserver(
      (entries) => {
        entries.forEach((e) => {
          if (e.isIntersecting) {
            e.target.classList.add('lx-in')
            io.unobserve(e.target)
          }
        })
      },
      { threshold: 0.25 },
    )
    observed.forEach((el) => io.observe(el))
    return () => io.disconnect()
  }, [])

  function scrollTo(id: string, focusInput = false) {
    const el = document.getElementById(id)
    if (!el) return
    el.scrollIntoView({ behavior: 'smooth', block: 'start' })
    if (focusInput) {
      window.setTimeout(() => {
        ctaInput.current?.focus({ preventScroll: true })
        ctaSearch.current?.classList.add('lx-pulse')
        window.setTimeout(() => ctaSearch.current?.classList.remove('lx-pulse'), 1400)
      }, 650)
    }
  }

  function submit(e: React.FormEvent) {
    e.preventDefault()
    const v = word.trim()
    if (!v) {
      ctaInput.current?.focus()
      return
    }
    navigate(`/app?word=${encodeURIComponent(v)}`)
  }

  return (
    <div className="lx-root" style={{ background: C.ink, color: C.parchment }}>
      <style>{LX_CSS}</style>

      {/* HERO */}
      <section className="lx-hero">
        <canvas ref={heroGlobe} className="lx-hero-globe" />
        <div className="lx-hero-vignette" />
        <div className="lx-hero-content">
          <div className="lx-mono lx-hero-eyebrow">Etymology · Geography · Time</div>
          <h1 className="lx-wordmark">
            Lexo<em>route</em>
          </h1>
          <p className="lx-tagline">
            Every word has traveled. Watch yours cross centuries and continents on a living map.
          </p>
          <div className="lx-cta-row">
            <button type="button" className="lx-btn lx-btn-primary" onClick={() => scrollTo('try', true)}>
              Trace a word
            </button>
            <button type="button" className="lx-btn lx-btn-ghost" onClick={() => navigate('/app')}>
              Open the map
            </button>
          </div>
        </div>
        <div className="lx-mono lx-scroll-hint">
          <span>Scroll</span>
          <span className="lx-scroll-line" />
        </div>
      </section>

      {/* JOURNEY */}
      <section className="lx-journey" id="how">
        <div className="lx-mono lx-journey-label">The route of one word — “algorithm”</div>
        <div className="lx-journey-track">
          {JOURNEY.map((s, i) => (
            <div
              className="lx-stop"
              data-reveal
              style={{ animationDelay: `${0.12 * i}s` }}
              key={s.word}
            >
              <div className="lx-stop-marker">
                <span className="lx-stop-dot" />
                {i < JOURNEY.length - 1 && <span className="lx-stop-line" />}
              </div>
              <div className="lx-stop-body">
                <div className="lx-stop-word">
                  {s.word} <span className="lx-mono lx-stop-native">{s.tag}</span>
                </div>
                <div className="lx-mono lx-stop-meta">{s.meta}</div>
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* FEATURES */}
      <section className="lx-features">
        <div className="lx-mono lx-section-eyebrow">What it does</div>
        <h2 className="lx-section-title">Trace it, date it, source it — then let it tell a story.</h2>
        <div className="lx-feature-grid">
          {FEATURES.map((f, i) => (
            <div className="lx-feature-card" data-reveal style={{ animationDelay: `${0.1 * i}s` }} key={f.num}>
              <div className="lx-mono lx-feature-num">{f.num}</div>
              <svg className="lx-feature-icon" viewBox="0 0 40 40" fill="none">
                {f.icon}
              </svg>
              <h3 className="lx-feature-h3">{f.title}</h3>
              <p className="lx-feature-p">{f.body}</p>
            </div>
          ))}
        </div>
      </section>

      {/* CTA */}
      <section className="lx-cta" id="try">
        <canvas ref={ctaGlobe} className="lx-cta-globe" />
        <div className="lx-cta-inner">
          <h2 className="lx-cta-h2">
            Where does <em>your</em> word come from?
          </h2>
          <p className="lx-cta-p">Type one in and watch its route unfold.</p>
          <form ref={ctaSearch} className="lx-cta-search" onSubmit={submit}>
            <input
              ref={ctaInput}
              type="text"
              value={word}
              onChange={(e) => setWord(e.target.value)}
              placeholder="e.g. orange, robot, salary…"
              aria-label="Word to trace"
            />
            <button type="submit">Trace</button>
          </form>
        </div>
      </section>

      {/* FOOTER */}
      <footer className="lx-footer">
        <div className="lx-footer-mark">Lexoroute</div>
        <div className="lx-mono lx-footer-sub">The geography of language</div>
      </footer>
    </div>
  )
}

const LX_CSS = `
.lx-root { font-family: Georgia, 'Times New Roman', serif; line-height: 1.5; min-height: 100%; }
.lx-mono { font-family: ui-monospace, 'SF Mono', Menlo, Consolas, monospace; }

.lx-hero { position: relative; min-height: 100svh; display: flex; flex-direction: column;
  align-items: center; justify-content: center; text-align: center; padding: 2rem 1.5rem 5rem; overflow: hidden; }
.lx-hero-globe { position: absolute; top: 50%; left: 50%; transform: translate(-50%, -52%);
  width: min(115vw, 720px); height: min(115vw, 720px); opacity: 0.85; pointer-events: none; }
.lx-hero-vignette { position: absolute; inset: 0; pointer-events: none;
  background: radial-gradient(ellipse 80% 70% at 50% 45%, transparent 30%, rgba(13,17,23,0.65) 75%, ${C.ink} 100%),
    linear-gradient(to bottom, transparent 60%, ${C.ink} 98%); }
.lx-hero-content { position: relative; z-index: 2; display: flex; flex-direction: column; align-items: center; }
.lx-hero-eyebrow { font-size: 0.62rem; letter-spacing: 0.32em; text-transform: uppercase;
  color: ${C.copperBright}; margin-bottom: 1.5rem; opacity: 0; animation: lxFadeUp 0.9s ease 0.2s forwards; }
.lx-wordmark { font-size: clamp(2.6rem, 11vw, 4.5rem); font-weight: normal; letter-spacing: 0.04em;
  line-height: 1; color: ${C.parchment}; text-wrap: balance; margin-bottom: 1.1rem; opacity: 0;
  animation: lxFadeUp 0.9s ease 0.35s forwards; }
.lx-wordmark em { font-style: italic; color: ${C.copperBright}; }
.lx-tagline { font-size: clamp(0.95rem, 4vw, 1.2rem); color: ${C.slate}; max-width: 30ch; text-wrap: balance;
  margin-bottom: 2.4rem; opacity: 0; animation: lxFadeUp 0.9s ease 0.5s forwards; }
.lx-cta-row { display: flex; flex-direction: column; gap: 0.85rem; width: 100%; max-width: 280px;
  opacity: 0; animation: lxFadeUp 0.9s ease 0.65s forwards; }
.lx-btn { display: inline-flex; align-items: center; justify-content: center; gap: 0.5rem;
  padding: 0.85rem 1.5rem; font-family: ui-monospace, Menlo, Consolas, monospace; font-size: 0.72rem;
  letter-spacing: 0.18em; text-transform: uppercase; border-radius: 3px; cursor: pointer;
  transition: all 0.25s ease; border: 1px solid transparent; }
.lx-btn-primary { background: ${C.copper}; color: #fff; }
.lx-btn-primary:hover { background: ${C.copperBright}; transform: translateY(-2px); box-shadow: 0 8px 24px rgba(184,115,51,0.3); }
.lx-btn-ghost { background: transparent; color: ${C.parchment}; border-color: rgba(232,223,200,0.25); }
.lx-btn-ghost:hover { border-color: ${C.parchment}; background: rgba(232,223,200,0.05); }
.lx-scroll-hint { position: absolute; bottom: 1.5rem; left: 50%; transform: translateX(-50%); z-index: 2;
  font-size: 0.55rem; letter-spacing: 0.25em; text-transform: uppercase; color: ${C.slateDim};
  display: flex; flex-direction: column; align-items: center; gap: 0.5rem; opacity: 0;
  animation: lxFadeUp 1s ease 1.1s forwards; }
.lx-scroll-line { width: 1px; height: 28px; background: linear-gradient(to bottom, ${C.slateDim}, transparent);
  animation: lxScrollPulse 2s ease-in-out infinite; }

.lx-journey { position: relative; border-top: 1px solid ${C.hairline}; border-bottom: 1px solid ${C.hairline};
  background: ${C.ink2}; padding: 2.5rem 1.5rem; overflow: hidden; }
.lx-journey-label { text-align: center; font-size: 0.55rem; letter-spacing: 0.28em; text-transform: uppercase;
  color: ${C.slateDim}; margin-bottom: 1.75rem; }
.lx-journey-track { display: flex; flex-direction: column; max-width: 640px; margin: 0 auto; }
.lx-stop { display: flex; align-items: flex-start; gap: 1rem; padding: 0.6rem 0; opacity: 0; transform: translateX(-12px); }
.lx-stop.lx-in { animation: lxSlideIn 0.6s ease forwards; }
.lx-stop-marker { display: flex; flex-direction: column; align-items: center; flex-shrink: 0; padding-top: 0.3rem; }
.lx-stop-dot { width: 9px; height: 9px; border-radius: 50%; border: 1.5px solid ${C.copper}; background: ${C.ink}; }
.lx-stop-line { width: 1px; height: 2.2rem; background: linear-gradient(to bottom, ${C.copper}, ${C.hairline}); margin-top: 2px; }
.lx-stop-body { flex: 1; }
.lx-stop-word { font-size: 1.15rem; color: ${C.parchment}; line-height: 1.2; }
.lx-stop-native { color: ${C.copperBright}; margin-left: 0.4rem; font-size: 0.7rem; }
.lx-stop-meta { font-size: 0.62rem; letter-spacing: 0.08em; color: ${C.slate}; margin-top: 0.15rem; }

.lx-features { padding: 4.5rem 1.5rem; max-width: 1080px; margin: 0 auto; }
.lx-section-eyebrow { text-align: center; font-size: 0.58rem; letter-spacing: 0.28em; text-transform: uppercase;
  color: ${C.copperBright}; margin-bottom: 0.9rem; }
.lx-section-title { text-align: center; font-size: clamp(1.5rem, 6vw, 2.1rem); color: ${C.parchment};
  text-wrap: balance; max-width: 20ch; margin: 0 auto 3rem; line-height: 1.2; }
.lx-feature-grid { display: grid; grid-template-columns: 1fr; gap: 1.25rem; }
.lx-feature-card { border: 1px solid ${C.hairline}; border-radius: 4px; padding: 1.75rem 1.5rem;
  background: linear-gradient(180deg, rgba(27,42,59,0.25), transparent); position: relative; overflow: hidden;
  opacity: 0; transform: translateY(20px); }
.lx-feature-card.lx-in { animation: lxFadeUp 0.7s ease forwards; }
.lx-feature-num { font-size: 0.6rem; letter-spacing: 0.15em; color: ${C.slateDim}; margin-bottom: 1.1rem; }
.lx-feature-icon { width: 38px; height: 38px; margin-bottom: 1rem; }
.lx-feature-h3 { font-size: 1.15rem; color: ${C.parchment}; font-weight: normal; margin-bottom: 0.5rem; }
.lx-feature-p { font-size: 0.82rem; color: ${C.slate}; line-height: 1.6; }

.lx-cta { position: relative; padding: 5.5rem 1.5rem; text-align: center; border-top: 1px solid ${C.hairline}; overflow: hidden; }
.lx-cta-globe { position: absolute; top: 50%; left: 50%; transform: translate(-50%, -50%);
  width: min(140vw, 560px); height: min(140vw, 560px); opacity: 0.4; pointer-events: none; }
.lx-cta-inner { position: relative; z-index: 2; }
.lx-cta-h2 { font-size: clamp(1.7rem, 7vw, 2.6rem); color: ${C.parchment}; text-wrap: balance;
  max-width: 16ch; margin: 0 auto 0.9rem; line-height: 1.15; }
.lx-cta-h2 em { font-style: italic; color: ${C.copperBright}; }
.lx-cta-p { font-size: 0.95rem; color: ${C.slate}; margin: 0 auto 2.2rem; max-width: 34ch; }
.lx-cta-search { display: flex; max-width: 360px; margin: 0 auto; border: 1px solid rgba(232,223,200,0.2);
  border-radius: 3px; overflow: hidden; background: rgba(13,17,23,0.6); }
.lx-cta-search.lx-pulse { border-color: ${C.copperBright}; box-shadow: 0 0 0 3px rgba(217,142,74,0.18);
  transition: box-shadow 0.3s, border-color 0.3s; }
.lx-cta-search input { flex: 1; background: transparent; border: none; color: ${C.parchment};
  font-family: ui-monospace, Menlo, monospace; font-size: 0.8rem; padding: 0.85rem 1rem; outline: none; }
.lx-cta-search input::placeholder { color: ${C.slateDim}; }
.lx-cta-search button { background: ${C.copper}; color: #fff; border: none; padding: 0 1.3rem;
  font-family: ui-monospace, monospace; font-size: 0.68rem; letter-spacing: 0.12em; text-transform: uppercase;
  cursor: pointer; transition: background 0.2s; }
.lx-cta-search button:hover { background: ${C.copperBright}; }

.lx-footer { padding: 2rem 1.5rem; text-align: center; border-top: 1px solid ${C.hairline}; }
.lx-footer-mark { font-size: 1rem; color: ${C.parchmentDim}; letter-spacing: 0.05em; margin-bottom: 0.4rem; }
.lx-footer-sub { font-size: 0.6rem; letter-spacing: 0.12em; color: ${C.slateDim}; }

@keyframes lxFadeUp { from { opacity: 0; transform: translateY(20px); } to { opacity: 1; transform: translateY(0); } }
@keyframes lxSlideIn { from { opacity: 0; transform: translateX(-12px); } to { opacity: 1; transform: translateX(0); } }
@keyframes lxScrollPulse { 0%, 100% { opacity: 0.3; } 50% { opacity: 1; } }

@media (min-width: 720px) {
  .lx-cta-row { flex-direction: row; max-width: none; width: auto; }
  .lx-btn { padding: 0.9rem 1.8rem; }
  .lx-feature-grid { grid-template-columns: repeat(2, 1fr); }
  .lx-journey-track { flex-direction: row; align-items: stretch; justify-content: space-between; }
  .lx-stop { flex-direction: column; align-items: center; text-align: center; gap: 0.75rem; flex: 1; }
  .lx-stop-marker { flex-direction: row; padding-top: 0; width: 100%; }
  .lx-stop-line { width: 100%; height: 1px;
    background: linear-gradient(to right, ${C.copper}, ${C.hairline}); margin-top: 0; align-self: center; }
}
@media (min-width: 1040px) {
  .lx-feature-grid { grid-template-columns: repeat(4, 1fr); }
}
@media (prefers-reduced-motion: reduce) {
  .lx-root *, .lx-root *::before, .lx-root *::after { animation: none !important; }
  .lx-hero-eyebrow, .lx-wordmark, .lx-tagline, .lx-cta-row, .lx-scroll-hint,
  .lx-stop, .lx-feature-card { opacity: 1 !important; transform: none !important; }
}
`
