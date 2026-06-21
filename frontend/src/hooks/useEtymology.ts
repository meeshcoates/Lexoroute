import { useQuery } from '@tanstack/react-query'
import { fetchEtymology, fetchEtymologyV2, fetchSenses, type SourceId } from '../api/etymology'
import { useAccessToken } from '../auth/useAuth'
import { DEFAULT_LANGUAGE, type LanguageCode } from '../languages'

export function useEtymology(
  word: string | null,
  lang: LanguageCode = DEFAULT_LANGUAGE,
  source: SourceId = 'combined',
  enabled = true,
) {
  const token = useAccessToken()
  return useQuery({
    queryKey: ['etymology', word, lang, source, Boolean(token)],
    queryFn: () => fetchEtymology(word!, lang, source, token),
    enabled: enabled && !!word,
    staleTime: 1000 * 60 * 60,
    retry: false,
  })
}

export function useEtymologyV2(
  word: string | null,
  lang: LanguageCode = DEFAULT_LANGUAGE,
  source: SourceId = 'combined',
  enabled = true,
  sense: string | null = null,
) {
  const token = useAccessToken()
  return useQuery({
    queryKey: ['etymology-v2', word, lang, source, sense, Boolean(token)],
    queryFn: () => fetchEtymologyV2(word!, lang, source, sense, token),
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
  const token = useAccessToken()
  return useQuery({
    queryKey: ['senses', word, lang, Boolean(token)],
    queryFn: () => fetchSenses(word!, lang, token),
    enabled: enabled && !!word,
    staleTime: 1000 * 60 * 60,
    retry: false,
  })
}
