import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useAuth, useAccessToken } from '../auth/useAuth'
import {
  deleteStory,
  fetchMyProfile,
  fetchMyStories,
  fetchStoryOptions,
  updateStoryVisibility,
  updateMyProfile,
  type StoryListItem,
} from '../api/stories'

function BYOKeyField() {
  const { byo_key, setByoKey } = useAuth()
  const [draft, setDraft] = useState(() =>
    byo_key ?? (typeof window === 'undefined' ? '' : sessionStorage.getItem('byo_key') ?? ''),
  )
  const [rememberForTab, setRememberForTab] = useState(() =>
    typeof window !== 'undefined' && Boolean(sessionStorage.getItem('byo_key')),
  )

  function handleSave() {
    const key = draft.trim() || null
    setByoKey(key)
    if (key && rememberForTab) {
      sessionStorage.setItem('byo_key', key)
    } else {
      sessionStorage.removeItem('byo_key')
    }
  }

  function handleClear() {
    setDraft('')
    setByoKey(null)
    sessionStorage.removeItem('byo_key')
    setRememberForTab(false)
  }

  // Restore the auth store from sessionStorage on mount (page refresh within the tab).
  useEffect(() => {
    const stored = sessionStorage.getItem('byo_key')
    if (stored && !byo_key) {
      setByoKey(stored)
    }
  }, [byo_key, setByoKey])

  return (
    <div className="space-y-2">
      <label className="block text-sm font-medium" style={{ color: '#a0c8c0' }}>
        OpenAI API Key <span className="font-normal" style={{ color: '#4a6e69' }}>(power tier)</span>
      </label>
      <p className="text-xs" style={{ color: '#4a6e69' }}>
        Used only for your requests. Sent once per generation, never stored on our servers.{' '}
        <a
          href="https://github.com/Prhmma/Lexoroute"
          target="_blank"
          rel="noopener noreferrer"
          style={{ color: '#3baf95' }}
        >
          Verify in the source code.
        </a>
      </p>
      <div className="flex gap-2">
        <input
          type="password"
          placeholder="sk-…"
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          className="flex-1 px-3 py-2 rounded-lg text-sm outline-none"
          style={{ background: '#0d1211', border: '1px solid #2a3d39', color: '#f1ece2' }}
        />
        <button
          onClick={handleSave}
          className="px-4 py-2 rounded-lg text-sm font-medium transition-opacity hover:opacity-80"
          style={{ background: '#3baf95', color: '#0d1211' }}
        >
          {byo_key ? 'Update' : 'Save'}
        </button>
        {byo_key && (
          <button
            onClick={handleClear}
            className="px-3 py-2 rounded-lg text-sm transition-opacity hover:opacity-80"
            style={{ background: '#1e3530', color: '#e05050' }}
          >
            Clear
          </button>
        )}
      </div>
      <label className="flex items-center gap-2 text-xs" style={{ color: '#7a9e98' }}>
        <input
          type="checkbox"
          checked={rememberForTab}
          onChange={(e) => setRememberForTab(e.target.checked)}
          className="h-3.5 w-3.5"
        />
        Remember for this tab
      </label>
      {byo_key && (
        <p className="text-xs" style={{ color: '#3baf95' }}>
          Key active{rememberForTab ? ' (remembered for this tab)' : ' (in-memory only)'}.
        </p>
      )}
    </div>
  )
}

