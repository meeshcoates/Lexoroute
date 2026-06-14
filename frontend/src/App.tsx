import { useEffect, useMemo, useState } from 'react'
import { QueryClient, QueryClientProvider, useQueryClient } from '@tanstack/react-query'
import { SearchBar } from './components/SearchBar'
import { EtymologyMap } from './components/EtymologyMap'
import { EtymologyPanel, type SheetMode } from './components/EtymologyPanel'
import { SourceSelector } from './components/SourceSelector'
import { ExpansionStatus } from './components/ExpansionStatus'
import { RecentSearches } from './components/RecentSearches'
import { SensePicker } from './components/SensePicker'
import { toSenseGroups } from './components/senseGroups'
import { useEtymology, useEtymologyV2, useSenses } from './hooks/useEtymology'
import { useEtymologyFamily } from './hooks/useEtymologyFamily'
import { COGNATE_FAMILY_ENABLED } from './features'
import type { SourceId } from './api/etymology'
import { DEFAULT_LANGUAGE, type LanguageCode } from './languages'
import type { EtymologyNode, EtymologyResponse, GraphNode, GraphResponse } from './types/etymology'

const queryClient = new QueryClient()

function EtymologyApp() {
  const queryClient = useQueryClient()
  const [searchWord, setSearchWord] = useState<string | null>(null)
  const [language, setLanguage] = useState<LanguageCode>(DEFAULT_LANGUAGE)
  const [source, setSource] = useState<SourceId>('combined')
  const [sheetMode, setSheetMode] = useState<SheetMode>('collapsed')
  // Phase 4: which etymology of a homograph to trace (null = source default, #1).
  const [senseId, setSenseId] = useState<string | null>(null)
  const useGraphMode = source !== 'llm'
  const sourceV2: Exclude<SourceId, 'llm'> = source === 'llm' ? 'combined' : source
  const legacyQuery = useEtymology(searchWord, language, source, !useGraphMode)
  const graphQuery = useEtymologyV2(
    useGraphMode ? searchWord : null,
    language,
    sourceV2,
    useGraphMode,
    senseId,
  )
  const sensesQuery = useSenses(useGraphMode ? searchWord : null, language, useGraphMode)
  const senseGroups = useMemo(
    () => toSenseGroups(sensesQuery.data?.senses ?? []),
    [sensesQuery.data],
  )
  const activeSense = senseId ?? senseGroups[0]?.group ?? ''
  const graphData = graphQuery.data
  const graphAsTree = useMemo(() => graphToEtymologyResponse(graphData), [graphData])
  const data = useGraphMode ? graphAsTree : legacyQuery.data
  const isLoading = useGraphMode ? graphQuery.isLoading : legacyQuery.isLoading
  const error = useGraphMode ? graphQuery.error : legacyQuery.error
  const { data: familyData, isFetching: familyFetching } = useEtymologyFamily(
    searchWord, language, source, source !== 'llm' && !!data,
  )
  const familyEntries = familyData?.entries ?? []
  const familyExpanding = familyData?.status === 'expanding'
  const isSearchingLangs = source !== 'llm' && !!data && (familyFetching || familyExpanding)
  const resultLanguageCount = useGraphMode && graphData
    ? countGraphLanguages(graphData)
    : data
      ? countLanguages(data.root)
      : 0
  const resultRootLanguage = useGraphMode && graphData
    ? graphRootLanguage(graphData)
    : data?.root.language

  // Surface a completed search in the live feed right away, rather than waiting
  // for the next poll.
  useEffect(() => {
    if (data) queryClient.invalidateQueries({ queryKey: ['recent-searches'] })
  }, [data, queryClient])

  function handleSearch(word: string) {
    setSheetMode('collapsed')
    setSenseId(null)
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
                {resultLanguageCount} language{resultLanguageCount !== 1 ? 's' : ''}
                <span className="hidden sm:inline"> · rooted in </span>
                <span className="sm:hidden"> · root </span>
                <span className="text-[#D0A06B]">{resultRootLanguage}</span>
              </p>
              {data.story && (
                <p className="hidden sm:block text-[#78867D] text-xs mt-0.5 italic">{data.story}</p>
              )}
              {useGraphMode && (
                <SensePicker groups={senseGroups} selected={activeSense} onSelect={setSenseId} />
              )}
            </div>
          )}
        </div>
      )}

      {/* Language expansion progress — Cognate Family is disabled until Phase 4 */}
      {COGNATE_FAMILY_ENABLED && (
        <ExpansionStatus
          source={source}
          hasData={source !== 'llm' && !!data}
          isSearching={isSearchingLangs}
          familyEntries={familyEntries}
        />
      )}

      {/* Map area */}
      <div className="flex-1 min-h-0 relative">
        <div className="absolute inset-0">
          <EtymologyMap
            root={data?.root ?? null}
            primaryLanguage={language}
            familyEntries={familyEntries}
            familyExpanding={familyExpanding}
            panelMode={data ? sheetMode : null}
            graphData={useGraphMode ? graphData : undefined}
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

