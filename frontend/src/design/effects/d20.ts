/**
 * A real icosahedron for the thrown die (DiceRoll): geometry, face numbers and the pose of a roll over time.
 * Pure maths, no React. Space: x right, y down (screen), z toward the viewer; the die has circumradius 1.
 */

export type Vec3 = readonly [number, number, number]
/** Row-major 3×3 rotation. */
export type Mat3 = readonly [number, number, number, number, number, number, number, number, number]
export type Point = readonly [number, number]

export interface Face {
  /** Vertex indices, counter-clockwise seen from outside; the first is the "up" corner of the number. */
  vertices: readonly [number, number, number]
  /** 1–20; opposite faces add up to 21 like on a real d20. */
  value: number
  normal: Vec3
}

const PHI = (1 + Math.sqrt(5)) / 2
const SIDES = 20
/** Distance of the eye from the die's centre, in die radii; smaller means stronger perspective. */
const EYE_DISTANCE = 6
const EPSILON = 1e-6

const add = (a: Vec3, b: Vec3): Vec3 => [a[0] + b[0], a[1] + b[1], a[2] + b[2]]
const sub = (a: Vec3, b: Vec3): Vec3 => [a[0] - b[0], a[1] - b[1], a[2] - b[2]]
const scale = (a: Vec3, k: number): Vec3 => [a[0] * k, a[1] * k, a[2] * k]
export const dot = (a: Vec3, b: Vec3) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
const cross = (a: Vec3, b: Vec3): Vec3 => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]
export const normalize = (a: Vec3): Vec3 => scale(a, 1 / Math.hypot(...a))

export const apply = (m: Mat3, v: Vec3): Vec3 => [
  m[0] * v[0] + m[1] * v[1] + m[2] * v[2],
  m[3] * v[0] + m[4] * v[1] + m[5] * v[2],
  m[6] * v[0] + m[7] * v[1] + m[8] * v[2],
]

export function multiply(a: Mat3, b: Mat3): Mat3 {
  const [a0, a1, a2, a3, a4, a5, a6, a7, a8] = a
  const [b0, b1, b2, b3, b4, b5, b6, b7, b8] = b
  return [
    a0 * b0 + a1 * b3 + a2 * b6, a0 * b1 + a1 * b4 + a2 * b7, a0 * b2 + a1 * b5 + a2 * b8,
    a3 * b0 + a4 * b3 + a5 * b6, a3 * b1 + a4 * b4 + a5 * b7, a3 * b2 + a4 * b5 + a5 * b8,
    a6 * b0 + a7 * b3 + a8 * b6, a6 * b1 + a7 * b4 + a8 * b7, a6 * b2 + a7 * b5 + a8 * b8,
  ]
}

/** Rotation by `angle` (radians) about the unit `axis` (Rodrigues). */
export function rotation(axis: Vec3, angle: number): Mat3 {
  const [x, y, z] = axis
  const c = Math.cos(angle)
  const s = Math.sin(angle)
  const k = 1 - c
  return [
    c + x * x * k, x * y * k - z * s, x * z * k + y * s,
    y * x * k + z * s, c + y * y * k, y * z * k - x * s,
    z * x * k - y * s, z * y * k + x * s, c + z * z * k,
  ]
}

export const VERTICES: readonly Vec3[] = (
  [
    [0, -1, -PHI], [0, -1, PHI], [0, 1, -PHI], [0, 1, PHI],
    [-1, -PHI, 0], [-1, PHI, 0], [1, -PHI, 0], [1, PHI, 0],
    [-PHI, 0, -1], [PHI, 0, -1], [-PHI, 0, 1], [PHI, 0, 1],
  ] as const
).map((v) => normalize(v))

const vertex = (index: number): Vec3 => VERTICES[index] as Vec3
const EDGE = Math.min(...VERTICES.slice(1).map((v) => Math.hypot(...sub(v, vertex(0)))))

