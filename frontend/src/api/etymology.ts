import type { EtymologyResponse } from '../types/etymology'

export type SourceId = 'combined' | 'wikidata' | 'wiktionary' | 'llm'

export async function fetchEtymology(
  word: string,
  lang = 'en',
  source: SourceId = 'combined',
): Promise<EtymologyResponse> {
  const params = new URLSearchParams({ word, lang, source })
  const res = await fetch(`/api/etymology?${params}`)

  if (res.status === 404) throw new Error(`No etymology found for "${word}"`)
  if (res.status === 408) throw new Error('Query timed out. Try again.')
  if (!res.ok) throw new Error(`Server error: ${res.status}`)

  return res.json()
}
