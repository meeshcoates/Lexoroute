import { useQuery } from '@tanstack/react-query'
import { fetchEtymologyFamily, type SourceId } from '../api/etymology'
import type { FamilyResponse } from '../types/etymology'

export function useEtymologyFamily(
  word: string | null,
  lang: string,
  source: SourceId,
  primaryLoaded: boolean,
) {
  return useQuery<FamilyResponse>({
    queryKey: ['etymology-family', word, lang, source],
    queryFn: () => fetchEtymologyFamily(word!, lang, source),
    enabled: primaryLoaded && !!word && source !== 'llm',
    refetchInterval: (query) =>
      query.state.data?.status === 'expanding' ? 3000 : false,
    retry: (failureCount, error) =>
      !(error as { isNoFamily?: boolean }).isNoFamily && failureCount < 2,
    staleTime: 0,
  })
}