const centroid = (indices: readonly number[]): Vec3 => scale(indices.map(vertex).reduce(add), 1 / indices.length)

function buildFaces(): Face[] {
  const near = (i: number, j: number) => Math.abs(Math.hypot(...sub(vertex(i), vertex(j))) - EDGE) < EPSILON
  const triangles: [number, number, number][] = []
  for (let i = 0; i < VERTICES.length; i++)
    for (let j = i + 1; j < VERTICES.length; j++)
      for (let k = j + 1; k < VERTICES.length; k++) {
        if (!near(i, j) || !near(j, k) || !near(i, k)) continue
        const [a, b, c] = [vertex(i), vertex(j), vertex(k)]
        const outward = dot(cross(sub(b, a), sub(c, a)), add(add(a, b), c)) > 0
        triangles.push(outward ? [i, j, k] : [i, k, j])
      }
  // number the faces in pairs of opposites: n and 21 - n
  const values = new Map<number, number>()
  let next = 1
  triangles.forEach((triangle, index) => {
    if (values.has(index)) return
    const middle = centroid(triangle)
    const opposite = triangles.findIndex((other) => dot(centroid(other), middle) < -dot(middle, middle) + EPSILON)
    values.set(index, next)
    values.set(opposite, SIDES + 1 - next)
    next++
  })
  return triangles.map((vertices, index) => ({
    vertices,
    value: values.get(index) ?? 0,
    normal: normalize(centroid(vertices)),
  }))
}

export const FACES: readonly Face[] = buildFaces()

/** The rotation that turns the face showing `value` toward the viewer, its number upright. */
export function restingPose(value: number): Mat3 {
  const face = FACES.find((candidate) => candidate.value === value)
  if (!face) throw new RangeError(`a d20 has no face ${value}`)
  const n = face.normal
  const up = normalize(sub(vertex(face.vertices[0]), centroid(face.vertices)))
  const side = cross(n, up)
  // rows: side → +x, up → -y (screen up), normal → +z (toward the viewer); det = +1
  return [side[0], side[1], side[2], -up[0], -up[1], -up[2], n[0], n[1], n[2]]
}

/** Perspective projection of a die point (already rotated) scaled by `size`, around the origin. */
export function project(v: Vec3, size: number): Point {
  const k = (size * EYE_DISTANCE) / (EYE_DISTANCE - v[2])
  return [v[0] * k, v[1] * k]
}

/** Local coordinates of a number's triangle: up corner, then the other two (circumradius 1). */
const LOCAL: readonly [Point, Point, Point] = [
  [0, -1],
  [Math.sqrt(3) / 2, 0.5],
  [-Math.sqrt(3) / 2, 0.5],
]

export type Affine = [number, number, number, number, number, number]

/**
 * The affine map (SVG `matrix(a b c d e f)`) that lays the local triangle onto a projected face, so its number
 * sits on the face, turned and foreshortened with it.
 */
export function faceMatrix(points: readonly [Point, Point, Point]): Affine {
  const [l0, l1, l2] = LOCAL
  const [p0, p1, p2] = points
  const [u1x, u1y, u2x, u2y] = [l1[0] - l0[0], l1[1] - l0[1], l2[0] - l0[0], l2[1] - l0[1]]
  const [q1x, q1y, q2x, q2y] = [p1[0] - p0[0], p1[1] - p0[1], p2[0] - p0[0], p2[1] - p0[1]]
  const det = u1x * u2y - u2x * u1y
  const a = (q1x * u2y - q2x * u1y) / det
  const c = (q2x * u1x - q1x * u2x) / det
  const b = (q1y * u2y - q2y * u1y) / det
  const d = (q2y * u1x - q1y * u2x) / det
  return [a, b, c, d, p0[0] - a * l0[0] - c * l0[1], p0[1] - b * l0[0] - d * l0[1]]
}

