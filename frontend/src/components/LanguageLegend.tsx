import type { FamilyEntry } from '../types/etymology'

export const LANG_PALETTE: Record<string, [number, number, number]> = {
  en: [208, 160, 107],
  fr: [100, 149, 237],
  de: [147, 112, 219],
  es: [220, 100,  80],
  it: [ 80, 200, 120],
  pt: [ 64, 176, 214],
  nl: [240, 180,  60],
  ru: [200,  80, 100],
  ar: [ 80, 200, 200],
  fa: [230, 145,  65],
  tr: [190,  80, 130],
  ja: [235, 100, 150],
  ko: [140, 100, 240],
  zh: [240, 140,  60],
}

const DEFAULT_COLOR: [number, number, number] = [120, 150, 140]

export function getLangColor(lang: string): [number, number, number] {
  return LANG_PALETTE[lang] ?? DEFAULT_COLOR
}

function toCSS([r, g, b]: [number, number, number]): string {
  return `rgb(${r},${g},${b})`
}

interface Props {
  entries: FamilyEntry[]
  expanding: boolean
}

export function LanguageLegend({ entries, expanding }: Props) {
  if (entries.length <= 1 && !expanding) return null

  return (
    <div
      style={{
        position: 'absolute',
        top: 16,
        right: 16,
        background: 'rgba(10,18,15,0.80)',
        backdropFilter: 'blur(6px)',
        border: '1px solid rgba(255,255,255,0.08)',
        borderRadius: 10,
        padding: '10px 14px',
        minWidth: 140,
        pointerEvents: 'none',
      }}
    >
      <div style={{ fontSize: 10, color: 'rgba(216,206,186,0.45)', marginBottom: 7, letterSpacing: '0.06em', textTransform: 'uppercase' }}>
        Languages
      </div>
      {entries.map(e => (
        <div key={e.lang} style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 5 }}>
          <span
            style={{
              display: 'inline-block',
              width: 10,
              height: 10,
              borderRadius: '50%',
              background: toCSS(getLangColor(e.lang)),
              flexShrink: 0,
            }}
          />
          <span style={{ fontSize: 12, color: e.is_primary ? '#F1ECE2' : '#B9C2B8' }}>
            {e.data.word}
            <span style={{ marginLeft: 4, fontSize: 10, color: 'rgba(216,206,186,0.4)' }}>
              {e.lang}
            </span>
          </span>
        </div>
      ))}
      {expanding && (
        <div style={{ display: 'flex', alignItems: 'center', gap: 7, marginTop: 4 }}>
          <span style={{
            display: 'inline-block', width: 10, height: 10, borderRadius: '50%',
            border: '1.5px solid rgba(59,175,149,0.5)', flexShrink: 0,
          }} />
          <span style={{ fontSize: 11, color: 'rgba(59,175,149,0.6)', fontStyle: 'italic' }}>
            finding more…
          </span>
        </div>
      )}
    </div>
  )
}
