import { useEffect, useRef, useMemo, useState, type ReactNode } from 'react'
import { BrowserRouter, Link, Navigate, Route, Routes, useNavigate, useSearchParams } from 'react-router-dom'
import { QueryClient, QueryClientProvider, useMutation, useQueryClient } from '@tanstack/react-query'
import { SearchBar } from './components/SearchBar'
import { EtymologyMap, SourceControl } from './components/EtymologyMap'
import { EtymologyPanel, type SheetMode } from './components/EtymologyPanel'
import { ExpansionStatus } from './components/ExpansionStatus'
import { RecentSearches } from './components/RecentSearches'
import { SensePicker } from './components/SensePicker'
import { toSenseGroups } from './components/senseGroups'
import { useEtymologyV2, useSenses } from './hooks/useEtymology'
import { useEtymologyFamily } from './hooks/useEtymologyFamily'
import { COGNATE_FAMILY_ENABLED } from './features'
import type { SourceId } from './api/etymology'
import { DEFAULT_LANGUAGE, type LanguageCode } from './languages'
import type { EtymologyNode, EtymologyResponse, GraphNode, GraphResponse } from './types/etymology'
import { useAccessToken, useAuth, useAuthInit } from './auth/useAuth'
import { generateStory } from './api/stories'
import { LoginPanel } from './components/auth/LoginPanel'
import { Gallery } from './pages/Gallery'
import { UserPage } from './pages/UserPage'
import { StoryPage } from './pages/StoryPage'
import { Landing } from './pages/Landing'

const queryClient = new QueryClient()

function RoutedPage({ children }: { children: ReactNode }) {
  return (
    <div className="fixed inset-0 overflow-y-auto bg-[#0D1211]">
      {children}
    </div>
  )
}

function RouteLoading() {
  return (
    <RoutedPage>
      <div className="min-h-dvh flex items-center justify-center text-[#B9C2B8]">
        <div className="w-8 h-8 border-2 border-[#3BAF95] border-t-transparent rounded-full animate-spin" />
      </div>
    </RoutedPage>
  )
}

