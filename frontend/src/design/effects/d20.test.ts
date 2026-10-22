import { describe, expect, test } from 'vitest'
import { apply, dot, faceMatrix, FACES, poseAt, project, randomThrow, restingPose, VERTICES, type Point, type Vec3 } from './d20'

const SIZE = 100
const corner = (index: number): Vec3 => VERTICES[index] ?? [0, 0, 0]
const distance = (a: Vec3, b: Vec3) => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2])

const projected = (value: number) => {
  const face = FACES.find((candidate) => candidate.value === value)
  if (!face) throw new Error(`no face ${value}`)
  const pose = restingPose(value)
  return face.vertices.map((index) => project(apply(pose, corner(index)), SIZE)) as [Point, Point, Point]
}

describe('d20', () => {
  test('is a regular icosahedron: 12 corners on the sphere, 20 faces with equal edges', () => {
    expect(VERTICES).toHaveLength(12)
    expect(FACES).toHaveLength(20)
    for (const v of VERTICES) expect(Math.hypot(...v)).toBeCloseTo(1)
    const edges = FACES.flatMap(({ vertices: [a, b, c] }) => [
      distance(corner(a), corner(b)),
      distance(corner(b), corner(c)),
      distance(corner(c), corner(a)),
    ])
    for (const edge of edges) expect(edge).toBeCloseTo(edges[0] ?? NaN)
  })

  test('is numbered 1 to 20 once each, opposite faces adding up to 21', () => {
    expect(FACES.map((face) => face.value).sort((a, b) => a - b)).toEqual(Array.from({ length: 20 }, (_, i) => i + 1))
    for (const face of FACES) {
      const opposite = FACES.find((other) => dot(other.normal, face.normal) < -0.999)
      expect((opposite?.value ?? 0) + face.value).toBe(21)
    }
  })

  test.each(Array.from({ length: 20 }, (_, i) => i + 1))('comes to rest showing %i to the viewer, upright and readable', (value) => {
    const pose = restingPose(value)
    const front = FACES.map((face) => ({ value: face.value, z: apply(pose, face.normal)[2] })).reduce((best, face) =>
      face.z > best.z ? face : best,
    )
    expect(front.value).toBe(value)
    expect(front.z).toBeCloseTo(1)
    // the number's matrix is an upright, unmirrored scale: no turn, no shear, no flip
    const [a, b, c, d] = faceMatrix(projected(value))
    expect(a).toBeGreaterThan(0)
    expect(d).toBeCloseTo(a)
    expect(b).toBeCloseTo(0)
    expect(c).toBeCloseTo(0)
  })

  test('rejects a value no d20 has', () => {
    expect(() => restingPose(21)).toThrow(RangeError)
  })

  test('a throw comes in from the screen edge and ends at rest on the given face', () => {
    const thrown = randomThrow(1000, 800, seeded(3))
    const start = poseAt(0, 17, thrown)
    expect(Math.abs(start.offset[0])).toBeGreaterThan(500)
    const end = poseAt(1, 17, thrown)
    expect(end.offset[0]).toBeCloseTo(0)
    expect(end.offset[1]).toBeCloseTo(0)
    expect(end.lift).toBeCloseTo(0)
    end.rotation.forEach((cell, index) => expect(cell).toBeCloseTo(restingPose(17)[index] ?? NaN))
  })

  test.each([1, 2, 3, 4, 5, 6, 7, 8])('throw %i bounces around irregularly but stays on screen and moves smoothly', (seed) => {
    const [width, height] = [1280, 720]
    const thrown = randomThrow(width, height, seeded(seed))
    const samples = Array.from({ length: 401 }, (_, i) => poseAt(i / 400, 9, thrown))
    // after it has come in, the whole die stays inside the screen
    const entered = samples.findIndex((pose) => Math.abs(pose.offset[0]) < width / 2 - 100)
    for (const pose of samples.slice(entered)) {
      expect(Math.abs(pose.offset[0])).toBeLessThanOrEqual(width / 2 - 100)
      expect(Math.abs(pose.offset[1])).toBeLessThanOrEqual(height / 2 - 100)
    }
    // it is deflected at touchdowns: its heading turns sharply at least twice
    const headings = thrown.legs.map((leg) => Math.atan2(leg.to[1] - leg.from[1], leg.to[0] - leg.from[0]))
    const turns = headings.slice(1).map((h, i) => Math.abs(Math.atan2(Math.sin(h - (headings[i] ?? 0)), Math.cos(h - (headings[i] ?? 0)))))
    expect(turns.filter((turn) => turn > 0.5).length).toBeGreaterThanOrEqual(2)
    // no jumps: position and orientation change little from one sample to the next
    samples.slice(1).forEach((pose, i) => {
      const before = samples[i]
      if (!before) return
      expect(Math.hypot(pose.offset[0] - before.offset[0], pose.offset[1] - before.offset[1])).toBeLessThan(40)
      const change = Math.max(...pose.rotation.map((cell, k) => Math.abs(cell - (before.rotation[k] ?? 0))))
      expect(change).toBeLessThan(0.35)
    })
    // it covers the most ground on the first hop and only rolls a short way out at the end
    const lengths = thrown.legs.map((leg) => Math.hypot(leg.to[0] - leg.from[0], leg.to[1] - leg.from[1]))
    expect(lengths[lengths.length - 1]).toBeLessThan((lengths[0] ?? 0) / 2)
    // each hop is lower than the one before it, and it rolls out on the table
    const hops = thrown.legs.map((leg) => leg.hop)
    hops.slice(1).forEach((hop, i) => expect(hop).toBeLessThan(hops[i] ?? 0))
    expect(hops[hops.length - 1]).toBe(0)
  })
})

/** A small deterministic random source, so each throw in a test is the same every run. */
function seeded(seed: number) {
  let state = seed * 9301 + 49297
  return () => {
    state = (state * 9301 + 49297) % 233280
    return state / 233280
  }
}
