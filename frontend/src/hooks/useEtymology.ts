import { useQuery } from '@tanstack/react-query'
import { fetchEtymology, type SourceId } from '../api/etymology'

export function useEtymology(word: string | null, source: SourceId = 'combined') {
  return useQuery({
    queryKey: ['etymology', word, source],
    queryFn: () => fetchEtymology(word!, 'en', source),
    enabled: !!word,
    staleTime: 1000 * 60 * 60,
    retry: false,
  })
}
