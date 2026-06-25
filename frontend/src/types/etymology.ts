export interface EtymologyNode {
  id: string
  lemma: string
  language: string
  language_qid: string
  coordinates: [number, number] | null
  era: number | null
  source: string
  children: EtymologyNode[]
  historical_note?: string
  // Lexical metadata carried through from the v2 graph (Wiktextract).
  ipa?: string | null
  transliteration?: string | null
  gloss?: string | null
}

export interface EtymologyResponse {
  word: string
  root: EtymologyNode
  node_count: number
  story?: string
}

export interface FamilyEntry {
  lang: string
  is_primary: boolean
  data: EtymologyResponse
}

export interface FamilyResponse {
  entries: FamilyEntry[]
  status: 'expanding' | 'done'
}

// Sense candidates for the disambiguation picker.
export interface SenseCandidate {
  sense_id: string
  pos: string | null
  gloss: string | null
  etymology_group: string
  ipa: string | null
  transliteration: string | null
}

export interface SensesResponse {
  word: string
  lang: string
  senses: SenseCandidate[]
}

export interface RecentSearch {
  word: string
  lang: string
  source: string
  count: number
  searched_at_ms: number
}

export interface RecentSearchesResponse {
  searches: RecentSearch[]
}

// Graph types for the v2 endpoint.

export interface GraphNode {
  id: string
  lemma: string
  language: string
  language_qid: string | null
  lang_code: string | null
  coordinates: [number, number] | null
  era: number | null
  source: string
  // Lexical metadata populated by the Wiktextract source.
  ipa: string | null
  transliteration: string | null
  gloss: string | null
  confidence: number
}

export interface GraphEdge {
  source_id: string
  target_id: string
  relation: string
  citation: string | null
  source?: string | null
  confidence?: number
}

export interface GraphResponse {
  word: string
  nodes: GraphNode[]
  edges: GraphEdge[]
  root_ids: string[]
  node_count: number
  diagnostics: string[]
}
