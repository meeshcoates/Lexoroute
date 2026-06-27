import { useState, useEffect, useMemo, useRef, useCallback } from 'react'
import DeckGL from '@deck.gl/react'
import { MapView, FlyToInterpolator } from '@deck.gl/core'
import { ScatterplotLayer, PathLayer } from '@deck.gl/layers'
import type { MapViewState } from '@deck.gl/core'
import { Map } from 'react-map-gl/maplibre'
import { greatCirclePath, positionOnPath } from '../lib/geo'
import { eraLabel } from './formatting'
import { fetchTTS } from '../api/tts'
import { useAccessToken, useAuth } from '../auth/useAuth'
import { MarkdownText } from './MarkdownText'

const MAP_STYLE = 'https://basemaps.cartocdn.com/gl/dark-matter-gl-style/style.json'

const FLY_MS = 1600
// Fallback display duration when TTS is unavailable (no audio to drive timing)
const CAPTION_FALLBACK_MS = 4500
// Pause after audio ends before advancing to next beat
const POST_AUDIO_PAUSE_MS = 600

export interface StoryBeat {
  step_id?: string
  node_id?: string
  parent_id?: string | null
  relation?: string | null
  citation?: string | null
  text?: string | null        // display prose (1–2 sentences)
  narration?: string | null   // audio-optimized narration (1 sentence, spoken-word style)
  audio_url?: string | null   // pre-generated audio for gallery stories (Supabase Storage)
  lemma?: string | null
  language?: string | null
  coordinates?: [number, number] | null  // [lat, lng]
  era?: number | null
  gloss?: string | null
  ipa?: string | null
}

interface Props {
  beats: StoryBeat[]
  mapHeight?: number
}

// Coordinates are stored [lat, lng]; deck.gl needs [lng, lat]
function beatPos(beat: StoryBeat): [number, number] | null {
  if (!beat.coordinates) return null
  const [lat, lng] = beat.coordinates
  return [lng, lat]
}

const INITIAL_VIEW: MapViewState = { longitude: 20, latitude: 20, zoom: 1.5, bearing: 0, pitch: 0 }