function RequireAuth({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth()
  if (loading) return <RouteLoading />
  if (!user) return <Navigate to="/login" replace />
  return <>{children}</>
}

function AuthNav() {
  const { user, signOut } = useAuth()
  const [open, setOpen] = useState(false)
  const menuRef = useRef<HTMLDivElement>(null)

  // Close dropdown on outside click
  useEffect(() => {
    if (!open) return
    function handle(e: MouseEvent) {
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) setOpen(false)
    }
    document.addEventListener('mousedown', handle)
    return () => document.removeEventListener('mousedown', handle)
  }, [open])

  if (!user) {
    return (
      <nav className="flex items-center gap-2 shrink-0">
        <Link
          to="/gallery"
          className="min-h-8 px-3 py-1.5 rounded-lg text-xs font-medium border transition-colors
            bg-[#1D2925] border-[#30403A] text-[#B9C2B8] hover:text-[#F1ECE2]"
        >
          Gallery
        </Link>
        <Link
          to="/login"
          className="min-h-8 px-3 py-1.5 rounded-lg text-xs font-medium border transition-colors
            bg-[#3BAF95] border-[#3BAF95] text-[#07110F] hover:brightness-110"
        >
          Sign in
        </Link>
      </nav>
    )
  }

  // Derive initials from email for avatar
  const initials = (user.email ?? '?').slice(0, 2).toUpperCase()

  return (
    <nav className="flex items-center gap-2 shrink-0">
      <Link
        to="/gallery"
        className="min-h-8 px-3 py-1.5 rounded-lg text-xs font-medium border transition-colors
          bg-[#1D2925] border-[#30403A] text-[#B9C2B8] hover:text-[#F1ECE2]"
      >
        Gallery
      </Link>

      {/* Avatar button → dropdown */}
      <div ref={menuRef} className="relative">
        <button
          type="button"
          onClick={() => setOpen(o => !o)}
          title={user.email ?? 'Account'}
          aria-haspopup="true"
          aria-expanded={open}
          className="w-8 h-8 rounded-full flex items-center justify-center text-xs font-semibold
            transition-colors select-none"
          style={{
            background: open ? '#1e4a40' : '#142521',
            border: `1px solid ${open ? '#3BAF95' : '#2F6F63'}`,
            color: '#3BAF95',
          }}
        >
          {initials}
        </button>

        {open && (
          <div
            className="absolute right-0 mt-1.5 w-48 rounded-xl py-1.5 z-50"
            style={{ background: '#131e1c', border: '1px solid #2a3d39', boxShadow: '0 8px 24px rgba(0,0,0,0.55)' }}
          >
            {/* Email label */}
            <div className="px-3.5 py-2 text-xs truncate" style={{ color: '#4a6e69', borderBottom: '1px solid #1e2e2a' }}>
              {user.email}
            </div>
            <Link
              to="/me"
              onClick={() => setOpen(false)}
              className="flex items-center gap-2.5 px-3.5 py-2 text-sm transition-colors hover:bg-[#1a2c27]"
              style={{ color: '#c8e0da' }}
            >
              <svg width="14" height="14" viewBox="0 0 14 14" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round">
                <circle cx="7" cy="4.5" r="2.5" />
                <path d="M2 12c0-2.761 2.239-5 5-5s5 2.239 5 5" />
              </svg>
              Account
            </Link>
            <button
              type="button"
              onClick={() => { setOpen(false); void signOut() }}
              className="w-full flex items-center gap-2.5 px-3.5 py-2 text-sm transition-colors hover:bg-[#1a2c27]"
              style={{ color: '#78867D' }}
            >
              <svg width="14" height="14" viewBox="0 0 14 14" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round">
                <path d="M5 2H2.5A1.5 1.5 0 0 0 1 3.5v7A1.5 1.5 0 0 0 2.5 12H5" />
                <path d="M9 10l3-3-3-3M12 7H5" />
              </svg>
              Sign out
            </button>
          </div>
        )}
      </div>
    </nav>
  )
}

function EtymologyApp() {
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const [searchParams, setSearchParams] = useSearchParams()
  const { user } = useAuth()
  const token = useAccessToken()
  const byoKey = useAuth((s) => s.byo_key)
  const [searchWord, setSearchWord] = useState<string | null>(() => searchParams.get('word')?.trim() || null)
  const [language, setLanguage] = useState<LanguageCode>(DEFAULT_LANGUAGE)
  const [source, setSource] = useState<SourceId>('combined')
  const [sheetMode, setSheetMode] = useState<SheetMode>('collapsed')
  // Which etymology of a homograph to trace (null = source default, #1).
  const [senseId, setSenseId] = useState<string | null>(null)
  const graphQuery = useEtymologyV2(searchWord, language, source, true, senseId)
  const sensesQuery = useSenses(searchWord, language)
  const senseGroups = useMemo(
    () => toSenseGroups(sensesQuery.data?.senses ?? []),
    [sensesQuery.data],
  )
  const activeSense = senseId ?? senseGroups[0]?.group ?? ''
  const graphData = graphQuery.data
  const graphAsTree = useMemo(() => graphToEtymologyResponse(graphData), [graphData])
  const data = graphAsTree
  const isLoading = graphQuery.isLoading
  const error = graphQuery.error
  const { data: familyData, isFetching: familyFetching } = useEtymologyFamily(
    searchWord, language, source, !!data,
  )
  const familyEntries = familyData?.entries ?? []
  const familyExpanding = familyData?.status === 'expanding'
  const isSearchingLangs = !!data && (familyFetching || familyExpanding)
  const resultLanguageCount = graphData ? countGraphLanguages(graphData) : 0
  const resultRootLanguage = graphData ? graphRootLanguage(graphData) : undefined

  const [storyElapsed, setStoryElapsed] = useState(0)
  const storyTimerRef = useRef<ReturnType<typeof setInterval> | null>(null)

  const storyMutation = useMutation({
    mutationFn: (word: string) => generateStory(
      { word, lang: language, source, sense: senseId },
      token!,
      byoKey,
    ),
    onMutate: () => {
      setStoryElapsed(0)
      storyTimerRef.current = setInterval(() => setStoryElapsed(s => s + 1), 1000)
    },
    onSettled: () => {
      if (storyTimerRef.current) clearInterval(storyTimerRef.current)
    },
    onSuccess: (story) => navigate(`/story/${story.id}`),
  })

  useEffect(() => () => { if (storyTimerRef.current) clearInterval(storyTimerRef.current) }, [])

  function handleGenerateStory() {
    if (!searchWord) return
    if (!user) {
      localStorage.setItem('lx_post_login', `/app?word=${encodeURIComponent(searchWord)}`)
      navigate('/login')
      return
    }
    storyMutation.mutate(searchWord)
  }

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

  // The initial ?word= (e.g. arriving from the landing page) seeds searchWord
  // above; strip it from the URL once so a refresh doesn't re-pin it.
  useEffect(() => {
    if (!searchParams.has('word')) return
    searchParams.delete('word')
    setSearchParams(searchParams, { replace: true })
  }, [searchParams, setSearchParams])

  function handleHome() {
    setSheetMode('collapsed')
    setSearchWord(null)
  }

  function handleRecentSelect(word: string, lang: LanguageCode, src: SourceId) {
    setLanguage(lang)
    setSource(src)
    handleSearch(word)
  }

  return (
    <div className="flex flex-col h-dvh bg-[#0D1211]">
      {/* Header */}
      <header className="shrink-0 px-3 sm:px-4 py-2.5 sm:py-3 border-b border-[#30403A] bg-[#121A18]/85 backdrop-blur z-10">
        <div className="max-w-2xl mx-auto flex flex-col gap-2">
          {/* Row 1: title + AuthNav always side-by-side */}
          <div className="flex items-center justify-between gap-3 min-w-0">
            <div className="flex items-baseline gap-3 min-w-0">
              <button
                type="button"
                onClick={handleHome}
                title="Back to recent searches"
                className="text-lg sm:text-xl font-semibold text-[#F1ECE2] tracking-tight shrink-0
                  hover:text-[#3BAF95] transition-colors cursor-pointer"
              >
                Lexoroute
              </button>
              <span className="hidden sm:inline text-[#78867D] text-sm truncate">trace a word through history</span>
            </div>
            <AuthNav />
          </div>
          <SearchBar
            onSearch={handleSearch}
            language={language}
            onLanguageChange={setLanguage}
            loading={isLoading}
          />
        </div>
      </header>

      {/* Status bar */}
      {(error || data || storyMutation.error) && (
        <div className="shrink-0 px-3 sm:px-4 py-1.5 text-xs sm:text-sm border-b border-[#30403A]/70 bg-[#121A18]">
          {error && (
            <p className="text-[#D06F61]">{(error as Error).message}</p>
          )}
          {storyMutation.error && (
            <p className="text-[#D06F61]">{(storyMutation.error as Error).message}</p>
          )}
          {data && (
            <div className="flex items-start justify-between gap-3">
              <div className="min-w-0">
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
                <SensePicker groups={senseGroups} selected={activeSense} onSelect={setSenseId} />
              </div>
              <button
                onClick={handleGenerateStory}
                disabled={storyMutation.isPending}
                className="shrink-0 min-h-8 flex items-center gap-1 px-3 py-1.5 rounded-lg text-xs font-medium border
                  transition-colors disabled:opacity-50 disabled:cursor-not-allowed
                  bg-[#1D1830] border-[#3D2E5A] text-[#A98FD8]
                  hover:bg-[#251D40] hover:border-[#7C5CBF] enabled:hover:text-[#C8B0F0]"
              >
                <span className="text-[11px] leading-none">{storyMutation.isPending ? '…' : '✦'}</span>
                <span className="hidden sm:inline">{storyMutation.isPending ? `Generating… ${storyElapsed}s` : 'Generate Story'}</span>
                <span className="sm:hidden">{storyMutation.isPending ? `${storyElapsed}s` : 'Story'}</span>
              </button>
            </div>
          )}
        </div>
      )}

      {/* Language expansion progress */}
      {COGNATE_FAMILY_ENABLED && (
        <ExpansionStatus
          hasData={!!data}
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
            graphData={graphData}
          />
          <EmptyState loading={isLoading} searched={!!searchWord} />
        </div>
        <div className="absolute top-3 left-3 z-[15] flex items-center gap-1.5">
          <RecentSearches key={data ? 'result' : 'home'} onSelect={handleRecentSelect} hasResult={!!data} />
          <SourceControl source={source} onChange={setSource} />
        </div>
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


function LoginRoute() {
  const { user, loading } = useAuth()
  if (loading) return <RouteLoading />
  if (user) return <Navigate to="/app" replace />
  return (
    <RoutedPage>
      <LoginPanel />
    </RoutedPage>
  )
}

function LandingRoute() {
  const { user, loading } = useAuth()
  if (loading) return <RouteLoading />
  if (user) return <Navigate to="/app" replace />
  return (
    <RoutedPage>
      <Landing />
    </RoutedPage>
  )
}

function PostLoginRedirect() {
  const { user } = useAuth()
  const navigate = useNavigate()

  useEffect(() => {
    if (!user) return
    const dest = localStorage.getItem('lx_post_login')
    if (!dest) return
    localStorage.removeItem('lx_post_login')
    navigate(dest, { replace: true })
  }, [user, navigate])

  return null
}

function RouterContent() {
  useAuthInit()
  return (
    <>
      <PostLoginRedirect />
      <Routes>
        <Route path="/" element={<LandingRoute />} />
        <Route path="/app" element={<EtymologyApp />} />
        <Route path="/login" element={<LoginRoute />} />
        <Route
          path="/me"
          element={
            <RequireAuth>
              <RoutedPage>
                <UserPage />
              </RoutedPage>
            </RequireAuth>
          }
        />
        <Route
          path="/gallery"
          element={
            <RoutedPage>
              <Gallery />
            </RoutedPage>
          }
        />
        <Route
          path="/story/:id"
          element={
            <RoutedPage>
              <StoryPage />
            </RoutedPage>
          }
        />
        <Route path="*" element={<Navigate to="/app" replace />} />
      </Routes>
    </>
  )
}

function AppRoutes() {
  return (
    <BrowserRouter>
      <RouterContent />
    </BrowserRouter>
  )
}

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <AppRoutes />
    </QueryClientProvider>
  )
}
