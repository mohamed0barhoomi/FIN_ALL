import { useEffect, useId, useLayoutEffect, useRef, useState, useSyncExternalStore } from 'react'
import { EXPRESSIONS, expressionFor } from './expressions'

const CYAN = '#5EE7F7'
const VISOR = '#0F1C2B'
const STROKE_MOUTHS = {
  smile: 'M-8 -1Q0 6 8 -1',
  frown: 'M-7 3Q0 -3 7 3',
  flat: 'M-7 1L7 1',
  wavy: 'M-9 1Q-4.5 -3 0 1T9 1',
  side: 'M-3 1Q3 3 8 -1',
  small: 'M-4 0Q0 3 4 0',
}
const FILLED_MOUTHS = { grin: 'M-10 -2Q0 10 10 -2Z', open: 'M-11 -3Q0 14 11 -3Z' }

const lerp = (a, b, k) => a + (b - a) * k
const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v))
const clock = () => performance.now() / 1000
const firstBlink = () => ({ next: clock() + 1.5 + Math.random() * 2, start: -1, double: false })

/**
 * Salima, le robot assistant : SVG animé image par image (requestAnimationFrame).
 * Regard qui suit la souris, clignements aléatoires, respiration, gestes,
 * 10 expressions et bouche synchronisée sur la voix (controller.mouth.level).
 * Ne connaît rien du chat : il lit seulement l'état publié par `controller`.
 */
