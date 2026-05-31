import { useQuery } from '@tanstack/react-query'
import { fetchEtymology, type SourceId } from '../api/etymology'
import { DEFAULT_LANGUAGE, type LanguageCode } from '../languages'

export function useEtymology(
  word: string | null,
  lang: LanguageCode = DEFAULT_LANGUAGE,
  source: SourceId = 'combined',
) {
  return useQuery({
    queryKey: ['etymology', word, lang, source],
    queryFn: () => fetchEtymology(word!, lang, source),
    enabled: !!word,
    staleTime: 1000 * 60 * 60,
    retry: false,
  })
}
