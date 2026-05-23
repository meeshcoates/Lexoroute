import { useState } from 'react'
import type { FamilyEntry } from '../types/etymology'
import { getLangColor, toCSS } from './languageColors'

interface Props {
  entries: FamilyEntry[]
  expanding: boolean
  compact?: boolean
}

export function LanguageLegend({ entries, expanding, compact = false }: Props) {
  const [open, setOpen] = useState(false)

  if (entries.length <= 1 && !expanding) return null

  if (compact) {
    const previewEntries = entries.slice(0, 3)

    return (
      <div
        style={{
          position: 'absolute',
          top: 12,
          right: 12,
          left: 12,
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'flex-end',
          justifyContent: 'flex-end',
          gap: 6,
          pointerEvents: 'none',
          zIndex: 12,
        }}
      >
        <button
          type="button"
          onClick={() => setOpen(v => !v)}
          style={{
            pointerEvents: 'auto',
            minHeight: 36,
            maxWidth: '100%',
            display: 'flex',
            alignItems: 'center',
            gap: 7,
            background: 'rgba(10,18,15,0.82)',
            backdropFilter: 'blur(6px)',
            border: '1px solid rgba(255,255,255,0.08)',
            borderRadius: 10,
            padding: '7px 10px',
            color: '#B9C2B8',
            fontSize: 12,
          }}
        >
          <span style={{ color: '#78867D' }}>Languages</span>
          {previewEntries.map(e => (
            <span
              key={e.lang}
              style={{
                width: 10,
                height: 10,
                borderRadius: '50%',
                background: toCSS(getLangColor(e.lang)),
                flexShrink: 0,
              }}
            />
          ))}
          {entries.length > previewEntries.length && (
            <span style={{ color: '#78867D' }}>+{entries.length - previewEntries.length}</span>
          )}
          {expanding && <span style={{ color: '#3BAF95' }}>...</span>}
        </button>
        {open && (
          <div
            style={{
              pointerEvents: 'auto',
              width: 'min(220px, 100%)',
              maxHeight: '34dvh',
              overflowY: 'auto',
              background: 'rgba(10,18,15,0.88)',
              backdropFilter: 'blur(6px)',
              border: '1px solid rgba(255,255,255,0.08)',
              borderRadius: 10,
              padding: '8px 10px',
              boxShadow: '0 10px 24px rgba(0,0,0,0.25)',
            }}
          >
            {entries.map(e => (
              <div key={e.lang} style={{ display: 'flex', alignItems: 'center', gap: 8, padding: '4px 0' }}>
                <span
                  style={{
                    width: 10,
                    height: 10,
                    borderRadius: '50%',
                    background: toCSS(getLangColor(e.lang)),
                    flexShrink: 0,
                  }}
                />
                <span style={{ minWidth: 0, flex: 1, color: e.is_primary ? '#F1ECE2' : '#B9C2B8', fontSize: 12, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                  {e.data.word}
                </span>
                <span style={{ color: 'rgba(216,206,186,0.45)', fontSize: 10, fontFamily: 'monospace' }}>
                  {e.lang}
                </span>
              </div>
            ))}
            {expanding && (
              <div style={{ color: '#3BAF95', fontSize: 11, fontStyle: 'italic', paddingTop: 4 }}>
                finding more…
              </div>
            )}
          </div>
        )}
      </div>
    )
  }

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
