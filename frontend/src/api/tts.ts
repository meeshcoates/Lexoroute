/**
 * Fetch TTS audio from the backend for a single text segment.
 *
 * Returns a Blob (audio/mpeg) ready to play via URL.createObjectURL().
 * Pass an AbortSignal to cancel in-flight requests when the user navigates.
 *
 * The optional ttsKey is the BYO provider key (X-TTS-Key header).
 * Today that maps to an OpenAI key; future providers (ElevenLabs, etc.)
 * will use the same header — the backend factory routes it accordingly.
 */
export async function fetchTTS(
  text: string,
  signal?: AbortSignal,
  accessToken?: string | null,
  ttsKey?: string | null,
): Promise<Blob> {
  const headers: Record<string, string> = { 'Content-Type': 'application/json' }
  if (accessToken) headers.Authorization = `Bearer ${accessToken}`
  if (ttsKey) headers['X-TTS-Key'] = ttsKey

  const res = await fetch('/api/tts', {
    method: 'POST',
    headers,
    body: JSON.stringify({ text }),
    signal,
  })

  if (!res.ok) {
    const detail = await res.json()
      .then((d) => typeof d.detail === 'string' ? d.detail : `TTS ${res.status}`)
      .catch(() => `TTS ${res.status}`)
    throw new Error(detail)
  }
  return res.blob()
}