function StoryRow({
  story,
  token,
  onChanged,
}: {
  story: StoryListItem
  token: string
  onChanged: () => void
}) {
  const [confirming, setConfirming] = useState(false)
  const [visibilityError, setVisibilityError] = useState<string | null>(null)

  async function handleDelete() {
    if (!confirming) { setConfirming(true); return }
    await deleteStory(story.id, token)
    onChanged()
  }

  async function handleVisibilityToggle() {
    setVisibilityError(null)
    try {
      await updateStoryVisibility(story.id, token, !story.is_public)
      onChanged()
    } catch (err) {
      setVisibilityError(err instanceof Error ? err.message : 'Could not update story.')
    }
  }

  const isPowerStory = story.tier === 'byo'

  return (
    <div
      className="py-3 px-4 rounded-lg"
      style={{ background: '#131e1c', border: '1px solid #2a3d39' }}
    >
      <div className="flex items-center justify-between gap-4">
        <div className="min-w-0">
          <Link
            to={`/story/${story.id}`}
            className="font-medium text-sm truncate hover:underline"
            style={{ color: '#f1ece2' }}
          >
            {story.title ?? story.word}
          </Link>
          <div className="flex gap-2 mt-0.5 text-xs" style={{ color: '#4a6e69' }}>
            <span>{story.lang}</span>
            <span>·</span>
            <span
              style={{
                color:
                  story.moderation_status === 'approved'
                    ? '#3baf95'
                    : story.moderation_status === 'rejected' || story.moderation_status === 'flagged'
                      ? '#e05050'
                      : '#7a9e98',
              }}
            >
              {story.is_public ? 'public' : 'private'} · {story.moderation_status}
            </span>
          </div>
        </div>
        <div className="flex shrink-0 items-center gap-2">
          {isPowerStory && (
            <button
              onClick={handleVisibilityToggle}
              className="text-xs px-3 py-1.5 rounded-lg transition-opacity hover:opacity-80"
              title={story.is_public ? 'Make this story private' : 'Publish after moderation'}
              style={{ background: '#1e2e2c', color: '#3baf95', border: '1px solid #2a3d39' }}
            >
              {story.is_public ? 'Unpublish' : 'Publish'}
            </button>
          )}
          <button
            onClick={handleDelete}
            className="text-xs px-3 py-1.5 rounded-lg transition-opacity hover:opacity-80"
            style={{
              background: confirming ? '#3a1515' : '#1e2e2c',
              color: confirming ? '#e05050' : '#7a9e98',
              border: `1px solid ${confirming ? '#5a2020' : '#2a3d39'}`,
            }}
          >
            {confirming ? 'Confirm delete?' : 'Delete'}
          </button>
        </div>
      </div>
      {visibilityError && (
        <p className="mt-2 text-xs" style={{ color: '#e05050' }}>{visibilityError}</p>
      )}
    </div>
  )
}

