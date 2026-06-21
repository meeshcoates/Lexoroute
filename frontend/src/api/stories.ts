export interface StoryPublic {
  id: string
  word: string
  lang: string
  source: string
  title: string | null
  beats: unknown[] | null
  prose: string | null
  created_at: string
}

export interface StoryOwner extends StoryPublic {
  owner_id: string
  tier: string
  model: string | null
  sense: string | null
  is_public: boolean
  moderation_status: string
  updated_at: string
}

export interface StoryListItem {
  id: string
  word: string
  lang: string
  source: string
  tier: string
  title: string | null
  is_public: boolean
  moderation_status: string
  created_at: string
}

function authHeaders(token: string | null, byoKey?: string | null): HeadersInit {
  const h: Record<string, string> = {}
  if (token) h['Authorization'] = `Bearer ${token}`
  if (byoKey) h['X-OpenAI-Key'] = byoKey
  return h
}

export interface StoryCreateRequest {
  word: string
  lang: string
  source: string
  sense?: string | null
  tone_note?: string | null
  publish?: boolean
}

export async function generateStory(
  body: StoryCreateRequest,
  token: string,
  byoKey?: string | null,
): Promise<StoryOwner> {
  const res = await fetch('/api/stories', {
    method: 'POST',
    headers: { ...authHeaders(token, byoKey), 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (res.status === 404) throw new Error(`No etymology found for "${body.word}"`)
  if (res.status === 408) throw new Error('Etymology source timed out')
  if (res.status === 422) {
    const detail = await res.json().then((d) => d.detail).catch(() => 'Validation error')
    throw new Error(typeof detail === 'string' ? detail : 'Validation error')
  }
  if (res.status === 429) {
    const detail = await res.json().then((d) => d.detail).catch(() => 'Daily limit reached')
    throw new Error(typeof detail === 'string' ? detail : 'Daily limit reached')
  }
  if (!res.ok) throw new Error(`Story generation failed: ${res.status}`)
  return res.json()
}

export async function fetchGallery(
  limit = 20,
  offset = 0,
): Promise<StoryPublic[]> {
  const params = new URLSearchParams({ limit: String(limit), offset: String(offset) })
  const res = await fetch(`/api/gallery?${params}`)
  if (!res.ok) throw new Error(`Gallery error: ${res.status}`)
  return res.json()
}

export async function fetchMyStories(
  token: string,
  limit = 20,
  offset = 0,
): Promise<StoryListItem[]> {
  const params = new URLSearchParams({ limit: String(limit), offset: String(offset) })
  const res = await fetch(`/api/stories/me?${params}`, { headers: authHeaders(token) })
  if (!res.ok) throw new Error(`Stories error: ${res.status}`)
  return res.json()
}

export async function fetchStory(
  id: string,
  token: string | null,
): Promise<StoryOwner | StoryPublic> {
  const res = await fetch(`/api/stories/${id}`, { headers: authHeaders(token) })
  if (res.status === 404) throw new Error('Story not found')
  if (!res.ok) throw new Error(`Story error: ${res.status}`)
  return res.json()
}

export async function deleteStory(id: string, token: string): Promise<void> {
  const res = await fetch(`/api/stories/${id}`, {
    method: 'DELETE',
    headers: authHeaders(token),
  })
  if (!res.ok) throw new Error(`Delete error: ${res.status}`)
}

export async function updateStoryVisibility(
  id: string,
  token: string,
  isPublic: boolean,
): Promise<StoryOwner> {
  const res = await fetch(`/api/stories/${id}`, {
    method: 'PATCH',
    headers: { ...authHeaders(token), 'Content-Type': 'application/json' },
    body: JSON.stringify({ is_public: isPublic }),
  })
  if (res.status === 400 || res.status === 409 || res.status === 422) {
    const detail = await res.json().then((d) => d.detail).catch(() => 'Story update failed')
    throw new Error(typeof detail === 'string' ? detail : 'Story update failed')
  }
  if (!res.ok) throw new Error(`Story update error: ${res.status}`)
  return res.json()
}

export interface StoryOptionsResponse {
  story_model_free: string
  story_models: string[]
  effort_levels: string[]
}

export async function fetchStoryOptions(): Promise<StoryOptionsResponse> {
  const res = await fetch('/api/story-options')
  if (!res.ok) throw new Error(`Story options error: ${res.status}`)
  return res.json()
}

export interface ProfileResponse {
  user_id: string
  display_name: string | null
  pref_model: string | null
  pref_effort: string | null
  created_at: string
}

export async function fetchMyProfile(token: string): Promise<ProfileResponse> {
  const res = await fetch('/api/profile/me', { headers: authHeaders(token) })
  if (!res.ok) throw new Error(`Profile error: ${res.status}`)
  return res.json()
}

export async function updateMyProfile(
  token: string,
  data: { display_name?: string | null; pref_model?: string | null; pref_effort?: string | null },
): Promise<ProfileResponse> {
  const res = await fetch('/api/profile/me', {
    method: 'PATCH',
    headers: { ...authHeaders(token), 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  })
  if (!res.ok) throw new Error(`Profile update error: ${res.status}`)
  return res.json()
}
