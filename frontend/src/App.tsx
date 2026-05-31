import { useEffect, useState } from 'react'
import { QueryClient, QueryClientProvider, useQueryClient } from '@tanstack/react-query'
import { SearchBar } from './components/SearchBar'
import { EtymologyMap } from './components/EtymologyMap'
import { EtymologyPanel, type SheetMode } from './components/EtymologyPanel'
import { SourceSelector } from './components/SourceSelector'
import { ExpansionStatus } from './components/ExpansionStatus'
import { RecentSearches } from './components/RecentSearches'
import { useEtymology } from './hooks/useEtymology'
import { useEtymologyFamily } from './hooks/useEtymologyFamily'
import type { SourceId } from './api/etymology'
import { DEFAULT_LANGUAGE, type LanguageCode } from './languages'
import type { EtymologyNode } from './types/etymology'

const queryClient = new QueryClient()

function EtymologyApp() {
  const queryClient = useQueryClient()
  const [searchWord, setSearchWord] = useState<string | null>(null)
  const [language, setLanguage] = useState<LanguageCode>(DEFAULT_LANGUAGE)
  const [source, setSource] = useState<SourceId>('combined')
  const [sheetMode, setSheetMode] = useState<SheetMode>('collapsed')
  const { data, isLoading, error } = useEtymology(searchWord, language, source)
  const { data: familyData, isFetching: familyFetching } = useEtymologyFamily(
    searchWord, language, source, !!data,
  )
  const familyEntries = familyData?.entries ?? []
  const familyExpanding = familyData?.status === 'expanding'
  const isSearchingLangs = source !== 'llm' && !!data && (familyFetching || familyExpanding)

  // Surface a completed search in the live feed right away, rather than waiting
  // for the next poll.
  useEffect(() => {
    if (data) queryClient.invalidateQueries({ queryKey: ['recent-searches'] })
  }, [data, queryClient])

  function handleSearch(word: string) {
    setSheetMode('collapsed')
    setSearchWord(word)
  }

  function handleHome() {
    setSheetMode('collapsed')
    setSearchWord(null)
  }

  function handleRecentSelect(word: string, lang: LanguageCode, src: SourceId) {
    // Re-run with the source the word was originally explored under so the
    // cached result is reused. ('llm' is filtered out server-side.)
    setLanguage(lang)
    if (src !== 'llm') setSource(src)
    handleSearch(word)
  }

  return (
    <div className="flex flex-col h-dvh bg-[#0D1211]">
      {/* Header */}
      <header className="shrink-0 px-3 sm:px-4 py-2.5 sm:py-3 border-b border-[#30403A] bg-[#121A18]/85 backdrop-blur z-10">
        <div className="max-w-2xl mx-auto flex flex-col gap-2">
          <div className="flex flex-col sm:flex-row sm:items-baseline sm:justify-between gap-2">
            <div className="flex items-baseline gap-3 min-w-0">
              <button
                type="button"
                onClick={handleHome}
                title="Back to recent searches"
                className="text-lg sm:text-xl font-semibold text-[#F1ECE2] tracking-tight shrink-0
                  hover:text-[#3BAF95] transition-colors cursor-pointer"
              >
                Etymology Map
              </button>
              <span className="hidden sm:inline text-[#78867D] text-sm truncate">trace a word through history</span>
            </div>
            <SourceSelector value={source} onChange={setSource} />
          </div>
          <SearchBar
            onSearch={handleSearch}
            language={language}
            onLanguageChange={setLanguage}
            loading={isLoading}
          />
        </div>
      </header>

      {/* AI warning */}
      {source === 'llm' && (
        <div className="shrink-0 px-3 sm:px-4 py-1.5 text-xs border-b border-[#3D2E5A]/70 bg-[#1E1530] text-[#A98FD8] flex items-center gap-1.5">
          <span className="opacity-70">⚠</span>
          AI-generated — etymology may be inaccurate or fabricated. Verify with primary sources.
        </div>
      )}

      {/* Status bar */}
      {(error || data) && (
        <div className="shrink-0 px-3 sm:px-4 py-1.5 text-xs sm:text-sm border-b border-[#30403A]/70 bg-[#121A18]">
          {error && (
            <p className="text-[#D06F61]">{(error as Error).message}</p>
          )}
          {data && (
            <div>
              <p className="text-[#B9C2B8] leading-snug">
                <span className="text-[#F1ECE2] font-medium">{data.word}</span>
                {' — '}
                {data.node_count} form{data.node_count !== 1 ? 's' : ''} across{' '}
                {countLanguages(data.root)} language{countLanguages(data.root) !== 1 ? 's' : ''}
                <span className="hidden sm:inline"> · rooted in </span>
                <span className="sm:hidden"> · root </span>
                <span className="text-[#D0A06B]">{data.root.language}</span>
              </p>
              {data.story && (
                <p className="hidden sm:block text-[#78867D] text-xs mt-0.5 italic">{data.story}</p>
              )}
            </div>
          )}
        </div>
      )}

      {/* Language expansion progress */}
      <ExpansionStatus
        source={source}
        hasData={!!data}
        isSearching={isSearchingLangs}
        familyEntries={familyEntries}
      />

      {/* Map area */}
      <div className="flex-1 min-h-0 relative">
        <div className="absolute inset-0">
          <EtymologyMap
            root={data?.root ?? null}
            primaryLanguage={language}
            familyEntries={familyEntries}
            familyExpanding={familyExpanding}
            panelMode={data ? sheetMode : null}
          />
          <EmptyState loading={isLoading} searched={!!searchWord} />
        </div>
        <RecentSearches key={data ? 'result' : 'home'} onSelect={handleRecentSelect} hasResult={!!data} />
        {data && (
          <EtymologyPanel
            root={data.root}
            mode={sheetMode}
            onModeChange={setSheetMode}
          />
        )}
      </div>
    </div>
  )
}

function EmptyState({ loading, searched }: { loading: boolean; searched: boolean }) {
  if (loading) {
    return (
      <div className="absolute inset-0 flex items-center justify-center text-[#B9C2B8] pointer-events-none">
        <div className="text-center">
          <div className="w-8 h-8 border-2 border-[#3BAF95] border-t-transparent rounded-full animate-spin mx-auto mb-3" />
          <p>Querying sources…</p>
          <p className="text-xs mt-1 text-[#78867D]">This can take 5–15 seconds</p>
        </div>
      </div>
    )
  }
  if (searched) return null
  return (
    <div className="absolute inset-0 flex items-center justify-center text-[#78867D] pointer-events-none select-none">
      <p className="text-lg">Search for a word to trace its etymology</p>
    </div>
  )
}

function countLanguages(node: EtymologyNode): number {
  const langs = new Set<string>()
  function walk(n: EtymologyNode) {
    langs.add(n.language_qid)
    n.children.forEach(walk)
  }
  walk(node)
  return langs.size
}

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <EtymologyApp />
    </QueryClientProvider>
  )
}
