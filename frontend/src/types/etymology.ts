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
