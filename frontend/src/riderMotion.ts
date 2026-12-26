import type { Point } from './api'

export function buildPath(points: Point[]) {
  const distances = [0]

  for (let i = 1; i < points.length; i++) {
    const [lat, lng] = points[i - 1]
    const [nextLat, nextLng] = points[i]

    const east = (nextLng - lng) * Math.cos(lat * Math.PI / 180)
    const length = Math.hypot(nextLat - lat, east)

    distances.push(distances[i - 1] + length)
  }

  const total = distances[distances.length - 1]

  return (progress: number) => {
    const target = Math.min(1, Math.max(0, progress)) * total

    let end = 1
    while (end < points.length - 1 && distances[end] < target) {
      end++
    }

    const [lat, lng] = points[end - 1]
    const [nextLat, nextLng] = points[end]

    const length = distances[end] - distances[end - 1]
    const fraction = length ? (target - distances[end - 1]) / length : 0

    const position: Point = [
      lat + (nextLat - lat) * fraction,
      lng + (nextLng - lng) * fraction,
    ]

    const east = (nextLng - lng) * Math.cos(lat * Math.PI / 180)
    const angle = Math.atan2(lat - nextLat, east) * 180 / Math.PI

    return { position, angle }
  }
}