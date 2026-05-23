export function eraLabel(era: number | null): string | null {
  if (era === null) return null
  return era < 0 ? `${Math.abs(era)} BCE` : `${era} CE`
}