export function UserPage() {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const { user, session, loading, signOut, byo_key } = useAuth()
  const token = useAccessToken()

  // Redirect to login if not authenticated.
  useEffect(() => {
    if (!session && !loading) navigate('/login')
  }, [session, loading, navigate])

  const { data: profile } = useQuery({
    queryKey: ['profile', user?.id],
    queryFn: () => fetchMyProfile(token!),
    enabled: !!token,
  })

  const { data: myStories, refetch: refetchStories } = useQuery({
    queryKey: ['my-stories', user?.id],
    queryFn: () => fetchMyStories(token!),
    enabled: !!token,
  })

  const { data: storyOptions } = useQuery({
    queryKey: ['story-options'],
    queryFn: fetchStoryOptions,
  })

  const updateProfile = useMutation({
    mutationFn: (data: { display_name?: string | null; pref_model?: string | null; pref_effort?: string | null }) =>
      updateMyProfile(token!, data),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['profile'] }),
  })

  function effortLabel(effort: string): string {
    switch (effort) {
      case 'none':
        return 'None (fastest)'
      case 'low':
        return 'Low (fast, cheap)'
      case 'medium':
        return 'Medium'
      case 'high':
        return 'High (thorough)'
      case 'xhigh':
        return 'Extra high'
      default:
        return effort
    }
  }

  const [displayName, setDisplayName] = useState('')
  const [prefModel, setPrefModel] = useState('')
  const [prefEffort, setPrefEffort] = useState('medium')
  const initialized = useRef(false)

  useEffect(() => {
    if (profile && !initialized.current) {
      initialized.current = true
      setDisplayName(profile.display_name ?? '')
      setPrefModel(profile.pref_model ?? '')
      setPrefEffort(profile.pref_effort ?? 'medium')
    }
  }, [profile])

  if (!user) return null

  return (
    <div
      className="min-h-screen overflow-auto"
      style={{ background: '#0d1211', color: '#f1ece2' }}
    >
      <div className="max-w-2xl mx-auto px-6 py-10 space-y-8">
        {/* Header */}
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-2xl font-semibold">My account</h1>
            <p className="mt-1 text-sm" style={{ color: '#7a9e98' }}>{user.email}</p>
          </div>
          <div className="flex gap-3">
            <Link
              to="/gallery"
              className="text-sm px-4 py-2 rounded-lg transition-opacity hover:opacity-80"
              style={{ background: '#131e1c', border: '1px solid #2a3d39', color: '#7a9e98' }}
            >
              Gallery
            </Link>
            <Link
              to="/"
              className="text-sm px-4 py-2 rounded-lg transition-opacity hover:opacity-80"
              style={{ background: '#131e1c', border: '1px solid #2a3d39', color: '#3baf95' }}
            >
              ← Map
            </Link>
            <button
              onClick={signOut}
              className="text-sm px-4 py-2 rounded-lg transition-opacity hover:opacity-80"
              style={{ background: '#1e2020', border: '1px solid #2a3d39', color: '#7a9e98' }}
            >
              Sign out
            </button>
          </div>
        </div>

        {/* Profile settings */}
        <section
          className="rounded-xl p-6 space-y-5"
          style={{ background: '#131e1c', border: '1px solid #2a3d39' }}
        >
          <h2 className="font-semibold" style={{ color: '#a0c8c0' }}>Profile</h2>

          <div className="space-y-2">
            <label className="block text-sm font-medium" style={{ color: '#a0c8c0' }}>
              Display name
            </label>
            <input
              type="text"
              value={displayName}
              onChange={(e) => setDisplayName(e.target.value)}
              placeholder="Anonymous"
              className="w-full px-3 py-2 rounded-lg text-sm outline-none"
              style={{ background: '#0d1211', border: '1px solid #2a3d39', color: '#f1ece2' }}
            />
          </div>

          <BYOKeyField />

          {/* Model + effort — only visible when BYO key is set */}
          {byo_key && (
            <>
              <div className="space-y-2">
                <label className="block text-sm font-medium" style={{ color: '#a0c8c0' }}>
                  Model
                </label>
                <select
                  value={prefModel}
                  onChange={(e) => setPrefModel(e.target.value)}
                  className="w-full px-3 py-2 rounded-lg text-sm outline-none"
                  style={{ background: '#0d1211', border: '1px solid #2a3d39', color: '#f1ece2' }}
                >
                  <option value="">Default</option>
                  {(storyOptions?.story_models ?? []).map((m) => (
                    <option key={m} value={m}>{m}</option>
                  ))}
                </select>
              </div>

              <div className="space-y-2">
                <label className="block text-sm font-medium" style={{ color: '#a0c8c0' }}>
                  Reasoning effort
                </label>
                <select
                  value={prefEffort}
                  onChange={(e) => setPrefEffort(e.target.value)}
                  className="w-full px-3 py-2 rounded-lg text-sm outline-none"
                  style={{ background: '#0d1211', border: '1px solid #2a3d39', color: '#f1ece2' }}
                >
                  {(storyOptions?.effort_levels ?? ['none', 'low', 'medium', 'high', 'xhigh']).map((effort) => (
                    <option key={effort} value={effort}>
                      {effortLabel(effort)}
                    </option>
                  ))}
                </select>
              </div>
            </>
          )}

          <button
            onClick={() =>
              updateProfile.mutate({
                display_name: displayName || null,
                pref_model: prefModel || null,
                pref_effort: prefEffort || null,
              })
            }
            disabled={updateProfile.isPending}
            className="px-5 py-2 rounded-lg text-sm font-medium transition-opacity hover:opacity-80 disabled:opacity-50"
            style={{ background: '#3baf95', color: '#0d1211' }}
          >
            {updateProfile.isPending ? 'Saving…' : 'Save settings'}
          </button>

          {updateProfile.isSuccess && (
            <p className="text-xs" style={{ color: '#3baf95' }}>Saved.</p>
          )}
        </section>

        {/* My stories */}
        <section className="space-y-4">
          <h2 className="font-semibold" style={{ color: '#a0c8c0' }}>My stories</h2>
          {!myStories || myStories.length === 0 ? (
            <p className="text-sm" style={{ color: '#4a6e69' }}>
              No stories yet. Generate one from the map!
            </p>
          ) : (
            <div className="space-y-2">
              {myStories.map((s) => (
                <StoryRow
                  key={s.id}
                  story={s}
                  token={token!}
                  onChanged={() => {
                    refetchStories()
                    queryClient.invalidateQueries({ queryKey: ['gallery'] })
                  }}
                />
              ))}
            </div>
          )}
        </section>
      </div>
    </div>
  )
}
