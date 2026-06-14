import { useQuery } from '@tanstack/react-query'
import { fetchEtymology, fetchEtymologyV2, fetchSenses, type SourceId } from '../api/etymology'
import { DEFAULT_LANGUAGE, type LanguageCode } from '../languages'

export function useEtymology(
  word: string | null,
  lang: LanguageCode = DEFAULT_LANGUAGE,
  source: SourceId = 'combined',
  enabled = true,
) {
  return useQuery({
    queryKey: ['etymology', word, lang, source],
    queryFn: () => fetchEtymology(word!, lang, source),
    enabled: enabled && !!word,
    staleTime: 1000 * 60 * 60,
    retry: false,
  })
}

export function useEtymologyV2(
  word: string | null,
  lang: LanguageCode = DEFAULT_LANGUAGE,
  source: Exclude<SourceId, 'llm'> = 'combined',
  enabled = true,
  sense: string | null = null,
) {
  return useQuery({
    queryKey: ['etymology-v2', word, lang, source, sense],
    queryFn: () => fetchEtymologyV2(word!, lang, source, sense),
    enabled: enabled && !!word,
    staleTime: 1000 * 60 * 60,
    retry: false,
  })
}

// Phase 4: sense candidates for the picker. Single fetch (no retry storm); an
// empty result simply means "no picker" (word absent from the Wiktextract index).
export function useSenses(
  word: string | null,
  lang: LanguageCode = DEFAULT_LANGUAGE,
  enabled = true,
) {
  return useQuery({
    queryKey: ['senses', word, lang],
    queryFn: () => fetchSenses(word!, lang),
    enabled: enabled && !!word,
    staleTime: 1000 * 60 * 60,
    retry: false,
  })
}
