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
}

export function SourceSelector({ value, onChange }: Props) {
  return (
    <div className="flex gap-0.5 p-0.5 rounded-lg bg-[#1D2925] border border-[#30403A] w-fit">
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
  )
}
