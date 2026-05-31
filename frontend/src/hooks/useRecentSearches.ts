import { useQuery } from '@tanstack/react-query'
import { fetchRecentSearches } from '../api/etymology'
import type { RecentSearchesResponse } from '../types/etymology'

// Polls the shared feed so words other people look up appear live, without a
// manual refresh. Keeps refetching while the tab is in the background too, so
// returning to the tab shows a current list.
export function useRecentSearches(limit = 12) {
  return useQuery<RecentSearchesResponse>({
    queryKey: ['recent-searches', limit],
    queryFn: () => fetchRecentSearches(limit),
    refetchInterval: 12_000,
    refetchIntervalInBackground: true,
    staleTime: 8_000,
  })
}
