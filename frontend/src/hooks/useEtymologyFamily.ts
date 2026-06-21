import { useQuery } from '@tanstack/react-query'
import { fetchEtymologyFamily, type SourceId } from '../api/etymology'
import { useAccessToken } from '../auth/useAuth'
import { COGNATE_FAMILY_ENABLED } from '../features'
import type { LanguageCode } from '../languages'
import type { FamilyResponse } from '../types/etymology'

export function useEtymologyFamily(
  word: string | null,
  lang: LanguageCode,
  source: SourceId,
  primaryLoaded: boolean,
) {
  const token = useAccessToken()
  return useQuery<FamilyResponse>({
    queryKey: ['etymology-family', word, lang, source, Boolean(token)],
    queryFn: () => fetchEtymologyFamily(word!, lang, source, token),
    // Cognate Family is disabled until Phase 4 (roadmap 2b/4). While off, never
    // issue the request — the endpoint deliberately 404s, so fetching would just
    // retry-storm a known-empty result.
    enabled: COGNATE_FAMILY_ENABLED && primaryLoaded && !!word,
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
