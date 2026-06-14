import type { SenseCandidate } from '../types/etymology'

export interface SenseGroup {
  group: string
  gloss: string | null
  pos: string | null
}

/** Collapse sense candidates to one option per distinct etymology group. */
export function toSenseGroups(senses: SenseCandidate[]): SenseGroup[] {
  const byGroup = new Map<string, SenseGroup>()
  for (const s of senses) {
    if (!byGroup.has(s.etymology_group)) {
      byGroup.set(s.etymology_group, { group: s.etymology_group, gloss: s.gloss, pos: s.pos })
    }
  }
  return [...byGroup.values()]
}
