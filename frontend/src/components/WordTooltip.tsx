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
        bg-[#17211E]/95 border border-[#30403A]"
      style={{ left: x + 12, top: y - 8 }}
    >
      <p className="font-semibold text-[#F1ECE2] text-base leading-snug">{node.lemma}</p>
      <p className="text-[#D0A06B] text-xs mt-0.5">{node.language}</p>
      {era && <p className="text-[#78867D] text-xs mt-0.5">{era}</p>}
      <p className="text-[#78867D] text-[10px] mt-1">source: {node.source}</p>
    </div>
  )
}