/** One flight between two touchdowns (or the final roll-out, which stays on the table). */
interface Leg {
  from: Point
  to: Point
  /** Share of the travel time at which the leg starts and ends (0–1). */
  start: number
  end: number
  /** Peak height of the hop (0–1); 0 for the roll-out. */
  hop: number
  /** World axis and angle of the tumble during this leg. */
  axis: Vec3
  angle: number
}

export interface Throw {
  /** Flights between touchdowns; the last one rolls out to the landing point (0, 0). */
  legs: readonly Leg[]
  /** Axis of the small rocking before it comes to rest. */
  rock: Vec3
}

/** Touchdowns before the die rolls out; each one deflects it. */
const TOUCHDOWNS = 3
/** Speed kept after a touchdown. */
const RESTITUTION = 0.62
/** Turn of direction at a touchdown, in radians: never straight on, never straight back. */
const MIN_DEFLECTION = 0.6
const MAX_DEFLECTION = 2.2
/** Room kept free at the screen edges for the die itself, in px (its radius is under 90 px). */
const EDGE_MARGIN = 110
/** Radius used to turn distance into rolling, in px; a bit smaller than the die so it tumbles lively. */
const ROLL_RADIUS = 60
/** Extra tumble per hop in the air, in radians. */
const AIR_TUMBLE = Math.PI * 0.8
const DEFLECTION_TRIES = 24
/** Time of the roll-out to the middle, relative to the first (longest) hop. */
const ROLL_OUT_TIME = 0.7

const length = (a: Point, b: Point) => Math.hypot(b[0] - a[0], b[1] - a[1])

/**
 * A fresh throw each time: in from a screen edge, deflected at each touchdown, slower and lower every time,
 * then a roll-out to the middle. Only the look varies, the result is given. Stays inside `width` × `height`
 * (centred on the landing point) except for the entry from the edge.
 */
export function randomThrow(width: number, height: number, random: () => number = Math.random): Throw {
  const halfX = Math.max(0, width / 2 - EDGE_MARGIN)
  const halfY = Math.max(0, height / 2 - EDGE_MARGIN)
  const side = random() < 0.5 ? -1 : 1
  const points: Point[] = [[side * (width / 2 + EDGE_MARGIN / 2), (random() - 0.2) * halfY]]
  let heading = side < 0 ? 0 : Math.PI // into the screen
  for (let touchdown = 0; touchdown < TOUCHDOWNS; touchdown++) {
    const last = points[points.length - 1] ?? [0, 0]
    points.push(nextTouchdown(last, heading, touchdown, halfX, halfY, random))
    const [a, b] = [last, points[points.length - 1] ?? last]
    heading = Math.atan2(b[1] - a[1], b[0] - a[0])
  }
  points.push([0, 0])

  // every touchdown takes energy: each hop is shorter in time (and so lower), then a slow roll-out
  const durations = points.slice(1).map((_, index) => (index < TOUCHDOWNS ? RESTITUTION ** index : ROLL_OUT_TIME))
  const total = durations.reduce((sum, d) => sum + d, 0)
  let elapsed = 0
  const legs = points.slice(1).map((to, index): Leg => {
    const from = points[index] ?? to
    const duration = durations[index] ?? 0
    const rollingOut = index === points.length - 2
    const direction = normalize([to[0] - from[0], to[1] - from[1], 0.0001])
    // rolling axis lies in the table across the motion; a random lean makes the tumble irregular
    const lean = (random() - 0.5) * 0.9
    const axis = normalize([-direction[1], direction[0], lean])
    const roll = length(from, to) / ROLL_RADIUS + (rollingOut ? 0 : AIR_TUMBLE * random())
    const start = elapsed / total
    elapsed += duration
    return {
      from,
      to,
      start,
      end: elapsed / total,
      // under gravity a hop's height goes with the square of its time in the air
      hop: rollingOut ? 0 : duration ** 2,
      axis,
      // negative: the angle left to turn shrinks as the leg runs, so the die turns forward along its path
      angle: -roll,
    }
  })
  return { legs, rock: normalize([random() - 0.5, random() - 0.5, 0.2]) }
}

