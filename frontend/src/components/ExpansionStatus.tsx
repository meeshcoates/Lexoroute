import { LANG_PALETTE, getLangColor } from './languageColors'
import type { FamilyEntry } from '../types/etymology'
import type { SourceId } from '../api/etymology'

const TARGET_LANGS = Object.keys(LANG_PALETTE).filter(l => l !== 'en')

interface Props {
  source: SourceId
  hasData: boolean
  isSearching: boolean
  familyEntries: FamilyEntry[]
}

export function ExpansionStatus({ source, hasData, isSearching, familyEntries }: Props) {
  if (source === 'llm' || !hasData) return null

  const foundLangs = new Set(
    familyEntries.filter(e => !e.is_primary).map(e => e.lang)
  )
  const foundCount = foundLangs.size

  return (
    <div className="no-scrollbar shrink-0 px-3 sm:px-4 py-1.5 sm:py-2 border-b border-[#30403A]/40 bg-[#0D1211] flex items-center gap-2 sm:gap-3 overflow-x-auto">
      <div className="flex items-center gap-1.5 shrink-0">
        {isSearching ? (
          <span className="w-2.5 h-2.5 rounded-full border border-[#3BAF95]/60 border-t-transparent animate-spin inline-block shrink-0" />
        ) : (
          <span className="w-2.5 h-2.5 rounded-full bg-[#3BAF95]/30 inline-block shrink-0" />
        )}
        <span className="text-xs text-[#78867D] whitespace-nowrap">
          {isSearching
            ? foundCount > 0
              ? `${foundCount} found · searching`
              : 'searching languages'
            : foundCount > 0
              ? `found in ${foundCount} other language${foundCount !== 1 ? 's' : ''}`
              : 'no cognates found'
          }
        </span>
      </div>
      <div className="flex gap-1 sm:flex-wrap">
        {TARGET_LANGS.map(lang => {
          const found = foundLangs.has(lang)
          const [r, g, b] = getLangColor(lang)
          return (
            <span
              key={lang}
              className="text-[10px] px-1.5 py-0.5 rounded font-mono transition-all duration-700"
              style={found
                ? {
                    color: `rgb(${r},${g},${b})`,
                    background: `rgba(${r},${g},${b},0.12)`,
                    border: `1px solid rgba(${r},${g},${b},0.3)`,
                  }
                : {
                    color: 'rgba(185,194,184,0.2)',
                    background: 'transparent',
                    border: '1px solid rgba(185,194,184,0.08)',
                  }
              }
            >
              {lang}
            </span>
          )
        })}
      </div>
    </div>
  )
}
