import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { fetchGallery, fetchMyStoriesForGallery, starStory, unstarStory, type StoryOwner, type StoryPublic } from '../api/stories'
import { useAccessToken, useAuth } from '../auth/useAuth'

type GalleryItem =
  | { kind: 'public'; story: StoryPublic }
  | { kind: 'mine'; story: StoryOwner }

function statusBadge(story: StoryOwner) {
  if (story.is_public && story.moderation_status === 'approved') return null
  if (story.moderation_status === 'pending') {
    return { label: 'Pending review', bg: '#2a2010', color: '#b8922a', border: '#4a3a18' }
  }
  if (story.moderation_status === 'flagged' || story.moderation_status === 'rejected') {
    return { label: 'Flagged', bg: '#2a1010', color: '#d06060', border: '#4a2020' }
  }
  return { label: 'Private', bg: '#18202a', color: '#6090b8', border: '#253550' }
}

function StarButton({
  storyId,
  count,
  starred,
  token,
}: {
  storyId: string
  count: number
  starred: boolean
  token: string | null
}) {
  const queryClient = useQueryClient()
  const [optimisticStarred, setOptimisticStarred] = useState(starred)
  const [optimisticCount, setOptimisticCount] = useState(count)
  const [prevServer, setPrevServer] = useState({ starred, count })

  if (prevServer.starred !== starred || prevServer.count !== count) {
    setPrevServer({ starred, count })
    setOptimisticStarred(starred)
    setOptimisticCount(count)
  }

  const mutation = useMutation({
    mutationFn: () =>
      optimisticStarred ? unstarStory(storyId, token!) : starStory(storyId, token!),
    onMutate: () => {
      const nextStarred = !optimisticStarred
      setOptimisticStarred(nextStarred)
      setOptimisticCount((c) => c + (nextStarred ? 1 : -1))
    },
    onError: () => {
      setOptimisticStarred(optimisticStarred)
      setOptimisticCount(count)
    },
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: ['gallery'], exact: false })
      queryClient.invalidateQueries({ queryKey: ['gallery-mine'], exact: false })
      queryClient.invalidateQueries({ queryKey: ['story'], exact: false })
    },
  })

  return (
    <button
      type="button"
      onClick={(e) => {
        e.preventDefault()
        if (!token) return
        mutation.mutate()
      }}
      disabled={mutation.isPending}
      className="flex items-center gap-1 text-xs transition-opacity hover:opacity-80 disabled:opacity-40"
      style={optimisticStarred ? { color: '#a08a50' } : { color: '#4a6e69' }}
      title={token ? (optimisticStarred ? 'Remove star' : 'Star this story') : 'Sign in to star'}
    >
      <svg width="11" height="11" viewBox="0 0 12 12" fill={optimisticStarred ? 'currentColor' : 'none'} stroke="currentColor" strokeWidth="1.2">
        <path d="M6 1l1.39 2.82L10.5 4.27l-2.25 2.19.53 3.1L6 8.1l-2.78 1.46.53-3.1L1.5 4.27l3.11-.45z" />
      </svg>
      {optimisticCount > 0 ? optimisticCount : ''}
    </button>
  )
}

function StoryCard({ item, showOwnerBadge, token }: { item: GalleryItem; showOwnerBadge: boolean; token: string | null }) {
  const story = item.story
  const badge = item.kind === 'mine' ? statusBadge(item.story as StoryOwner) : null
  const isPrivate = item.kind === 'mine' && !(item.story as StoryOwner).is_public
  const isPublicApproved = item.kind === 'public' || (
    (item.story as StoryOwner).is_public && (item.story as StoryOwner).moderation_status === 'approved'
  )

  return (
    <Link
      to={`/story/${story.id}`}
      className="block rounded-xl p-5 transition-colors"
      style={{
        background: isPrivate ? '#0f1a1c' : '#131e1c',
        border: `1px solid ${isPrivate ? '#1e3040' : '#2a3d39'}`,
        opacity: isPrivate ? 0.9 : 1,
      }}
    >
      <div className="flex items-start justify-between gap-3 mb-2">
        <h3 className="font-semibold text-base leading-snug" style={{ color: '#f1ece2' }}>
          {story.title ?? story.word}
        </h3>
        <div className="flex items-center gap-1.5 shrink-0">
          {badge && (
            <span
              className="text-xs px-2 py-0.5 rounded-full"
              style={{ background: badge.bg, color: badge.color, border: `1px solid ${badge.border}` }}
            >
              {badge.label}
            </span>
          )}
          {showOwnerBadge && item.kind === 'mine' && !badge && (
            <span
              className="text-xs px-2 py-0.5 rounded-full"
              style={{ background: '#0f2420', color: '#3baf95', border: '1px solid #1e4038' }}
            >
              Mine
            </span>
          )}
          <span
            className="text-xs px-2 py-0.5 rounded-full"
            style={{ background: '#1e3530', color: '#3baf95' }}
          >
            {story.lang}
          </span>
        </div>
      </div>
      {story.prose && (
        <p className="text-sm line-clamp-3 leading-relaxed" style={{ color: '#7a9e98' }}>
          {story.prose.slice(0, 200)}{story.prose.length > 200 ? '…' : ''}
        </p>
      )}
      <div className="mt-3 flex items-center justify-between gap-2">
        <div className="flex items-center gap-3">
          <p className="text-xs" style={{ color: '#4a6e69' }}>
            {new Date(story.created_at).toLocaleDateString()}
          </p>
          <Link
            to={`/app?word=${encodeURIComponent(story.word)}`}
            onClick={e => e.stopPropagation()}
            className="text-xs transition-colors hover:opacity-100"
            style={{ color: '#3d5049' }}
          >
            Trace →
          </Link>
        </div>
        {isPublicApproved && (
          <StarButton
            storyId={story.id}
            count={story.star_count}
            starred={story.user_has_starred}
            token={token}
          />
        )}
      </div>
    </Link>
  )
}

