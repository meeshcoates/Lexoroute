import { useState, useEffect, useRef } from 'react'
import { useParams, Link } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useAccessToken, useAuth } from '../auth/useAuth'
import { createComic, fetchStory, starStory, unstarStory, type ComicBook, type StoryOwner, type StoryPublic } from '../api/stories'
import { StoryPlayer, type StoryBeat } from '../components/StoryPlayer'
import { MarkdownText } from '../components/MarkdownText'

function GenerationProgress({ label, elapsed }: { label: string; elapsed: number }) {
  return (
    <div className="flex items-center gap-3 py-3 px-4 rounded-xl text-sm" style={{ background: '#111a18', border: '1px solid #263a35', color: '#6f918a' }}>
      <div className="w-4 h-4 border-2 border-[#3BAF95] border-t-transparent rounded-full animate-spin shrink-0" />
      <span>{label}</span>
      <span className="ml-auto tabular-nums text-xs" style={{ color: '#3d5049' }}>{elapsed}s</span>
    </div>
  )
}

function isOwnerStory(s: StoryOwner | StoryPublic): s is StoryOwner {
  return 'owner_id' in s
}

export function StoryPage() {
  const { id } = useParams<{ id: string }>()
  const token = useAccessToken()
  const byoKey = useAuth((s) => s.byo_key)
  const [comicStyle, setComicStyle] = useState<'illuminated' | 'noir' | 'woodcut' | 'ligne_claire'>('illuminated')
  const [panelCount, setPanelCount] = useState(4)
  const [comic, setComic] = useState<ComicBook | null>(null)
  const [comicElapsed, setComicElapsed] = useState(0)
  const comicTimerRef = useRef<ReturnType<typeof setInterval> | null>(null)
  const queryClient = useQueryClient()

  const { data: story, isLoading, error } = useQuery({
    queryKey: ['story', id, !!token],
    queryFn: () => fetchStory(id!, token),
    enabled: !!id,
  })

  const comicMutation = useMutation({
    mutationFn: () => createComic(id!, { style: comicStyle, panel_count: panelCount }, token!, byoKey!),
    onMutate: () => {
      setComicElapsed(0)
      comicTimerRef.current = setInterval(() => setComicElapsed(s => s + 1), 1000)
    },
    onSettled: () => {
      if (comicTimerRef.current) clearInterval(comicTimerRef.current)
    },
    onSuccess: setComic,
  })

  useEffect(() => () => { if (comicTimerRef.current) clearInterval(comicTimerRef.current) }, [])

  const isPublicApproved = story && 'is_public' in story
    ? (story as StoryOwner).is_public && (story as StoryOwner).moderation_status === 'approved'
    : !!story

  const starMutation = useMutation({
    mutationFn: async () => {
      if (!token || !story) return
      if (story.user_has_starred) {
        await unstarStory(story.id, token)
      } else {
        await starStory(story.id, token)
      }
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['story', id] })
      queryClient.invalidateQueries({ queryKey: ['gallery'] })
    },
  })

  return (
    <div
      className="min-h-screen overflow-auto"
      style={{ background: '#0d1211', color: '#f1ece2' }}
    >
      <div className="max-w-3xl mx-auto px-6 py-10">
        <div className="flex items-center justify-between mb-8">
          <div className="flex items-center gap-4">
            <Link to="/gallery" className="text-sm" style={{ color: '#3baf95' }}>
              ← Gallery
            </Link>
            {story && (
              <Link
                to={`/app?word=${encodeURIComponent(story.word)}`}
                className="text-sm px-3 py-1.5 rounded-lg transition-colors"
                style={{ background: '#1D2925', border: '1px solid #30403A', color: '#B9C2B8' }}
              >
                Trace "{story.word}"
              </Link>
            )}
          </div>
          {token && (
            <Link to="/me" className="text-sm" style={{ color: '#7a9e98' }}>
              Account
            </Link>
          )}
        </div>

        {isLoading && (
          <div className="space-y-4">
            <div className="h-8 w-48 rounded animate-pulse" style={{ background: '#131e1c' }} />
            <div className="h-4 w-full rounded animate-pulse" style={{ background: '#131e1c' }} />
            <div className="h-4 w-3/4 rounded animate-pulse" style={{ background: '#131e1c' }} />
          </div>
        )}

        {error && (
          <div className="p-4 rounded-lg text-sm" style={{ background: '#2a1515', color: '#e05050' }}>
            Story not found or not available.
          </div>
        )}

        {story && (
          <>
            <div className="mb-6">
              <div className="flex items-center justify-between gap-3 mb-2">
                <div className="flex items-center gap-3">
                  <span
                    className="text-xs px-2 py-0.5 rounded-full"
                    style={{ background: '#1e3530', color: '#3baf95' }}
                  >
                    {story.lang}
                  </span>
                  <span className="text-xs" style={{ color: '#4a6e69' }}>
                    {story.source} · AI-assisted narration, grounded in cited sources
                  </span>
                </div>
                {token && isPublicApproved && (
                  <button
                    type="button"
                    onClick={() => starMutation.mutate()}
                    disabled={starMutation.isPending}
                    className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium transition-opacity hover:opacity-80 disabled:opacity-50 shrink-0"
                    style={
                      story.user_has_starred
                        ? { background: '#a08a50', color: '#07110F', border: '1px solid #a08a50' }
                        : { background: 'transparent', color: '#a08a50', border: '1px solid #4a3a20' }
                    }
                    title={story.user_has_starred ? 'Remove star' : 'Star this story'}
                  >
                    <svg width="11" height="11" viewBox="0 0 12 12" fill={story.user_has_starred ? 'currentColor' : 'none'} stroke="currentColor" strokeWidth="1.2">
                      <path d="M6 1l1.39 2.82L10.5 4.27l-2.25 2.19.53 3.1L6 8.1l-2.78 1.46.53-3.1L1.5 4.27l3.11-.45z" />
                    </svg>
                    {story.star_count > 0 ? story.star_count : (story.user_has_starred ? 'Starred' : 'Star')}
                  </button>
                )}
              </div>
              <h1 className="text-3xl font-semibold">{story.title ?? story.word}</h1>
            </div>

            {story.prose && (
              <div
                className="rounded-xl p-6 mb-6 text-sm"
                style={{ background: '#131e1c', border: '1px solid #2a3d39', color: '#c8e0da' }}
              >
                <MarkdownText text={story.prose} />
              </div>
            )}

            {isOwnerStory(story) && (
              <div className="mb-6 space-y-4">
                <div className="flex gap-4 text-xs" style={{ color: '#4a6e69' }}>
                  <span>Tier: {story.tier}</span>
                  {story.model && <span>Model: {story.model}</span>}
                  <span>
                    {story.is_public ? '🌍 Public' : '🔒 Private'} · {story.moderation_status}
                  </span>
                </div>
                <section
                  className="rounded-xl p-4"
                  style={{ background: '#111a18', border: '1px solid #263a35' }}
                >
                  <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
                    <div>
                      <h2 className="text-base font-semibold">Comic book</h2>
                      <p className="mt-1 text-xs leading-relaxed" style={{ color: '#6f918a' }}>
                        Private visual interpretation grounded in this story's cited beats.
                      </p>
                    </div>
                    <div className="flex flex-wrap gap-2">
                      <select
                        value={comicStyle}
                        onChange={(e) => setComicStyle(e.target.value as typeof comicStyle)}
                        className="px-3 py-2 rounded-lg text-sm outline-none"
                        style={{ background: '#0d1211', border: '1px solid #2a3d39', color: '#f1ece2' }}
                      >
                        <option value="illuminated">Illuminated</option>
                        <option value="noir">Noir</option>
                        <option value="woodcut">Woodcut</option>
                        <option value="ligne_claire">Ligne claire</option>
                      </select>
                      <select
                        value={panelCount}
                        onChange={(e) => setPanelCount(Number(e.target.value))}
                        className="px-3 py-2 rounded-lg text-sm outline-none"
                        style={{ background: '#0d1211', border: '1px solid #2a3d39', color: '#f1ece2' }}
                      >
                        <option value={2}>2 panels</option>
                        <option value={3}>3 panels</option>
                        <option value={4}>4 panels</option>
                      </select>
                      <button
                        type="button"
                        disabled={!token || !byoKey || comicMutation.isPending}
                        onClick={() => comicMutation.mutate()}
                        className="px-4 py-2 rounded-lg text-sm font-medium transition-opacity hover:opacity-85 disabled:opacity-40"
                        style={{ background: '#d7c39a', color: '#0d1211' }}
                        title={!byoKey ? 'Add a BYO key on the account page' : undefined}
                      >
                        {comicMutation.isPending ? 'Generating…' : comic ? 'Regenerate' : 'Create comic'}
                      </button>
                    </div>
                  </div>
                  {comicMutation.isPending && (
                    <div className="mt-4">
                      <GenerationProgress label="Generating comic panels… this takes 30–60 seconds" elapsed={comicElapsed} />
                    </div>
                  )}
                  {!byoKey && !comicMutation.isPending && (
                    <p className="mt-3 text-xs" style={{ color: '#8d6f51' }}>
                      Add a power-user key on the{' '}
                      <Link to="/me" style={{ color: '#a08a50', textDecoration: 'underline' }}>
                        account page
                      </Link>{' '}
                      to generate private comics.
                    </p>
                  )}
                  {comicMutation.error && (
                    <p className="mt-3 text-xs" style={{ color: '#d06f61' }}>
                      {(comicMutation.error as Error).message}
                    </p>
                  )}
                </section>
                {comic && <ComicReader comic={comic} storyTitle={story.title ?? story.word} />}
              </div>
            )}

            {story.beats && story.beats.length > 0 && (
              <StoryPlayer beats={story.beats as StoryBeat[]} />
            )}
          </>
        )}
      </div>
    </div>
  )
}

