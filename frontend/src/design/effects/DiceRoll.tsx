import { useEffect, useId, useRef, useState, type CSSProperties } from 'react'
import { createPortal } from 'react-dom'
import { useTranslation } from 'react-i18next'
import { Button } from '../primitives/Button'
import { outcomeLook, type Degree, type Grade } from '../primitives/OutcomeBadge'
import { DicePlaque, type RolledCheck } from './DicePlaque'
import { DiceSum } from './DiceSum'
import { apply, dot, faceMatrix, FACES, normalize, poseAt, project, randomThrow, VERTICES, type Mat3, type Point, type Vec3 } from './d20'

/** How long the die rolls before it rests; the landing (glint, sparks, outcome) runs in CSS after that. */
const ROLL_MS = 2300
/** Circumradius of the die in SVG units (the viewBox is 200 wide). */
const DIE_RADIUS = 62
/** Upper left, a little toward the viewer. */
const LIGHT = normalize([-0.45, -0.6, 0.75])
const EYE: Vec3 = [0, 0, 6]
/** Lambert shading floor, so faces turned away from the light stay readable. */
const AMBIENT = 0.3
const SHININESS = 24
const LIFT_SCALE = 0.35
/** Sparks on landing per grade: a critical success bursts, a failure only drops a few embers. */
const SPARKS: Record<Grade, number> = { 'critical-success': 30, success: 16, partial: 9, failure: 7, 'critical-failure': 14 }

interface DiceRollProps {
  /** The value the backend rolled; the die lands on it. */
  die: number
  /** What is rolled for, what it has to reach and how the total came about; without it, no plaque. */
  check?: RolledCheck
  /** The grade, when already known: shown under the die once it rests and sets the colour of the sparks. */
  degree?: Degree | null
  /** Called once the die rests (at once under prefers-reduced-motion), e.g. to reveal the roll card. */
  onLanded?: () => void
  /** The player is done looking: "Continue" or Esc. The result stays until then, so it is never missed. */
  onDismiss: () => void
}

/**
 * A d20 thrown onto the page: a real icosahedron that rolls, bounces, rocks and comes to rest on `die`, which
 * the backend already rolled. Then it glints, sparks and names the outcome, and stays until the player
 * continues. The show is decorative (`aria-hidden`) and lets clicks through; only the Continue button takes
 * input. Skipped under prefers-reduced-motion; the roll card stays where the value is read out.
 */