export function Gallery() {
  const token = useAccessToken()
  const { user } = useAuth()
  const [filter, setFilter] = useState<'all' | 'mine' | 'others'>('all')
  const [sortBy, setSortBy] = useState<'newest' | 'stars'>('newest')

  const publicQuery = useQuery({
    queryKey: ['gallery', sortBy, !!token],
    queryFn: () => fetchGallery(20, 0, sortBy, token),
  })

  const mineQuery = useQuery({
    queryKey: ['gallery-mine', !!token],
    queryFn: () => fetchMyStoriesForGallery(token!),
    enabled: !!token,
  })

  const isLoading = publicQuery.isLoading || (!!token && mineQuery.isLoading)
  const error = publicQuery.error || mineQuery.error

  const items: GalleryItem[] = (() => {
    const myIds = new Set((mineQuery.data ?? []).map(s => s.id))
    const mine: GalleryItem[] = (mineQuery.data ?? []).map(s => ({ kind: 'mine', story: s }))
    const others: GalleryItem[] = (publicQuery.data ?? [])
      .filter(s => !myIds.has(s.id))
      .map(s => ({ kind: 'public', story: s }))
    const all = [...mine, ...others]

    if (filter === 'mine') return mine
    if (filter === 'others') return others
    return all
  })()

  const myUnpublishedCount = (mineQuery.data ?? []).filter(s => !s.is_public).length

  return (
    <div className="min-h-screen overflow-auto" style={{ background: '#0d1211', color: '#f1ece2' }}>
      <div className="max-w-4xl mx-auto px-6 py-10">
        <div className="flex items-start justify-between gap-4 mb-6">
          <div>
            <h1 className="text-2xl font-semibold">Etymology Stories</h1>
            <p className="mt-1 text-sm" style={{ color: '#7a9e98' }}>
              AI-assisted narrations grounded in cited sources
            </p>
          </div>
          <div className="flex gap-2 shrink-0">
            {user && (
              <Link
                to="/me"
                className="text-sm px-4 py-2 rounded-lg transition-opacity hover:opacity-80"
                style={{ background: '#131e1c', border: '1px solid #2a3d39', color: '#7a9e98' }}
              >
                Account
              </Link>
            )}
            <Link
              to="/"
              className="text-sm px-4 py-2 rounded-lg transition-opacity hover:opacity-80"
              style={{ background: '#131e1c', border: '1px solid #2a3d39', color: '#3baf95' }}
            >
              ← Explore map
            </Link>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2 mb-6">
          <div className="flex gap-0.5 p-0.5 rounded-lg" style={{ background: '#1a2825', border: '1px solid #2a3d39' }}>
            {([
              ['newest', 'Newest'],
              ['stars', '★ Stars'],
            ] as const).map(([val, label]) => (
              <button
                key={val}
                type="button"
                onClick={() => setSortBy(val)}
                className="px-3 py-1.5 rounded-md text-xs font-medium transition-colors"
                style={
                  sortBy === val
                    ? { background: '#a08a50', color: '#07110F' }
                    : { color: '#78867D' }
                }
              >
                {label}
              </button>
            ))}
          </div>

          {user && (
            <>
              <div className="flex gap-0.5 p-0.5 rounded-lg" style={{ background: '#1a2825', border: '1px solid #2a3d39' }}>
                {([
                  ['all', 'All stories'],
                  ['mine', 'Mine'],
                  ['others', 'Others'],
                ] as const).map(([val, label]) => (
                  <button
                    key={val}
                    type="button"
                    onClick={() => setFilter(val)}
                    className="px-3 py-1.5 rounded-md text-xs font-medium transition-colors"
                    style={
                      filter === val
                        ? { background: '#3baf95', color: '#07110F' }
                        : { color: '#78867D' }
                    }
                  >
                    {label}
                  </button>
                ))}
              </div>
              {myUnpublishedCount > 0 && (
                <span className="text-xs" style={{ color: '#6090b8' }}>
                  {myUnpublishedCount} unpublished
                </span>
              )}
            </>
          )}
        </div>

        {isLoading && (
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            {Array.from({ length: 6 }).map((_, i) => (
              <div key={i} className="h-36 rounded-xl animate-pulse" style={{ background: '#131e1c' }} />
            ))}
          </div>
        )}

        {error && !isLoading && (
          <div className="p-4 rounded-lg text-sm" style={{ background: '#2a1515', color: '#e05050' }}>
            Failed to load gallery.
          </div>
        )}

        {!isLoading && !error && items.length === 0 && (
          <div className="text-center py-20" style={{ color: '#4a6e69' }}>
            <p className="text-lg">
              {filter === 'mine' ? "You haven't generated any stories yet." : 'No stories yet.'}
            </p>
            <p className="mt-2 text-sm">
              {filter === 'mine' ? 'Generate one from the map.' : 'Sign in and generate the first one!'}
            </p>
          </div>
        )}

        {!isLoading && !error && items.length > 0 && (
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            {items.map((item) => (
              <StoryCard
                key={item.story.id}
                item={item}
                showOwnerBadge={filter === 'all'}
                token={token}
              />
            ))}
          </div>
        )}
      </div>
    </div>
  )
}
