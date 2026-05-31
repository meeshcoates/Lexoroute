import { useQuery } from '@tanstack/react-query'
import { fetchEtymologyFamily, type SourceId } from '../api/etymology'
import type { LanguageCode } from '../languages'
import type { FamilyResponse } from '../types/etymology'

export function useEtymologyFamily(
  word: string | null,
  lang: LanguageCode,
  source: SourceId,
  primaryLoaded: boolean,
) {
  return useQuery<FamilyResponse>({
    queryKey: ['etymology-family', word, lang, source],
    queryFn: () => fetchEtymologyFamily(word!, lang, source),
    enabled: primaryLoaded && !!word && source !== 'llm',
    refetchInterval: (query) =>
      query.state.data?.status === 'expanding' ? 3000 : false,
    retry: (failureCount, error) => {
      const isNoFamily = (error as { isNoFamily?: boolean }).isNoFamily
      return isNoFamily ? failureCount < 10 : failureCount < 2
    },
    retryDelay: (attemptIndex, error) =>
      (error as { isNoFamily?: boolean }).isNoFamily
        ? 1000
        : Math.min(1000 * 2 ** attemptIndex, 5000),
    staleTime: 0,
  })
}