function exportComicPdf(comic: ComicBook, storyTitle: string) {
  const panelHtml = comic.panels.map((panel, i) => `
    <div class="panel">
      ${panel.image_data_url
        ? `<img src="${panel.image_data_url}" alt="Panel ${i + 1}" />`
        : `<div class="panel-placeholder"></div>`}
      <div class="panel-body">
        <div class="panel-num">Panel ${i + 1}</div>
        <p class="caption">${panel.caption ?? ''}</p>
        ${panel.citation_refs.length > 0 ? `<div class="refs">${
          panel.citation_refs.map(r =>
            `<p>${[r.lemma, r.language, r.relation].filter(Boolean).join(' · ')}${r.citation ? ` — ${r.citation}` : ''}</p>`
          ).join('')
        }</div>` : ''}
      </div>
    </div>
  `).join('')

  const html = `<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>${storyTitle} — Comic</title>
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body { font-family: Georgia, serif; background: #fff; color: #1a1a1a; padding: 2rem; }
  h1 { font-size: 1.5rem; margin-bottom: 0.25rem; }
  .meta { font-size: 0.75rem; color: #666; margin-bottom: 2rem; }
  .grid { display: grid; grid-template-columns: repeat(2, 1fr); gap: 1.5rem; }
  .panel { border: 1px solid #ccc; border-radius: 8px; overflow: hidden; break-inside: avoid; }
  .panel img { width: 100%; aspect-ratio: 1; object-fit: cover; display: block; }
  .panel-placeholder { width: 100%; aspect-ratio: 1; background: #eee; }
  .panel-body { padding: 0.75rem; }
  .panel-num { font-size: 0.65rem; text-transform: uppercase; letter-spacing: 0.08em; color: #999; margin-bottom: 0.35rem; }
  .caption { font-size: 0.85rem; line-height: 1.5; margin-bottom: 0.5rem; }
  .refs { font-size: 0.7rem; color: #888; line-height: 1.5; border-top: 1px solid #eee; padding-top: 0.4rem; }
  @media print {
    body { padding: 1rem; }
    .no-print { display: none; }
  }
</style>
</head>
<body>
  <h1>${storyTitle}</h1>
  <p class="meta">${comic.style ?? ''} · ${comic.model_image ?? ''}</p>
  <div class="grid">${panelHtml}</div>
  <script>window.onload = () => window.print()</script>
</body>
</html>`

  const blob = new Blob([html], { type: 'text/html' })
  const url = URL.createObjectURL(blob)
  const win = window.open(url, '_blank')
  if (win) win.onunload = () => URL.revokeObjectURL(url)
}