/** How far from the middle each touchdown lands, as a share of the free room: it closes in on the middle. */
const TOUCHDOWN_RINGS = [0.75, 0.45, 0.22] as const

/**
 * Where the die comes down next: on a ring closer to the middle each time, turned off its heading like a die
 * off an edge (the first one, the throw itself, nearly straight on).
 */
function nextTouchdown(
  from: Point,
  heading: number,
  touchdown: number,
  halfX: number,
  halfY: number,
  random: () => number,
): Point {
  const ring = TOUCHDOWN_RINGS[touchdown] ?? 0
  const at = (angle: number): Point => [Math.cos(angle) * ring * halfX, Math.sin(angle) * ring * halfY]
  const turnFrom = (to: Point) => {
    const turn = Math.atan2(to[1] - from[1], to[0] - from[0]) - heading
    return Math.abs(Math.atan2(Math.sin(turn), Math.cos(turn)))
  }
  const fits = (turn: number) => (touchdown === 0 ? turn < MIN_DEFLECTION : turn >= MIN_DEFLECTION && turn <= MAX_DEFLECTION)
  let best = at(random() * Math.PI * 2)
  for (let attempt = 0; attempt < DEFLECTION_TRIES; attempt++) {
    const candidate = at(random() * Math.PI * 2)
    if (fits(turnFrom(candidate))) return candidate
    if (Math.abs(turnFrom(candidate) - MIN_DEFLECTION) < Math.abs(turnFrom(best) - MIN_DEFLECTION)) best = candidate
  }
  return best
}

export interface Pose {
  rotation: Mat3
  /** Offset from the landing point in px. */
  offset: Point
  /** Height above the table (0–1): bigger, and its shadow further away and softer. */
  lift: number
}

/** Share of the roll spent travelling; the rest is the rocking on the final face. */
const TRAVEL = 0.8
const ROCK_ANGLE = 0.2
const ROCK_SWINGS = 2.5

const easeOut = (t: number) => 1 - (1 - t) ** 2

/**
 * Where the die is at `t` (0 thrown … 1 at rest) on its way to show `value`. The turn still to come is the
 * product of every leg's tumble from the current one on, so it shrinks to none exactly at the landing and the
 * die ends on its resting pose.
 */
export function poseAt(t: number, value: number, thrown: Throw): Pose {
  const travel = Math.min(1, t / TRAVEL)
  const { legs } = thrown
  const index = Math.max(0, legs.findIndex((leg) => travel <= leg.end))
  const leg = legs[index]
  if (!leg) return { rotation: restingPose(value), offset: [0, 0], lift: 0 }
  const span = leg.end - leg.start || 1
  const raw = Math.min(1, Math.max(0, (travel - leg.start) / span))
  // the roll-out slows to a stop; flights keep their speed
  const s = index === legs.length - 1 ? easeOut(raw) : raw
  let turn = rotation(leg.axis, leg.angle * (1 - s))
  for (const later of legs.slice(index + 1)) turn = multiply(turn, rotation(later.axis, later.angle))
  if (t > TRAVEL) {
    const settle = (t - TRAVEL) / (1 - TRAVEL)
    const swing = ROCK_ANGLE * (1 - settle) ** 2 * Math.sin(settle * Math.PI * 2 * ROCK_SWINGS)
    turn = multiply(rotation(thrown.rock, swing), turn)
  }
  return {
    rotation: multiply(turn, restingPose(value)),
    offset: [leg.from[0] + (leg.to[0] - leg.from[0]) * s, leg.from[1] + (leg.to[1] - leg.from[1]) * s],
    lift: leg.hop * 4 * s * (1 - s),
  }
}