function graphNodeToEtymologyNode(node: GraphNode): EtymologyNode {
  return {
    id: node.id,
    lemma: node.lemma,
    language: node.language,
    language_qid: node.language_qid ?? node.lang_code ?? node.language,
    coordinates: node.coordinates,
    era: node.era,
    source: node.source,
    children: [],
    ipa: node.ipa,
    transliteration: node.transliteration,
    gloss: node.gloss,
  }
}

function graphToEtymologyResponse(graph: GraphResponse | undefined): EtymologyResponse | undefined {
  if (!graph || graph.nodes.length === 0) return undefined

  const nodeById = new Map(graph.nodes.map(node => [node.id, node]))
  const childrenByParent = new Map<string, string[]>()
  for (const edge of graph.edges) {
    const children = childrenByParent.get(edge.target_id) ?? []
    children.push(edge.source_id)
    childrenByParent.set(edge.target_id, children)
  }

  function sortNodeIds(ids: string[]) {
    return [...ids].sort((a, b) => {
      const na = nodeById.get(a)
      const nb = nodeById.get(b)
      const eraA = na?.era ?? Number.POSITIVE_INFINITY
      const eraB = nb?.era ?? Number.POSITIVE_INFINITY
      if (eraA !== eraB) return eraA - eraB
      return (na?.lemma ?? '').localeCompare(nb?.lemma ?? '')
    })
  }

  function attach(nodeId: string, path: Set<string>): EtymologyNode | null {
    const graphNode = nodeById.get(nodeId)
    if (!graphNode) return null
    const node = graphNodeToEtymologyNode(graphNode)
    const nextPath = new Set(path)
    nextPath.add(nodeId)
    node.children = sortNodeIds(childrenByParent.get(nodeId) ?? [])
      .filter(childId => !nextPath.has(childId))
      .map(childId => attach(childId, nextPath))
      .filter((child): child is EtymologyNode => child !== null)
    return node
  }

  const rootId = graph.root_ids[0] ?? graph.nodes[0].id
  const root = attach(rootId, new Set())
  if (!root) return undefined

  return {
    word: graph.word,
    root,
    node_count: graph.node_count,
  }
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

function countGraphLanguages(graph: GraphResponse): number {
  const langs = new Set(
    graph.nodes.map(node => node.language_qid ?? node.lang_code ?? node.language),
  )
  return langs.size
}

function graphRootLanguage(graph: GraphResponse): string {
  const nodeById = new Map(graph.nodes.map(node => [node.id, node]))
  const roots = graph.root_ids
    .map(id => nodeById.get(id)?.language)
    .filter((language): language is string => !!language)

  if (roots.length === 0) return graph.nodes[0]?.language ?? ''
  if (roots.length === 1) return roots[0]
  return `${roots[0]} + ${roots.length - 1} more`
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