export function DiceRoll({ die, check, degree, onLanded, onDismiss }: DiceRollProps) {
  const { t } = useTranslation()
  const [reduced] = useState(prefersReducedMotion)
  const [thrown] = useState(() => randomThrow(window.innerWidth, window.innerHeight))
  const [progress, setProgress] = useState(reduced ? 1 : 0)
  const landed = progress >= 1
  const look = degree ? outcomeLook(degree) : null
  const [sparks] = useState(() => makeSparks(SPARKS[look?.grade ?? 'partial']))
  const id = useId().replace(/:/g, '')

  useEffect(() => {
    if (reduced) return
    const start = performance.now()
    let frame = requestAnimationFrame(function tick(now) {
      const next = Math.min(1, (now - start) / ROLL_MS)
      setProgress(next)
      if (next < 1) frame = requestAnimationFrame(tick)
    })
    return () => cancelAnimationFrame(frame)
  }, [reduced])

  useEffect(() => {
    if (landed) onLanded?.()
  }, [landed, onLanded])

  // once it rests: Continue takes the focus (Enter, Space), Esc works too; the focus goes back afterwards
  const proceed = useRef<HTMLButtonElement>(null)
  useEffect(() => {
    if (!landed || reduced) return
    const before = document.activeElement instanceof HTMLElement ? document.activeElement : null
    proceed.current?.focus()
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onDismiss()
    }
    document.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('keydown', onKey)
      before?.focus()
    }
  }, [landed, reduced, onDismiss])

  if (reduced) return null
  const pose = poseAt(progress, die, thrown)
  const faces = visibleFaces(pose.rotation)
  const shadow = {
    transform: `translate(${pose.lift * 28}px, ${pose.lift * 36}px) scale(${1 - pose.lift * 0.35})`,
    opacity: 0.55 - pose.lift * 0.3,
  }

  return createPortal(
    <>
    <div
      aria-hidden="true"
      className={`dice-roll pointer-events-none fixed inset-0 z-50 dice-grade-${look?.grade ?? 'none'} ${landed ? 'dice-roll-landed' : ''}`}
    >
      <div className="dice-roll-backdrop absolute inset-0" />
      {check && <DicePlaque check={check} landed={landed} degree={degree} />}
      <div className="absolute inset-0 flex items-center justify-center">
        <div className="dice-roll-stage relative" style={{ transform: `translate(${pose.offset[0]}px, ${pose.offset[1]}px)` }}>
          {landed && look?.grade === 'critical-success' && <div className="dice-roll-rays" />}
          <div className="dice-roll-shadow" style={shadow} />
          {/* behind the die: the burst comes from its rim, never across its face */}
          {landed && (
            <>
              <span className="dice-roll-ring" />
              {sparks.map((spark, index) => (
                <span key={index} className="dice-roll-spark" style={spark} />
              ))}
            </>
          )}
          <svg
            viewBox="-100 -100 200 200"
            className="dice-roll-body relative block size-60 sm:size-72 overflow-visible"
            style={{ transform: `scale(${1 + pose.lift * LIFT_SCALE})` }}
          >
            <defs>
              <clipPath id={`${id}-die`}>
                {faces.map((face) => (
                  <polygon key={face.value} points={face.points} />
                ))}
              </clipPath>
              <linearGradient id={`${id}-glint`} gradientTransform="rotate(20)">
                <stop offset="0.35" className="dice-roll-glint-stop" stopOpacity="0" />
                <stop offset="0.5" className="dice-roll-glint-stop" stopOpacity="0.9" />
                <stop offset="0.65" className="dice-roll-glint-stop" stopOpacity="0" />
              </linearGradient>
            </defs>
            {faces.map((face) => (
              <g key={face.value}>
                <polygon points={face.points} className="dice-roll-face" style={{ '--shade': face.shade, '--gloss': face.gloss } as CSSProperties} />
                <text
                  transform={`matrix(${face.matrix})`}
                  y="0.26"
                  fontSize="0.74"
                  textAnchor="middle"
                  className="dice-roll-number font-display"
                >
                  {/* 6 and 9 carry a dot, as on real dice */}
                  {face.value === 6 || face.value === 9 ? `${face.value}.` : face.value}
                </text>
              </g>
            ))}
            {/* the clip sits on the group: on the moving rect it would travel along with it */}
            {landed && (
              <g clipPath={`url(#${id}-die)`}>
                <rect x="-100" y="-100" width="200" height="200" fill={`url(#${id}-glint)`} className="dice-roll-glint" />
              </g>
            )}
          </svg>
          {landed && (
            <div className="dice-roll-result absolute top-full left-1/2 flex w-max max-w-[100vw] flex-col items-center gap-2 px-4">
              {look && degree && (
                <p
                  className={`dice-roll-outcome flex items-center gap-2 rounded-md border-2 bg-surface-raised px-4 py-1 font-display text-2xl whitespace-nowrap shadow-overlay ${look.className}`}
                >
                  <span>{look.glyph}</span>
                  {t(`outcome.${degree}`)}
                </p>
              )}
              {check && <DiceSum die={die} check={check} />}
            </div>
          )}
        </div>
      </div>
    </div>
    {landed && (
      // centred by its row, not by a translate: the button's press effect sets `translate` and would slide it
      // half its width sideways, out from under the finger, so the tap was lost
      <div className="pointer-events-none fixed inset-x-0 bottom-6 z-50 flex justify-center">
        <Button ref={proceed} onClick={onDismiss} className="dice-roll-continue pointer-events-auto min-w-40 text-lg shadow-overlay">
          {t('dice.continue')}
        </Button>
      </div>
    )}
    </>,
    document.body,
  )
}

interface VisibleFace {
  value: number
  points: string
  matrix: string
  /** Diffuse light (0–1) and specular highlight (0–1) of the face. */
  shade: number
  gloss: number
}

const round = (n: number) => Math.round(n * 1000) / 1000

/** The faces turned toward the eye (a convex die needs no depth sorting), lit and projected. */
function visibleFaces(pose: Mat3): VisibleFace[] {
  return FACES.flatMap((face) => {
    const corners = face.vertices.map((index) => apply(pose, VERTICES[index] ?? [0, 0, 0]))
    const normal = apply(pose, face.normal)
    const middle = corners.reduce<Vec3>((sum, c) => [sum[0] + c[0] / 3, sum[1] + c[1] / 3, sum[2] + c[2] / 3], [0, 0, 0])
    const toEye = normalize([EYE[0] - middle[0], EYE[1] - middle[1], EYE[2] - middle[2]])
    if (dot(normal, toEye) <= 0) return []
    const diffuse = Math.max(0, dot(normal, LIGHT))
    const reflected = normalize([
      2 * diffuse * normal[0] - LIGHT[0],
      2 * diffuse * normal[1] - LIGHT[1],
      2 * diffuse * normal[2] - LIGHT[2],
    ])
    const points = corners.map((corner) => project(corner, DIE_RADIUS)) as [Point, Point, Point]
    return [
      {
        value: face.value,
        points: points.map(([x, y]) => `${round(x)},${round(y)}`).join(' '),
        matrix: faceMatrix(points).map(round).join(' '),
        shade: round(AMBIENT + (1 - AMBIENT) * diffuse),
        gloss: round(Math.max(0, dot(reflected, toEye)) ** SHININESS),
      },
    ]
  })
}

/** Direction, reach, size and timing of each spark, as CSS variables (see `.dice-roll-spark`). */
function makeSparks(count: number): CSSProperties[] {
  return Array.from(
    { length: count },
    (_, index) =>
      ({
        '--angle': `${(360 / count) * index + Math.random() * 20}deg`,
        '--reach': `${90 + Math.random() * 90}px`,
        '--size': `${3 + Math.random() * 3}px`,
        '--delay': `${Math.random() * 120}ms`,
      }) as CSSProperties,
  )
}

function prefersReducedMotion() {
  return window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false
}
