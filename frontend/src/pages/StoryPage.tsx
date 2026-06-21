import { useParams, Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { useAccessToken } from '../auth/useAuth'
import { fetchStory, type StoryOwner, type StoryPublic } from '../api/stories'
import { StoryPlayer, type StoryBeat } from '../components/StoryPlayer'
import { MarkdownText } from '../components/MarkdownText'

function isOwnerStory(s: StoryOwner | StoryPublic): s is StoryOwner {
  return 'owner_id' in s
}

export function StoryPage() {
  const { id } = useParams<{ id: string }>()
  const token = useAccessToken()

  const { data: story, isLoading, error } = useQuery({
    queryKey: ['story', id, !!token],
    queryFn: () => fetchStory(id!, token),
    enabled: !!id,
  })

  return (
    <div
      className="min-h-screen overflow-auto"
      style={{ background: '#0d1211', color: '#f1ece2' }}
    >
      <div className="max-w-3xl mx-auto px-6 py-10">
        <div className="flex items-center gap-4 mb-8">
          <Link
            to="/gallery"
            className="text-sm"
            style={{ color: '#3baf95' }}
          >
            ← Gallery
          </Link>
          <Link
            to="/"
            className="text-sm"
            style={{ color: '#7a9e98' }}
          >
            Map
          </Link>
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
              <div className="flex items-center gap-3 mb-2">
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

            {story.beats && story.beats.length > 0 && (
              <StoryPlayer beats={story.beats as StoryBeat[]} />
            )}

            {isOwnerStory(story) && (
              <div className="mt-6 pt-6" style={{ borderTop: '1px solid #2a3d39' }}>
                <div className="flex gap-4 text-xs" style={{ color: '#4a6e69' }}>
                  <span>Tier: {story.tier}</span>
                  {story.model && <span>Model: {story.model}</span>}
                  <span>
                    {story.is_public ? '🌍 Public' : '🔒 Private'} · {story.moderation_status}
                  </span>
                </div>
              </div>
            )}
          </>
        )}
      </div>
    </div>
  )
}
