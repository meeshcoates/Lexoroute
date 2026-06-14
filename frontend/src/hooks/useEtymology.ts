import { useQuery } from '@tanstack/react-query'
import { fetchEtymology, fetchEtymologyV2, type SourceId } from '../api/etymology'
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
) {
  return useQuery({
    queryKey: ['etymology-v2', word, lang, source],
    queryFn: () => fetchEtymologyV2(word!, lang, source),
    enabled: enabled && !!word,
    staleTime: 1000 * 60 * 60,
    retry: false,
  })
}
