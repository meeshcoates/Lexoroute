import type { EtymologyNode } from '../types/etymology'

interface Props {
  nodes: EtymologyNode[]
  x: number
  y: number
}

function eraStr(era: number | null) {
  if (era === null) return null
  return era < 0 ? `${Math.abs(era)} BCE` : `${era} CE`
}

export function WordTooltip({ nodes, x, y }: Props) {
  return (
    <div
      className="absolute z-50 pointer-events-none rounded-lg px-3 py-2 text-sm shadow-xl
        bg-[#17211E]/95 border border-[#30403A] max-w-64"
      style={{
        left: `min(${x + 12}px, calc(100% - 17rem))`,
        top: `max(0.5rem, ${y - 8}px)`,
        maxWidth: 'calc(100% - 1rem)',
      }}
    >
      {nodes.map((node, i) => (
        <div key={node.id} className={i > 0 ? 'border-t border-[#30403A] mt-1.5 pt-1.5' : ''}>
          <p className="font-semibold text-[#F1ECE2] text-base leading-snug">{node.lemma}</p>
          {(node.ipa || node.transliteration) && (
            <p className="text-[#9DB8C7] text-xs mt-0.5">
              {node.ipa && <span>{node.ipa}</span>}
              {node.ipa && node.transliteration && <span className="text-[#5E6B62]"> · </span>}
              {node.transliteration && <span className="italic">{node.transliteration}</span>}
            </p>
          )}
          <p className="text-[#D0A06B] text-xs mt-0.5">{node.language}</p>
          {node.gloss && (
            <p className="text-[#B9C2B8] text-xs mt-0.5 leading-snug">‘{node.gloss}’</p>
          )}
          {eraStr(node.era) && <p className="text-[#78867D] text-xs mt-0.5">{eraStr(node.era)}</p>}
          {node.historical_note && (
            <p className="text-[#B9C2B8] text-xs mt-1 leading-relaxed">{node.historical_note}</p>
          )}
          <p className="text-[#78867D] text-[10px] mt-1">source: {node.source}</p>
        </div>
      ))}
    </div>
  )
}