export default function RobotAvatar({ controller, className = '', label = 'Salima' }) {
  const snap = useSyncExternalStore(controller.subscribe, controller.getSnapshot)
  const [reaction, setReaction] = useState(null)
  const exprName = reaction || expressionFor(snap.state, snap.emotion)
  const expr = EXPRESSIONS[exprName]
  const mouthName = snap.state === 'speaking' ? 'talk' : expr.mouth
  const uid = useId().replace(/[^a-zA-Z0-9_-]/g, '')

  const svg = useRef(null)
  const parts = useRef({})
  const bind = (key) => (el) => { parts.current[key] = el }
  const live = useRef({ expr, state: snap.state })
  useLayoutEffect(() => { live.current = { expr, state: snap.state } })
  const impulses = useRef({ waveUntil: 0, hop: 0, nodUntil: 0, shakeUntil: 0 })
  const reactionTimer = useRef(null)

  // Réactions ponctuelles demandées par la conversation.
  useEffect(() => controller.onEvent((event) => {
    const now = performance.now() / 1000
    const imp = impulses.current
    if (event === 'wave') imp.waveUntil = now + 1.8
    if (event === 'bounce') imp.hop = 1
    if (event === 'nod') imp.nodUntil = now + 0.9
    if (event === 'shake') imp.shakeUntil = now + 0.9
  }), [controller])

  // Petit saut de surprise ou d'enthousiasme quand l'expression change.
  useEffect(() => {
    if (exprName === 'surprised' || exprName === 'excited') impulses.current.hop = 1
  }, [exprName])

  useEffect(() => () => clearTimeout(reactionTimer.current), [])

  const react = (name, ms, wave = false) => {
    if (live.current.state !== 'idle') return
    clearTimeout(reactionTimer.current)
    setReaction(name)
    if (wave) impulses.current.waveUntil = performance.now() / 1000 + 1.6
    reactionTimer.current = setTimeout(() => setReaction(null), ms)
  }

  // Boucle d'animation : une seule, arrêtée au démontage.
  useEffect(() => {
    const reduce = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
    const pointer = { x: 0, y: 0, at: -10 }
    const onMove = (e) => { pointer.x = e.clientX; pointer.y = e.clientY; pointer.at = performance.now() / 1000 }
    window.addEventListener('pointermove', onMove, { passive: true })

    let rect = null
    let rectAt = -1
    const cur = { gx: 0, gy: 0, rot: 0, hx: 0, hy: 0, armL: 8, armR: -8, lidL: 0, lidR: 0, angL: 0, angR: 0, sx: 1, sy: 1, ear: 0, mouth: 0, droop: 0 }
    const sacc = { x: 0, y: 0, next: 0 }
    const blink = firstBlink()
    let last = clock()
    let raf = 0

    const frame = () => {
      raf = requestAnimationFrame(frame)
      const p = parts.current
      if (!p.root) return
      const t = performance.now() / 1000
      const dt = Math.min(0.05, t - last)
      last = t
      const { expr: e, state } = live.current
      const kFast = 1 - Math.exp(-dt * 8)
      const kSlow = 1 - Math.exp(-dt * 4)

      // Regard : la souris si elle a bougé récemment, sinon de petites saccades naturelles.
      if (!rect || t - rectAt > 0.5) { rect = svg.current?.getBoundingClientRect(); rectAt = t }
      let tx = 0
      let ty = 0
      if (rect && t - pointer.at < 2.5) {
        const cx = rect.left + rect.width / 2
        const cy = rect.top + rect.height * 0.32
        tx = clamp((pointer.x - cx) / (window.innerWidth * 0.35), -1, 1)
        ty = clamp((pointer.y - cy) / (window.innerHeight * 0.35), -1, 1)
      } else if (!reduce) {
        if (t > sacc.next) {
          sacc.x = (Math.random() - 0.5) * 0.7
          sacc.y = (Math.random() - 0.5) * 0.5
          sacc.next = t + 1.2 + Math.random() * 2.2
        }
        tx = sacc.x
        ty = sacc.y
      }
      if (e.look) { tx = e.look[0] / 7; ty = e.look[1] / 5 }
      cur.gx = lerp(cur.gx, tx * 7, kFast)
      cur.gy = lerp(cur.gy, ty * 5, kFast)

      // Tête : suit le regard avec retard, inclinaison selon l'expression, hochements.
      const imp = impulses.current
      let extraRot = reduce ? 0 : Math.sin(t * 0.7) * 1.2
      let extraY = 0
      if (t < imp.shakeUntil) extraRot += Math.sin(t * 22) * 6 * (imp.shakeUntil - t)
      if (t < imp.nodUntil) extraY += Math.sin(t * 16) * 3 * (imp.nodUntil - t)
      if (state === 'speaking' && !reduce) { extraRot += Math.sin(t * 2.1) * 2; extraY += Math.sin(t * 3.3) * 0.8 }
      cur.rot = lerp(cur.rot, tx * 7 + e.tilt + extraRot, kSlow)
      cur.hx = lerp(cur.hx, tx * 2.5, kSlow)
      cur.hy = lerp(cur.hy, ty * 2 + extraY, kSlow)
      cur.droop = lerp(cur.droop, e.droop || 0, kSlow)

      // Corps : respiration et petit saut.
      imp.hop = Math.max(0, imp.hop - dt * 2.2)
      const hop = Math.sin(imp.hop * Math.PI) * 9
      const float = reduce ? 0 : Math.sin(t * 1.6) * 2.6
      p.root.setAttribute('transform', `translate(0 ${(float - hop).toFixed(2)})`)
      p.shadow.setAttribute('transform', `translate(100 222) scale(${(1 - (float - hop) * 0.012).toFixed(3)} 1)`)
      p.head.setAttribute('transform', `translate(${cur.hx.toFixed(2)} ${(cur.hy + cur.droop).toFixed(2)}) rotate(${cur.rot.toFixed(2)} 100 108)`)
      p.eyes.setAttribute('transform', `translate(${cur.gx.toFixed(2)} ${cur.gy.toFixed(2)})`)

      // Bras : position de l'expression, salut de la main, gestes en parlant.
      let armL = e.arms[0]
      let armR = e.arms[1]
      if (t < imp.waveUntil) armR = -145 + Math.sin(t * 13) * 18
      if (state === 'speaking' && !reduce) { armL += Math.sin(t * 2.4) * 7; armR -= Math.sin(t * 2.4 + 1.3) * 7 }
      if (!reduce) { armL += Math.sin(t * 1.6) * 1.5; armR -= Math.sin(t * 1.6) * 1.5 }
      cur.armL = lerp(cur.armL, armL, kSlow * 1.4)
      cur.armR = lerp(cur.armR, armR, kSlow * 1.4)
      p.armL.setAttribute('transform', `rotate(${cur.armL.toFixed(2)} 55 134)`)
      p.armR.setAttribute('transform', `rotate(${cur.armR.toFixed(2)} 145 134)`)

      // Clignements à intervalles aléatoires, parfois doubles.
      if (blink.start < 0 && t > blink.next) { blink.start = t; blink.double = Math.random() < 0.2 }
      let b = 0
      if (blink.start >= 0) {
        const prog = (t - blink.start) / 0.16
        if (prog >= 1) {
          blink.start = blink.double ? t + 0.08 : -1
          blink.double = false
          if (blink.start < 0) blink.next = t + 2.2 + Math.random() * 3.8
        } else if (prog >= 0) b = Math.sin(prog * Math.PI)
      }

      // Yeux et paupières.
      cur.sx = lerp(cur.sx, e.scale[0], kFast)
      cur.sy = lerp(cur.sy, e.scale[1], kFast)
      cur.lidL = lerp(cur.lidL, e.lid[0], kFast)
      cur.lidR = lerp(cur.lidR, e.lid[1], kFast)
      cur.angL = lerp(cur.angL, e.lidAngle[0], kFast)
      cur.angR = lerp(cur.angR, e.lidAngle[1], kFast)
      const eyeScale = `scale(${cur.sx.toFixed(3)} ${(cur.sy * (1 - 0.9 * b)).toFixed(3)})`
      p.eyeL.setAttribute('transform', eyeScale)
      p.eyeR.setAttribute('transform', eyeScale)
      p.lidL.setAttribute('transform', `rotate(${cur.angL.toFixed(2)}) translate(0 ${(-6 + cur.lidL * 36).toFixed(2)})`)
      p.lidR.setAttribute('transform', `rotate(${cur.angR.toFixed(2)}) translate(0 ${(-6 + cur.lidR * 36).toFixed(2)})`)

      // Bouche synchronisée sur la voix.
      const target = state === 'speaking' ? clamp(controller.mouth.level, 0, 1) : 0
      cur.mouth = lerp(cur.mouth, target, 1 - Math.exp(-dt * 22))
      p.talk.setAttribute('ry', (1.6 + cur.mouth * 7).toFixed(2))
      p.talk.setAttribute('rx', (6.5 + cur.mouth * 2.5).toFixed(2))

      // Oreilles lumineuses quand Salima écoute.
      cur.ear = lerp(cur.ear, e.ears ? 0.55 + 0.45 * Math.sin(t * 5) : 0, kFast)
      p.earL.setAttribute('opacity', cur.ear.toFixed(3))
      p.earR.setAttribute('opacity', cur.ear.toFixed(3))
    }
    raf = requestAnimationFrame(frame)
    return () => {
      cancelAnimationFrame(raf)
      window.removeEventListener('pointermove', onMove)
    }
  }, [controller])

  const show = (on) => ({ opacity: on ? 1 : 0, transition: 'opacity 0.22s ease' })
  const glow = `url(#${uid}-glow)`

  return (
    <div className={`robot-avatar select-none ${className}`} data-state={snap.state} data-emotion={exprName} data-mouth={mouthName}
      onPointerEnter={() => react('happy', 1300)} onClick={() => react('excited', 1500, true)}>
      <svg ref={svg} viewBox="0 0 200 232" role="img" aria-label={label} className="block h-full w-full overflow-visible">
        <defs>
          <linearGradient id={`${uid}-shell`} x1="0" y1="0" x2="0.35" y2="1">
            <stop offset="0" stopColor="#FFFFFF" /><stop offset="0.55" stopColor="#EEF1F6" /><stop offset="1" stopColor="#C7CEDA" />
          </linearGradient>
          <linearGradient id={`${uid}-arm`} x1="0" y1="0" x2="1" y2="0">
            <stop offset="0" stopColor="#F7F9FC" /><stop offset="1" stopColor="#C3CAD6" />
          </linearGradient>
          <radialGradient id={`${uid}-ear`} cx="0.4" cy="0.35" r="0.8">
            <stop offset="0" stopColor="#F4F6FA" /><stop offset="1" stopColor="#B4BCCA" />
          </radialGradient>
          <clipPath id={`${uid}-visor`}><rect x="54" y="36" width="92" height="64" rx="28" /></clipPath>
          <filter id={`${uid}-glow`} x="-60%" y="-60%" width="220%" height="220%">
            <feGaussianBlur stdDeviation="2.2" result="b" />
            <feMerge><feMergeNode in="b" /><feMergeNode in="SourceGraphic" /></feMerge>
          </filter>
        </defs>

        <ellipse ref={bind('shadow')} cx="0" cy="0" rx="44" ry="6" fill="#1E2963" opacity="0.13" transform="translate(100 222)" />

        <g ref={bind('root')}>
          <g ref={bind('armL')}><rect x="44" y="126" width="22" height="64" rx="11" fill={`url(#${uid}-arm)`} /></g>
          <g ref={bind('armR')}><rect x="134" y="126" width="22" height="64" rx="11" fill={`url(#${uid}-arm)`} /></g>

          <path d="M100 118C140 118 154 148 152 176C150 204 127 216 100 216C73 216 50 204 48 176C46 148 60 118 100 118Z" fill={`url(#${uid}-shell)`} />
          <path d="M55 178Q100 192 145 178" stroke="#C2C9D5" strokeWidth="1.6" fill="none" />
          <path d="M92 186L92 194L108 194L108 186" stroke="#C2C9D5" strokeWidth="1.4" fill="none" />
          <ellipse cx="80" cy="148" rx="11" ry="18" fill="#FFFFFF" opacity="0.6" />
          <rect x="84" y="104" width="32" height="18" rx="7" fill="#B9C1CD" />

          <g ref={bind('head')}>
            <ellipse cx="40" cy="66" rx="11" ry="17" fill={`url(#${uid}-ear)`} />
            <ellipse cx="160" cy="66" rx="11" ry="17" fill={`url(#${uid}-ear)`} />
            <ellipse ref={bind('earL')} cx="40" cy="66" rx="12.5" ry="18.5" fill="none" stroke={CYAN} strokeWidth="2" filter={glow} opacity="0" />
            <ellipse ref={bind('earR')} cx="160" cy="66" rx="12.5" ry="18.5" fill="none" stroke={CYAN} strokeWidth="2" filter={glow} opacity="0" />
            <rect x="42" y="20" width="116" height="94" rx="42" fill={`url(#${uid}-shell)`} />
            <rect x="76" y="12" width="48" height="16" rx="8" fill="#F7F9FC" stroke="#D6DCE5" />
            <rect x="54" y="36" width="92" height="64" rx="28" fill={VISOR} />

            <g clipPath={`url(#${uid}-visor)`}>
            <g ref={bind('eyes')}>
              <g transform="translate(80 66)">
                <g ref={bind('eyeL')}>
                  <ellipse rx="8.5" ry="10.5" fill={CYAN} filter={glow} style={show(expr.eye === 'oval')} />
                  <path d="M-9 3Q0 -9 9 3" stroke={CYAN} strokeWidth="5" strokeLinecap="round" fill="none" filter={glow} style={show(expr.eye === 'arc')} />
                </g>
                <rect ref={bind('lidL')} x="-18" y="-32" width="36" height="20" fill={VISOR} />
              </g>
              <g transform="translate(120 66)">
                <g ref={bind('eyeR')}>
                  <ellipse rx="8.5" ry="10.5" fill={CYAN} filter={glow} style={show(expr.eye === 'oval')} />
                  <path d="M-9 3Q0 -9 9 3" stroke={CYAN} strokeWidth="5" strokeLinecap="round" fill="none" filter={glow} style={show(expr.eye === 'arc')} />
                </g>
                <rect ref={bind('lidR')} x="-18" y="-32" width="36" height="20" fill={VISOR} />
              </g>
            </g>
            </g>

            <g transform="translate(100 88)" filter={glow}>
              {Object.entries(STROKE_MOUTHS).map(([name, d]) => (
                <path key={name} d={d} stroke={CYAN} strokeWidth="3.4" strokeLinecap="round" fill="none" style={show(mouthName === name)} />
              ))}
              {Object.entries(FILLED_MOUTHS).map(([name, d]) => (
                <path key={name} d={d} fill={CYAN} style={show(mouthName === name)} />
              ))}
              <ellipse rx="4.5" ry="5.5" stroke={CYAN} strokeWidth="3" fill="none" style={show(mouthName === 'o')} />
              <ellipse ref={bind('talk')} rx="7" ry="2" fill={CYAN} style={show(mouthName === 'talk')} />
            </g>

            <g className="robot-dots" fill={CYAN} style={show(Boolean(expr.dots))}>
              <circle cx="124" cy="46" r="2" /><circle cx="131" cy="46" r="2" /><circle cx="138" cy="46" r="2" />
            </g>
            <path d="M64 50Q67 42 78 40" stroke="#FFFFFF" strokeOpacity="0.22" strokeWidth="3" strokeLinecap="round" fill="none" />
          </g>

          <g className="robot-sparkles" fill={CYAN} style={show(Boolean(expr.sparkle))}>
            <path d="M28 30l2.5 6 6 2.5-6 2.5-2.5 6-2.5-6-6-2.5 6-2.5z" />
            <path d="M172 24l2 5 5 2-5 2-2 5-2-5-5-2 5-2z" />
            <path d="M176 92l1.6 4 4 1.6-4 1.6-1.6 4-1.6-4-4-1.6 4-1.6z" />
          </g>
        </g>
      </svg>
    </div>
  )
}