function ComicReader({ comic, storyTitle }: { comic: ComicBook; storyTitle: string }) {
  return (
    <section className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3 text-xs" style={{ color: '#6f918a' }}>
          <span>{comic.status}</span>
          <span>{comic.style}</span>
          <span>{comic.model_image}</span>
        </div>
        <button
          type="button"
          onClick={() => exportComicPdf(comic, storyTitle)}
          className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium transition-opacity hover:opacity-80"
          style={{ background: '#1e2e2a', border: '1px solid #2a3d39', color: '#c8e0da' }}
        >
          <svg width="12" height="12" viewBox="0 0 12 12" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round">
            <path d="M6 1v7M3 5l3 3 3-3M1 9v1.5A1.5 1.5 0 0 0 2.5 12h7A1.5 1.5 0 0 0 11 10.5V9" />
          </svg>
          Export PDF
        </button>
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        {comic.panels.map((panel, index) => (
          <article
            key={panel.panel_id}
            className="overflow-hidden rounded-xl"
            style={{ background: '#101815', border: '1px solid #263a35' }}
          >
            {panel.image_data_url ? (
              <img
                src={panel.image_data_url}
                alt={panel.caption}
                className="aspect-square w-full object-cover"
              />
            ) : (
              <div className="aspect-square w-full" style={{ background: '#0a1512' }} />
            )}
            <div className="space-y-3 p-4">
              <div className="text-xs uppercase" style={{ color: '#d7c39a' }}>
                Panel {index + 1}
              </div>
              <p className="text-sm leading-relaxed" style={{ color: '#c8e0da' }}>
                {panel.caption}
              </p>
              {panel.citation_refs.length > 0 && (
                <div className="space-y-1 text-xs" style={{ color: '#6f918a' }}>
                  {panel.citation_refs.map((ref) => (
                    <p key={ref.step_id}>
                      {[ref.lemma, ref.language, ref.relation].filter(Boolean).join(' · ')}
                      {ref.citation ? ` - ${ref.citation}` : ''}
                    </p>
                  ))}
                </div>
              )}
            </div>
          </article>
        ))}
      </div>
    </section>
  )
}
