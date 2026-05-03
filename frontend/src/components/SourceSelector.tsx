import type { SourceId } from '../api/etymology'

const SOURCES: { id: SourceId; label: string }[] = [
  { id: 'combined', label: 'Combined' },
  { id: 'wikidata', label: 'Wikidata' },
  { id: 'wiktionary', label: 'Wiktionary' },
]

interface Props {
  value: SourceId
  onChange: (v: SourceId) => void
}

export function SourceSelector({ value, onChange }: Props) {
  return (
    <div className="flex gap-0.5 p-0.5 rounded-lg bg-[#1D2925] border border-[#30403A]">
      {SOURCES.map(s => (
        <button
          key={s.id}
          onClick={() => onChange(s.id)}
          className={`px-3 py-1 rounded-md text-xs font-medium transition-colors ${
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
