import type { SenseGroup } from './senseGroups'

interface Props {
  groups: SenseGroup[]
  selected: string
  onSelect: (group: string) => void
}

/**
 * Phase 4: lets the user switch which etymology of a homograph is traced
 * (e.g. "date" the fruit vs the point in time). Renders nothing for 0–1 group.
 */
export function SensePicker({ groups, selected, onSelect }: Props) {
  if (groups.length < 2) return null
  return (
    <div className="flex items-center gap-2 flex-wrap mt-1">
      <span className="text-[10px] uppercase tracking-widest text-[#78867D] shrink-0">
        Etymology
      </span>
      <div className="flex gap-1 flex-wrap">
        {groups.map(g => {
          const label = g.gloss ?? g.pos ?? `Sense ${g.group}`
          return (
            <button
              key={g.group}
              onClick={() => onSelect(g.group)}
              title={label}
              className={`max-w-[14rem] truncate px-2 py-0.5 rounded-md text-xs border transition-colors ${
                selected === g.group
                  ? 'bg-[#3BAF95] border-[#3BAF95] text-[#07110F]'
                  : 'bg-[#1D2925] border-[#30403A] text-[#B9C2B8] hover:border-[#3BAF95]/60'
              }`}
            >
              {label}
            </button>
          )
        })}
      </div>
    </div>
  )
}
