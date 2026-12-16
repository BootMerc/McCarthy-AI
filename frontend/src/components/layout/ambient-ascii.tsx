import type { CSSProperties } from "react"

const columns = 360
const rowCount = 64
const waveBands = [
  { center: 7, frequency: 0.023, phase: 0.2 },
  { center: 23, frequency: 0.027, phase: 1.6 },
  { center: 39, frequency: 0.019, phase: 3.1 },
  { center: 55, frequency: 0.025, phase: 4.7 },
]
const glyphs = "@#%x*+=~-:.,"

function cellNoise(row: number, column: number) {
  const value = Math.sin(column * 127.1 + row * 311.7) * 43758.5453123
  return value - Math.floor(value)
}

const rows = Array.from({ length: rowCount }, (_, row) => {
  const line = Array.from({ length: columns }, (_, column) => {
    let nearestWave = Number.POSITIVE_INFINITY

    for (const wave of waveBands) {
      const center =
        wave.center +
        Math.sin(column * wave.frequency + wave.phase) * 4.8 +
        Math.sin(column * wave.frequency * 0.43 - wave.phase) * 2.1
      nearestWave = Math.min(nearestWave, Math.abs(row - center))
    }

    const strength = Math.max(0, 1 - nearestWave / 8.5)
    const noise = cellNoise(row, column)

    if (noise > 0.28 + strength * 0.68) return " "

    const characterIndex = Math.min(
      glyphs.length - 1,
      Math.floor((nearestWave / 8.5) * 7 + noise * 5)
    )
    return glyphs[characterIndex]
  }).join("")

  return line
})

export function AmbientAscii() {
  return (
    <div className="ambient-ascii" aria-hidden="true">
      <div className="ambient-wave-field">
        {rows.map((line, index) => (
          <div
            className="ambient-wave-row"
            style={{ "--row-index": index } as CSSProperties}
            key={index}
          >
            {line}
          </div>
        ))}
      </div>
    </div>
  )
}
