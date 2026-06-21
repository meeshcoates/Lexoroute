import type { SourceId } from '../api/etymology'

const DATA_SOURCES: { id: SourceId; label: string }[] = [
  { id: 'combined', label: 'Combined' },
  { id: 'wikidata', label: 'Wikidata' },
  { id: 'wiktionary', label: 'Wiktionary' },
  { id: 'wiktextract', label: 'Wiktextract' },
]

interface Props {
  value: SourceId
  onChange: (v: SourceId) => void
  onGenerateStory?: () => void
  generatingStory?: boolean
}

export function SourceSelector({ value, onChange, onGenerateStory, generatingStory }: Props) {
  return (
    <div className="no-scrollbar flex items-center gap-2 overflow-x-auto">
      <div className="flex gap-0.5 p-0.5 rounded-lg bg-[#1D2925] border border-[#30403A] shrink-0">
        {DATA_SOURCES.map(s => (
          <button
            key={s.id}
            onClick={() => onChange(s.id)}
            className={`min-h-8 px-3 py-1 rounded-md text-xs font-medium transition-colors ${
              value === s.id
                ? 'bg-[#3BAF95] text-[#07110F]'
                : 'text-[#78867D] hover:text-[#B9C2B8]'
            }`}
          >
            {s.label}
          </button>
        ))}
      </div>

      {onGenerateStory && (
        <button
          onClick={onGenerateStory}
          disabled={generatingStory}
          className="min-h-8 flex items-center gap-1 px-3 py-1.5 rounded-lg text-xs font-medium border
            transition-colors shrink-0 disabled:opacity-50 disabled:cursor-not-allowed
            bg-[#1D1830] border-[#3D2E5A] text-[#A98FD8]
            hover:bg-[#251D40] hover:border-[#7C5CBF] enabled:hover:text-[#C8B0F0]"
        >
          <span className="text-[11px] leading-none">{generatingStory ? '…' : '✦'}</span>
          {generatingStory ? 'Generating…' : 'Generate Story'}
        </button>
      )}
    </div>
  )
}