export function StoryPlayer({ beats, mapHeight = 340 }: Props) {
  const accessToken = useAccessToken()
  const byoKey = useAuth((s) => s.byo_key)
  const [currentIdx, setCurrentIdx] = useState(0)
  const [isPlaying, setIsPlaying] = useState(false)
  const [captionVisible, setCaptionVisible] = useState(true)
  const [viewState, setViewState] = useState<MapViewState>(INITIAL_VIEW)
  const [dotPosition, setDotPosition] = useState<[number, number] | null>(null)
  const [audioError, setAudioError] = useState<string | null>(null)
  const [isAudioLoading, setIsAudioLoading] = useState(false)
  const [isFullscreen, setIsFullscreen] = useState(false)
  const playerRef = useRef<HTMLDivElement>(null)

  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null)
  const dotAnimRef = useRef<number | null>(null)
  const prevPosRef = useRef<[number, number] | null>(null)
  const audioRef = useRef<HTMLAudioElement | null>(null)
  const ttsAbortRef = useRef<AbortController | null>(null)
  const playbackRunRef = useRef(0)
  const mapView = useMemo(() => new MapView({ repeat: true }), [])

  const total = beats.length
  const currentBeat = beats[currentIdx]

  // Sync React state when the user exits fullscreen via Esc key
  useEffect(() => {
    function onFsChange() {
      setIsFullscreen(!!document.fullscreenElement)
    }
    document.addEventListener('fullscreenchange', onFsChange)
    return () => document.removeEventListener('fullscreenchange', onFsChange)
  }, [])

  function toggleFullscreen() {
    if (!playerRef.current) return
    if (!document.fullscreenElement) {
      void playerRef.current.requestFullscreen()
    } else {
      void document.exitFullscreen()
    }
  }

  const stopAudio = useCallback(() => {
    playbackRunRef.current += 1
    ttsAbortRef.current?.abort()
    ttsAbortRef.current = null
    if (audioRef.current) {
      audioRef.current.oncanplay = null
      audioRef.current.onended = null
      audioRef.current.onerror = null
      audioRef.current.pause()
      if (audioRef.current.src.startsWith('blob:')) URL.revokeObjectURL(audioRef.current.src)
      audioRef.current = null
    }
    setIsAudioLoading(false)
  }, [])

  const clearAudioError = useCallback(() => setAudioError(null), [])

  const speakBeat = useCallback((beat: StoryBeat, onDone?: () => void) => {
    stopAudio()
    const runId = playbackRunRef.current
    clearAudioError()
    setIsAudioLoading(true)

    function isCurrentRun() {
      return playbackRunRef.current === runId
    }

    function scheduleAdvance() {
      if (!onDone || !isCurrentRun()) return
      if (timerRef.current !== null) clearTimeout(timerRef.current)
      timerRef.current = setTimeout(() => {
        timerRef.current = null
        if (isCurrentRun()) onDone()
      }, POST_AUDIO_PAUSE_MS)
    }

    function playBlob(blob: Blob) {
      if (!isCurrentRun()) return
      const url = URL.createObjectURL(blob)
      const audio = new Audio(url)
      audioRef.current = audio
      const handleEnd = () => {
        URL.revokeObjectURL(url)
        if (audioRef.current === audio) audioRef.current = null
        if (isCurrentRun() && !ttsAbortRef.current?.signal.aborted) scheduleAdvance()
      }
      audio.oncanplay = () => { if (isCurrentRun()) setIsAudioLoading(false) }
      audio.onended = handleEnd
      audio.onerror = handleEnd
      void audio.play().catch(() => {
        if (!isCurrentRun()) return
        setIsAudioLoading(false)
        setAudioError('Audio playback was blocked. Click play again to retry.')
        handleEnd()
      })
    }

    function playOnDemandTTS() {
      const ttsText = beat.narration || [beat.lemma, beat.text].filter(Boolean).join('. ')
      if (!ttsText) {
        setIsAudioLoading(false)
        if (onDone && isCurrentRun()) {
          timerRef.current = setTimeout(() => {
            timerRef.current = null
            if (isCurrentRun()) onDone()
          }, CAPTION_FALLBACK_MS)
        }
        return
      }

      const ac = new AbortController()
      ttsAbortRef.current = ac

      fetchTTS(ttsText, ac.signal, accessToken, byoKey)
        .then(blob => {
          if (ac.signal.aborted || !isCurrentRun()) return
          playBlob(blob)
        })
        .catch((err: unknown) => {
          if (ac.signal.aborted || !isCurrentRun()) return
          setIsAudioLoading(false)
          setAudioError(err instanceof Error ? err.message : 'Audio is unavailable for this beat.')
          if (onDone) {
            timerRef.current = setTimeout(() => {
              timerRef.current = null
              if (isCurrentRun()) onDone()
            }, CAPTION_FALLBACK_MS)
          }
        })
    }

    if (beat.audio_url) {
      const audio = new Audio(beat.audio_url)
      audioRef.current = audio
      audio.oncanplay = () => { if (isCurrentRun()) setIsAudioLoading(false) }
      audio.onended = () => {
        if (!isCurrentRun()) return
        if (audioRef.current === audio) audioRef.current = null
        scheduleAdvance()
      }
      audio.onerror = () => {
        if (!isCurrentRun()) return
        setIsAudioLoading(false)
        if (audioRef.current === audio) {
          audio.oncanplay = null
          audio.onended = null
          audio.onerror = null
          audioRef.current = null
        }
        playOnDemandTTS()
      }
      void audio.play().catch(() => {
        if (!isCurrentRun()) return
        setIsAudioLoading(false)
        if (audioRef.current === audio) {
          audio.oncanplay = null
          audio.onended = null
          audio.onerror = null
          audio.pause()
          audioRef.current = null
        }
        playOnDemandTTS()
      })
      return
    }

    playOnDemandTTS()
  }, [accessToken, byoKey, clearAudioError, stopAudio])

  function clearTimers() {
    if (timerRef.current !== null) { clearTimeout(timerRef.current); timerRef.current = null }
    if (dotAnimRef.current !== null) { cancelAnimationFrame(dotAnimRef.current); dotAnimRef.current = null }
  }

  function flyTo(beat: StoryBeat) {
    const pos = beatPos(beat)
    if (!pos) return
    setViewState(prev => ({
      ...prev,
      longitude: pos[0],
      latitude: pos[1],
      zoom: 5,
      transitionDuration: FLY_MS,
      transitionInterpolator: new FlyToInterpolator({ speed: 1.2 }),
    }))
  }

  function startDotAnim(from: [number, number], to: [number, number]) {
    if (dotAnimRef.current !== null) cancelAnimationFrame(dotAnimRef.current)
    const path = greatCirclePath(from, to)
    const startTime = performance.now()
    function tick(now: number) {
      const t = Math.min((now - startTime) / FLY_MS, 1)
      setDotPosition(positionOnPath(path, t))
      if (t < 1) {
        dotAnimRef.current = requestAnimationFrame(tick)
      } else {
        dotAnimRef.current = null
        setDotPosition(null)
      }
    }
    dotAnimRef.current = requestAnimationFrame(tick)
  }

  // Initial fly-in to first node with coordinates
  useEffect(() => {
    let cancelled = false
    const first = beats.find(b => beatPos(b))
    queueMicrotask(() => {
      if (cancelled) return
      if (first) {
        flyTo(first)
        prevPosRef.current = beatPos(first)
      }
      setCaptionVisible(true)
    })
    return () => {
      cancelled = true
      clearTimers()
    }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // Sequencing: run whenever currentIdx or isPlaying changes.
  // Advancement is audio-driven: speakBeat calls onDone when audio ends.
  useEffect(() => {
    if (!isPlaying) return

    let cancelled = false
    clearTimers()
    const beat = beats[currentIdx]
    const currPos = beatPos(beat)

    function advance() {
      if (currentIdx < total - 1) {
        setCurrentIdx(i => i + 1)
      } else {
        setIsPlaying(false)
      }
    }

    if (currPos) {
      const prevPos = prevPosRef.current
      if (prevPos) startDotAnim(prevPos, currPos)
      prevPosRef.current = currPos
      queueMicrotask(() => {
        if (cancelled) return
        flyTo(beat)
        setCaptionVisible(false)
      })
      // After fly animation, show caption and start audio (which drives advancement)
      timerRef.current = setTimeout(() => {
        if (cancelled) return
        setCaptionVisible(true)
        speakBeat(beat, advance)
      }, FLY_MS)
    } else {
      // No coordinates: show caption immediately and let audio drive advancement
      queueMicrotask(() => {
        if (cancelled) return
        setCaptionVisible(true)
        speakBeat(beat, advance)
      })
    }

    return () => {
      cancelled = true
      clearTimers()
      stopAudio()
    }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [currentIdx, isPlaying, stopAudio])

  function handlePlay() {
    clearAudioError()
    if (isPlaying) {
      clearTimers()
      stopAudio()
      setIsPlaying(false)
    } else {
      if (currentIdx === total - 1) setCurrentIdx(0)
      setIsPlaying(true)
    }
  }

  function handlePrev() {
    clearAudioError()
    clearTimers()
    stopAudio()
    setIsPlaying(false)
    const idx = Math.max(0, currentIdx - 1)
    setCurrentIdx(idx)
    const beat = beats[idx]
    if (beatPos(beat)) { flyTo(beat); prevPosRef.current = beatPos(beat) }
    setCaptionVisible(true)
  }

  function handleNext() {
    clearAudioError()
    clearTimers()
    stopAudio()
    setIsPlaying(false)
    const idx = Math.min(total - 1, currentIdx + 1)
    setCurrentIdx(idx)
    const beat = beats[idx]
    if (beatPos(beat)) { flyTo(beat); prevPosRef.current = beatPos(beat) }
    setCaptionVisible(true)
  }

  function handleRestart() {
    clearAudioError()
    clearTimers()
    stopAudio()
    setIsPlaying(false)
    setCurrentIdx(0)
    const first = beats.find(b => beatPos(b))
    if (first) { flyTo(first); prevPosRef.current = beatPos(first) }
    setCaptionVisible(true)
  }

  function handleSelectBeat(idx: number) {
    clearAudioError()
    clearTimers()
    stopAudio()
    setIsPlaying(false)
    setCurrentIdx(idx)
    const beat = beats[idx]
    if (beatPos(beat)) { flyTo(beat); prevPosRef.current = beatPos(beat) }
    setCaptionVisible(true)
  }

  // Build visited positions for rendering
  const visitedPositions = useMemo(() => {
    const result: [number, number][] = []
    for (let i = 0; i <= currentIdx; i++) {
      const pos = beatPos(beats[i])
      if (pos) result.push(pos)
    }
    return result
  }, [beats, currentIdx])

  const edgeData = useMemo(() => {
    const edges: { path: [number, number][] }[] = []
    for (let i = 0; i < visitedPositions.length - 1; i++) {
      edges.push({ path: greatCirclePath(visitedPositions[i], visitedPositions[i + 1]) })
    }
    return edges
  }, [visitedPositions])

  const nodeData = useMemo(
    () => visitedPositions.map(pos => ({ position: pos })),
    [visitedPositions],
  )

  const currPos = beatPos(currentBeat)

  const layers = [
    new PathLayer({
      id: 'story-edges',
      data: edgeData,
      getPath: (d: { path: [number, number][] }) => d.path,
      getColor: [185, 130, 74, 110] as [number, number, number, number],
      getWidth: 1.4,
      widthUnits: 'pixels',
    }),
    new ScatterplotLayer({
      id: 'story-nodes',
      data: nodeData,
      getPosition: (d: { position: [number, number] }) => d.position,
      getRadius: 6,
      radiusUnits: 'pixels',
      getFillColor: [59, 175, 149, 180] as [number, number, number, number],
      getLineColor: [216, 239, 232, 180] as [number, number, number, number],
      lineWidthMinPixels: 1.25,
      stroked: true,
    }),
    // Current beat highlight ring
    ...(currPos ? [new ScatterplotLayer({
      id: 'story-current',
      data: [{ position: currPos }],
      getPosition: (d: { position: [number, number] }) => d.position,
      getRadius: 11,
      radiusUnits: 'pixels',
      getFillColor: [59, 175, 149, 240] as [number, number, number, number],
      getLineColor: [241, 236, 226, 230] as [number, number, number, number],
      lineWidthMinPixels: 2,
      stroked: true,
    })] : []),
    // Traveling dot
    ...(dotPosition ? [new ScatterplotLayer({
      id: 'story-dot',
      data: [{ position: dotPosition }],
      getPosition: (d: { position: [number, number] }) => d.position,
      getRadius: 4,
      radiusUnits: 'pixels',
      getFillColor: [241, 236, 226, 220] as [number, number, number, number],
      getLineColor: [185, 130, 74, 180] as [number, number, number, number],
      lineWidthMinPixels: 1,
      stroked: true,
    })] : []),
  ]

  // For new beats: narration is in the overlay (short), prose text is shown below.
  // For old beats without narration: text goes in the overlay as before.
  const overlayText = currentBeat.narration || currentBeat.text
  const proseText = currentBeat.narration ? currentBeat.text : null

  return (
    <div
      ref={playerRef}
      className={isFullscreen ? 'flex flex-col overflow-hidden' : 'rounded-xl overflow-hidden'}
      style={{ border: isFullscreen ? 'none' : '1px solid #2a3d39', background: '#0d1211', ...(isFullscreen ? { height: '100%' } : {}) }}
    >
      {/* Map */}
      <div
        className="relative"
        style={isFullscreen ? { flex: '1 1 auto', minHeight: 0 } : { height: mapHeight }}
      >
        <DeckGL
          views={mapView}
          viewState={viewState}
          onViewStateChange={({ viewState: vs }) => setViewState(vs as MapViewState)}
          controller={!isPlaying}
          layers={layers}
        >
          <Map mapStyle={MAP_STYLE} />
        </DeckGL>

        {/* Beat counter */}
        <div
          className="absolute top-3 right-3 text-xs px-2.5 py-1 rounded-full"
          style={{ background: 'rgba(5,12,10,0.88)', color: '#3baf95', border: '1px solid rgba(59,175,149,0.25)', zIndex: 10, fontVariantNumeric: 'tabular-nums', letterSpacing: '0.04em' }}
        >
          {currentIdx + 1} / {total}
        </div>

        {/* Fullscreen toggle */}
        <button
          type="button"
          onClick={toggleFullscreen}
          title={isFullscreen ? 'Exit fullscreen' : 'Fullscreen'}
          className="absolute top-3 left-3 w-7 h-7 flex items-center justify-center rounded-lg transition-colors"
          style={{ background: 'rgba(5,12,10,0.72)', border: '1px solid rgba(59,175,149,0.22)', color: '#3baf95', zIndex: 10 }}
        >
          {isFullscreen ? (
            <svg width="12" height="12" viewBox="0 0 12 12" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round">
              <path d="M4 1H1v3M8 1h3v3M4 11H1V8M8 11h3V8" />
            </svg>
          ) : (
            <svg width="12" height="12" viewBox="0 0 12 12" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round">
              <path d="M1 4V1h3M8 1h3v3M11 8v3H8M4 11H1V8" />
            </svg>
          )}
        </button>

        {/* Caption overlay — shows short narration only; capped so it never covers the whole map */}
        <div
          className="absolute bottom-0 left-0 right-0 transition-opacity duration-500"
          style={{
            background: 'linear-gradient(to top, rgba(5,12,10,0.97) 0%, rgba(5,12,10,0.82) 55%, rgba(5,12,10,0.35) 82%, transparent 100%)',
            opacity: captionVisible ? 1 : 0,
            pointerEvents: 'none',
            zIndex: 10,
            paddingBottom: 14,
            paddingTop: 36,
            paddingLeft: 20,
            paddingRight: 20,
            maxHeight: Math.round(mapHeight * 0.55),
            overflow: 'hidden',
          }}
        >
          <div className="max-w-xl mx-auto">
            {/* Meta row: language · IPA · era */}
            {(currentBeat.language || currentBeat.ipa || (currentBeat.era != null && Number.isFinite(currentBeat.era as number))) && (
              <div className="mb-1 text-xs tracking-wide uppercase" style={{ color: '#3baf95', letterSpacing: '0.08em', textShadow: '0 1px 4px rgba(0,0,0,0.9)' }}>
                {[
                  currentBeat.language,
                  currentBeat.ipa ?? null,
                  currentBeat.era != null && Number.isFinite(currentBeat.era as number) ? eraLabel(currentBeat.era as number) : null,
                ].filter(Boolean).join('  ·  ')}
              </div>
            )}
            {/* Lemma */}
            {currentBeat.lemma && (
              <div className="font-semibold leading-tight mb-2" style={{ color: '#f1ece2', fontSize: 22, textShadow: '0 2px 8px rgba(0,0,0,0.95)' }}>
                {currentBeat.lemma}
              </div>
            )}
            {/* Narration (short, audio-optimised) — or text for old beats */}
            {overlayText && (
              <p className="leading-relaxed" style={{ color: '#c8ddd9', fontSize: 13, textShadow: '0 1px 6px rgba(0,0,0,0.9)', display: '-webkit-box', WebkitLineClamp: 3, WebkitBoxOrient: 'vertical', overflow: 'hidden' }}>
                {overlayText}
              </p>
            )}
            {/* Citation */}
            {currentBeat.citation && (
              <p className="mt-1.5 text-xs" style={{ color: '#4a6e69', textShadow: '0 1px 4px rgba(0,0,0,0.9)' }}>
                {currentBeat.citation}
              </p>
            )}
          </div>
        </div>
      </div>

      {/* Controls bar */}
      <div
        className="flex items-center gap-2 px-4 py-2.5"
        style={{ background: '#0d1a17', borderTop: '1px solid #1e2e2a' }}
      >
        {/* Restart */}
        <ControlBtn onClick={handleRestart} title="Restart">
          <svg width="12" height="12" viewBox="0 0 12 12" fill="currentColor">
            <path d="M6 1.5A4.5 4.5 0 1 0 9.5 3L8.5 4A3 3 0 1 1 6 3V1.5z"/>
            <path d="M6.5 0l2 2-2 2V0z"/>
          </svg>
        </ControlBtn>

        {/* Prev */}
        <ControlBtn onClick={handlePrev} title="Previous" disabled={currentIdx === 0}>
          <svg width="12" height="12" viewBox="0 0 12 12" fill="currentColor">
            <polygon points="10,1 2,6 10,11" />
          </svg>
        </ControlBtn>

        {/* Play/Pause (larger) */}
        <button
          onClick={handlePlay}
          title={isPlaying ? 'Pause' : 'Play'}
          className="relative w-9 h-9 flex items-center justify-center rounded-md transition-colors"
          style={{
            background: 'rgba(59,175,149,0.18)',
            border: '1px solid rgba(59,175,149,0.45)',
            color: '#3baf95',
          }}
        >
          {isAudioLoading && (
            <span className="absolute inset-0 rounded-md border-2 border-[#3BAF95] border-t-transparent animate-spin" style={{ margin: 3 }} />
          )}
          {isPlaying ? (
            <svg width="12" height="12" viewBox="0 0 12 12" fill="currentColor">
              <rect x="1" y="1" width="4" height="10" rx="1" />
              <rect x="7" y="1" width="4" height="10" rx="1" />
            </svg>
          ) : (
            <svg width="12" height="12" viewBox="0 0 12 12" fill="currentColor">
              <polygon points="2,1 11,6 2,11" />
            </svg>
          )}
        </button>

        {/* Next */}
        <ControlBtn onClick={handleNext} title="Next" disabled={currentIdx === total - 1}>
          <svg width="12" height="12" viewBox="0 0 12 12" fill="currentColor">
            <polygon points="2,1 10,6 2,11" />
          </svg>
        </ControlBtn>

        {/* Beat dots */}
        <div className="flex items-center gap-1.5 ml-3 overflow-x-auto no-scrollbar flex-1">
          {beats.map((b, i) => (
            <button
              key={i}
              onClick={() => handleSelectBeat(i)}
              title={b.lemma ?? `Step ${i + 1}`}
              className="rounded-full flex-shrink-0 transition-all"
              style={{
                width: i === currentIdx ? 8 : 5,
                height: i === currentIdx ? 8 : 5,
                background: i === currentIdx ? '#3baf95' : i < currentIdx ? '#2a5c50' : '#243530',
              }}
            />
          ))}
        </div>
      </div>

      {/* Full prose panel — shown below controls for new beats that have both narration + text */}
      {proseText && (
        <div
          className="px-5 py-3"
          style={{ background: '#0a1512', borderTop: '1px solid #1a2824' }}
        >
          <MarkdownText text={proseText} style={{ color: '#8aada8', fontSize: 13 }} />
        </div>
      )}

      {audioError && (
        <div
          className="px-5 py-2 text-xs"
          style={{ background: '#1f1710', borderTop: '1px solid #3a2a19', color: '#d99a54' }}
        >
          {audioError}
        </div>
      )}
    </div>
  )
}

function ControlBtn({
  onClick,
  title,
  disabled,
  children,
}: {
  onClick: () => void
  title: string
  disabled?: boolean
  children: React.ReactNode
}) {
  return (
    <button
      onClick={onClick}
      title={title}
      disabled={disabled}
      className="w-8 h-8 flex items-center justify-center rounded-md transition-colors disabled:opacity-30"
      style={{ background: 'rgba(59,175,149,0.08)', border: '1px solid #2a3d39', color: '#4a6e69' }}
    >
      {children}
    </button>
  )
}
