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
