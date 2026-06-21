export const DEG = Math.PI / 180
export const RAD = 180 / Math.PI

function toVector([lng, lat]: [number, number]): [number, number, number] {
  const lambda = lng * DEG
  const phi = lat * DEG
  const cosPhi = Math.cos(phi)
  return [cosPhi * Math.cos(lambda), cosPhi * Math.sin(lambda), Math.sin(phi)]
}

function fromVector([x, y, z]: [number, number, number]): [number, number] {
  return [Math.atan2(y, x) * RAD, Math.atan2(z, Math.sqrt(x * x + y * y)) * RAD]
}

function greatCirclePosition(a: [number, number], b: [number, number], t: number): [number, number] {
  const va = toVector(a)
  const vb = toVector(b)
  const dot = Math.max(-1, Math.min(1, va[0]*vb[0] + va[1]*vb[1] + va[2]*vb[2]))
  const omega = Math.acos(dot)
  if (omega < 1e-6) return a
  const sinOmega = Math.sin(omega)
  const sa = Math.sin((1 - t) * omega) / sinOmega
  const sb = Math.sin(t * omega) / sinOmega
  return fromVector([sa*va[0]+sb*vb[0], sa*va[1]+sb*vb[1], sa*va[2]+sb*vb[2]])
}

export function greatCirclePath(a: [number, number], b: [number, number]): [number, number][] {
  return Array.from({ length: 33 }, (_, i) => greatCirclePosition(a, b, i / 32))
}

export function positionOnPath(path: [number, number][], t: number): [number, number] {
  const clamped = Math.max(0, Math.min(1, t))
  const scaled = clamped * (path.length - 1)
  const idx = Math.min(path.length - 2, Math.floor(scaled))
  const lt = scaled - idx
  const s = path[idx], e = path[idx + 1]
  return [s[0] + (e[0] - s[0]) * lt, s[1] + (e[1] - s[1]) * lt]
}
