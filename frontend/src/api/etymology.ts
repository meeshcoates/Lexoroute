import type { EtymologyResponse, FamilyResponse, GraphResponse, RecentSearchesResponse, SensesResponse } from '../types/etymology'
import { DEFAULT_LANGUAGE, type LanguageCode } from '../languages'

export type SourceId = 'combined' | 'wikidata' | 'wiktionary' | 'wiktextract'

function authHeaders(token?: string | null): HeadersInit | undefined {
  return token ? { Authorization: `Bearer ${token}` } : undefined
}

export async function fetchEtymology(
  word: string,
  lang: LanguageCode = DEFAULT_LANGUAGE,
  source: SourceId = 'combined',
  token?: string | null,
): Promise<EtymologyResponse> {
  const params = new URLSearchParams({ word, lang, source })
  const res = await fetch(`/api/etymology?${params}`, { headers: authHeaders(token) })

  if (res.status === 404) throw new Error(`No etymology found for "${word}"`)
  if (res.status === 408) throw new Error('Query timed out. Try again.')
  if (!res.ok) throw new Error(`Server error: ${res.status}`)

  return res.json()
}

export async function fetchEtymologyV2(
  word: string,
  lang: LanguageCode = DEFAULT_LANGUAGE,
  source: SourceId = 'combined',
  sense?: string | null,
  token?: string | null,
): Promise<GraphResponse> {
  const params = new URLSearchParams({ word, lang, source })
  if (sense) params.set('sense', sense)
  const res = await fetch(`/api/etymology/v2?${params}`, { headers: authHeaders(token) })

  if (res.status === 404) throw new Error(`No etymology found for "${word}"`)
  if (!res.ok) throw new Error(`Server error: ${res.status}`)

  return res.json()
}

// Phase 4: sense candidates for the disambiguation picker. Returns 200 + an
// empty list when the word has no Wiktextract entry, so callers proceed silently.
export async function fetchSenses(
  word: string,
  lang: LanguageCode = DEFAULT_LANGUAGE,
  token?: string | null,
): Promise<SensesResponse> {
  const params = new URLSearchParams({ word, lang })
  const res = await fetch(`/api/senses?${params}`, { headers: authHeaders(token) })
  if (!res.ok) throw new Error(`Server error: ${res.status}`)
  return res.json()
}

export async function fetchEtymologyFamily(
  word: string,
  lang: LanguageCode,
  source: SourceId,
  token?: string | null,
): Promise<FamilyResponse> {
  const params = new URLSearchParams({ word, lang, source })
  const res = await fetch(`/api/etymology/family?${params}`, { headers: authHeaders(token) })
  if (res.status === 404) throw Object.assign(new Error('no_family'), { isNoFamily: true })
  if (res.status === 503) throw new Error('cache_not_configured')
  if (!res.ok) throw new Error(`Server error: ${res.status}`)
  return res.json()
}

export async function fetchRecentSearches(limit = 12): Promise<RecentSearchesResponse> {
  const res = await fetch(`/api/recent?limit=${limit}`)
  if (!res.ok) throw new Error(`Server error: ${res.status}`)
  return res.json()
}
