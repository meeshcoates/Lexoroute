import { useRef, type PointerEvent } from 'react'
import type { EtymologyNode } from '../types/etymology'
import { eraLabel } from './formatting'

function collectDFS(node: EtymologyNode): EtymologyNode[] {
  return [node, ...node.children.flatMap(collectDFS)]
}

interface Props {
  root: EtymologyNode
  mode: SheetMode
  onModeChange: (mode: SheetMode) => void
}

export type SheetMode = 'collapsed' | 'expanded' | 'full'

export function EtymologyPanel({ root, mode, onModeChange }: Props) {
  const dragStartY = useRef<number | null>(null)
  const handledSwipe = useRef(false)
  const nodes = collectDFS(root)
  const mappedCount = nodes.filter(node => node.coordinates !== null).length
  const mobileHeight =
    mode === 'collapsed' ? 'h-[78px]' :
    mode === 'expanded' ? 'h-[55dvh]' :
    'h-full'
  const nextMode = mode === 'collapsed' ? 'expanded' : mode === 'expanded' ? 'full' : 'collapsed'

  function handlePointerDown(e: PointerEvent<HTMLButtonElement>) {
    dragStartY.current = e.clientY
    handledSwipe.current = false
  }

  function handlePointerUp(e: PointerEvent<HTMLButtonElement>) {
    if (dragStartY.current === null) return
    const deltaY = e.clientY - dragStartY.current
    dragStartY.current = null

    if (Math.abs(deltaY) < 36) return

    handledSwipe.current = true
    if (deltaY < 0) {
      onModeChange(mode === 'collapsed' ? 'expanded' : 'full')
    } else {
      onModeChange(mode === 'full' ? 'expanded' : 'collapsed')
    }
  }

  function handleToggle() {
    if (handledSwipe.current) {
      handledSwipe.current = false
      return
    }
    onModeChange(nextMode)
  }

  return (
    <div className={`absolute left-0 right-0 bottom-0 ${mobileHeight} w-full overflow-hidden z-20
      bg-[#17211E]/93 backdrop-blur-md border-t border-[#30403A]
      transition-[height] duration-200 ease-out
      md:left-auto md:right-0 md:top-0 md:bottom-0 md:h-auto md:w-64 md:border-t-0 md:border-l`}>
      <div className="sticky top-0 z-10 bg-[#17211E]/95 backdrop-blur-md border-b border-[#30403A]/70 md:hidden">
        <button
          type="button"
          onPointerDown={handlePointerDown}
          onPointerUp={handlePointerUp}
          onClick={handleToggle}
          className="w-full touch-none px-4 py-2 text-left"
          aria-label="Toggle etymology chain panel"
        >
          <span className="block mx-auto mb-2 h-1 w-10 rounded-full bg-[#78867D]/60" />
          <span className="flex items-center justify-between gap-3">
            <span className="min-w-0">
              <span className="block text-[10px] font-semibold uppercase tracking-widest text-[#78867D]">
                Etymology Chain
              </span>
              <span className="block mt-0.5 text-xs text-[#B9C2B8] truncate">
                {nodes.length} step{nodes.length !== 1 ? 's' : ''} · {mappedCount} mapped
              </span>
            </span>
            <span className="text-xs text-[#3BAF95] shrink-0">
              {mode === 'collapsed' ? 'Open' : mode === 'expanded' ? 'Full' : 'Min'}
            </span>
          </span>
        </button>
      </div>

      <div className={`h-full overflow-y-auto ${mode === 'collapsed' ? 'hidden md:block' : ''}`}>
        <div className="p-3 md:p-4 pb-[calc(1rem+env(safe-area-inset-bottom))]">
          <div className="mb-4 hidden md:block">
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
    </div>
  )
}
