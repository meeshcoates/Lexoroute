import { useState } from 'react'
import type { SourceId } from '../api/etymology'
import { useRecentSearches } from '../hooks/useRecentSearches'
import { getLanguageName, type LanguageCode } from '../languages'

interface Props {
  onSelect: (word: string, lang: LanguageCode, source: SourceId) => void
  hasResult: boolean
}

function relativeTime(ms: number): string {
  const diff = Date.now() - ms
  if (diff < 60_000) return 'just now'
  const mins = Math.floor(diff / 60_000)
  if (mins < 60) return `${mins}m ago`
  const hours = Math.floor(mins / 60)
  if (hours < 24) return `${hours}h ago`
  const days = Math.floor(hours / 24)
  return `${days}d ago`
}

// Floating, always-visible feed pinned to the top-left of the map area (the
// top-right is taken by the language legend). Auto-expanded on the landing
// screen, collapsed to a pill once a word is on screen so it stays out of the
// way. The parent remounts this via `key` when hasResult flips, which resets the
// open/collapsed default for the new mode.
export function RecentSearches({ onSelect, hasResult }: Props) {
  const { data } = useRecentSearches()
  const [open, setOpen] = useState(!hasResult)

  const searches = data?.searches ?? []
  if (searches.length === 0) return null

  return (
    <div className="absolute top-3 left-3 z-[15] flex flex-col items-start gap-2 max-w-[calc(100vw-1.5rem)]">
      <button
        type="button"
        onClick={() => setOpen(v => !v)}
        aria-expanded={open}
        className="pointer-events-auto flex items-center gap-2 rounded-full border border-[#30403A]
          bg-[#0A120F]/85 backdrop-blur px-3 py-1.5 text-[#B9C2B8] shadow-lg shadow-black/20
          hover:border-[#3BAF95]/60 transition-colors"
      >
        <span className="relative flex h-2 w-2 shrink-0">
          <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-[#3BAF95] opacity-70" />
          <span className="relative inline-flex h-2 w-2 rounded-full bg-[#3BAF95]" />
        </span>
        <span className="text-[10px] font-semibold uppercase tracking-widest">Recent</span>
        <span className="text-xs text-[#78867D]">{searches.length}</span>
        <span className="text-[10px] text-[#78867D]">{open ? '▲' : '▼'}</span>
      </button>

      {open && (
        <div className="pointer-events-auto w-[min(280px,calc(100vw-1.5rem))] rounded-xl border border-[#30403A]
          bg-[#0A120F]/90 backdrop-blur p-3 shadow-xl shadow-black/30">
          <div className="no-scrollbar flex flex-wrap gap-2 max-h-[46dvh] overflow-y-auto">
            {searches.map(s => (
              <button
                key={`${s.word}:${s.lang}:${s.source}`}
                onClick={() => onSelect(s.word, s.lang as LanguageCode, s.source as SourceId)}
                title={`${getLanguageName(s.lang)} · ${s.count > 1 ? `${s.count} searches · ` : ''}${relativeTime(s.searched_at_ms)}`}
                className="group flex items-center gap-1.5 rounded-full border border-[#30403A] bg-[#1D2925]
                  px-3 py-1.5 text-sm text-[#F1ECE2] transition-colors
                  hover:border-[#3BAF95] hover:bg-[#23332E] active:scale-[0.97]"
              >
                <span className="truncate max-w-[10rem]">{s.word}</span>
                <span className="text-[10px] font-medium uppercase text-[#78867D]">
                  {s.lang}
                </span>
                {s.count > 1 && (
                  <span className="rounded-full bg-[#3BAF95]/15 px-1.5 text-[10px] font-medium text-[#3BAF95]">
                    {s.count}
                  </span>
                )}
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}
