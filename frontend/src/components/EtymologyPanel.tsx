import type { EtymologyNode } from '../types/etymology'

function collectDFS(node: EtymologyNode): EtymologyNode[] {
  return [node, ...node.children.flatMap(collectDFS)]
}

function eraLabel(era: number | null): string | null {
  if (era === null) return null
  return era < 0 ? `${Math.abs(era)} BCE` : `${era} CE`
}

interface Props {
  root: EtymologyNode
}

export function EtymologyPanel({ root }: Props) {
  const nodes = collectDFS(root)
  const mappedCount = nodes.filter(node => node.coordinates !== null).length

  return (
    <div className="shrink-0 h-[34dvh] min-h-40 w-full overflow-y-auto z-20
      bg-[#17211E]/93 backdrop-blur-md border-t border-[#30403A]
      md:absolute md:right-0 md:top-0 md:bottom-0 md:h-auto md:w-64 md:border-t-0 md:border-l">
      <div className="p-3 md:p-4">
        <div className="mb-4">
          <p className="text-[10px] font-semibold uppercase tracking-widest text-[#78867D]">
            Etymology Chain
          </p>
          <p className="mt-1 text-xs text-[#B9C2B8]">
            {mappedCount} of {nodes.length} steps shown on map
          </p>
        </div>

        {nodes.map((node, i) => (
          <div key={node.id} className="relative flex gap-3 pb-4">
            {i < nodes.length - 1 && (
              <div className="absolute left-[10px] top-5 bottom-0 w-px bg-[#30403A]" />
            )}
            <div className={`shrink-0 mt-[3px] w-5 h-5 rounded-full border flex items-center justify-center ${
              node.coordinates
                ? 'border-[#3BAF95] bg-[#3BAF95]/15'
                : 'border-[#78867D] bg-[#1D2925]'
            }`}>
              <div className={`w-1.5 h-1.5 rounded-full ${
                node.coordinates ? 'bg-[#3BAF95]' : 'bg-[#78867D]'
              }`} />
            </div>
            <div className="min-w-0">
              <p className="font-semibold text-[#F1ECE2] leading-snug">{node.lemma}</p>
              <p className="text-[#D0A06B] text-xs mt-0.5">{node.language}</p>
              {node.era !== null && (
                <span className="inline-block mt-1 px-1.5 py-px rounded text-[10px]
                  bg-[#B9824A]/18 text-[#D0A06B] border border-[#B9824A]/45">
                  {eraLabel(node.era)}
                </span>
              )}
              <div className="mt-1 flex flex-wrap gap-1">
                <span className="inline-block px-1.5 py-px rounded text-[10px]
                  bg-[#1D2925] text-[#78867D] border border-[#30403A]">
                  {node.source}
                </span>
                {!node.coordinates && (
                  <span className="inline-block px-1.5 py-px rounded text-[10px]
                    bg-[#1D2925] text-[#B9C2B8] border border-[#78867D]/45">
                    not mapped
                  </span>
                )}
              </div>
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}
