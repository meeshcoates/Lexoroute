import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { fetchGallery, type StoryPublic } from '../api/stories'

function StoryCard({ story }: { story: StoryPublic }) {
  return (
    <Link
      to={`/story/${story.id}`}
      className="block rounded-xl p-5 transition-colors hover:border-opacity-60"
      style={{ background: '#131e1c', border: '1px solid #2a3d39' }}
    >
      <div className="flex items-start justify-between gap-4 mb-2">
        <h3 className="font-semibold text-base" style={{ color: '#f1ece2' }}>
          {story.title ?? story.word}
        </h3>
        <span
          className="text-xs px-2 py-0.5 rounded-full shrink-0"
          style={{ background: '#1e3530', color: '#3baf95' }}
        >
          {story.lang}
        </span>
      </div>
      {story.prose && (
        <p
          className="text-sm line-clamp-3 leading-relaxed"
          style={{ color: '#7a9e98' }}
        >
          {story.prose.slice(0, 200)}{story.prose.length > 200 ? '…' : ''}
        </p>
      )}
      <p className="mt-3 text-xs" style={{ color: '#4a6e69' }}>
        {new Date(story.created_at).toLocaleDateString()}
      </p>
    </Link>
  )
}

export function Gallery() {
  const { data, isLoading, error } = useQuery({
    queryKey: ['gallery'],
    queryFn: () => fetchGallery(),
  })

  return (
    <div
      className="min-h-screen overflow-auto"
      style={{ background: '#0d1211', color: '#f1ece2' }}
    >
      <div className="max-w-4xl mx-auto px-6 py-10">
        <div className="flex items-center justify-between mb-8">
          <div>
            <h1 className="text-2xl font-semibold">Etymology Stories</h1>
            <p className="mt-1 text-sm" style={{ color: '#7a9e98' }}>
              AI-assisted narrations grounded in cited sources
            </p>
          </div>
          <Link
            to="/"
            className="text-sm px-4 py-2 rounded-lg transition-opacity hover:opacity-80"
            style={{ background: '#131e1c', border: '1px solid #2a3d39', color: '#3baf95' }}
          >
            ← Explore map
          </Link>
        </div>

        {isLoading && (
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            {Array.from({ length: 6 }).map((_, i) => (
              <div
                key={i}
                className="h-36 rounded-xl animate-pulse"
                style={{ background: '#131e1c' }}
              />
            ))}
          </div>
        )}

        {error && (
          <div
            className="p-4 rounded-lg text-sm"
            style={{ background: '#2a1515', color: '#e05050' }}
          >
            Failed to load gallery.
          </div>
        )}

        {data && data.length === 0 && (
          <div className="text-center py-20" style={{ color: '#4a6e69' }}>
            <p className="text-lg">No stories yet.</p>
            <p className="mt-2 text-sm">Sign in and generate the first one!</p>
          </div>
        )}

        {data && data.length > 0 && (
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            {data.map((story) => (
              <StoryCard key={story.id} story={story} />
            ))}
          </div>
        )}
      </div>
    </div>
  )
}
