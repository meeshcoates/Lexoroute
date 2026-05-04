import type { EtymologyNode } from '../types/etymology'

interface Props {
  node: EtymologyNode
  x: number
  y: number
}

export function WordTooltip({ node, x, y }: Props) {
  const era = node.era !== null
    ? node.era < 0 ? `${Math.abs(node.era)} BCE` : `${node.era} CE`
    : null

  return (
    <div
      className="absolute z-50 pointer-events-none rounded-lg px-3 py-2 text-sm shadow-xl
        bg-[#17211E]/95 border border-[#30403A] max-w-64"
      style={{ left: x + 12, top: y - 8 }}
    >
      <p className="font-semibold text-[#F1ECE2] text-base leading-snug">{node.lemma}</p>
      <p className="text-[#D0A06B] text-xs mt-0.5">{node.language}</p>
      {era && <p className="text-[#78867D] text-xs mt-0.5">{era}</p>}
      {node.historical_note && (
        <p className="text-[#B9C2B8] text-xs mt-1.5 leading-relaxed border-t border-[#30403A] pt-1.5">
          {node.historical_note}
        </p>
      )}
      <p className="text-[#78867D] text-[10px] mt-1">source: {node.source}</p>
    </div>
  )
}
