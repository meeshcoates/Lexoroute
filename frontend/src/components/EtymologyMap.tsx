import { useState, useCallback, useEffect, useMemo, useRef } from 'react'
import DeckGL from '@deck.gl/react'
import { MapView, WebMercatorViewport, FlyToInterpolator } from '@deck.gl/core'
import { ScatterplotLayer, PathLayer, TextLayer, IconLayer } from '@deck.gl/layers'
import type { PickingInfo, MapViewState } from '@deck.gl/core'
import { Map } from 'react-map-gl/maplibre'
import 'maplibre-gl/dist/maplibre-gl.css'
import type { EtymologyNode, GraphNode, GraphResponse } from '../types/etymology'
import type { FamilyEntry } from '../types/etymology'
import { WordTooltip } from './WordTooltip'
import { LanguageLegend } from './LanguageLegend'
import { getLangColor } from './languageColors'
import { eraLabel } from './formatting'
import type { SheetMode } from './EtymologyPanel'

const MAP_STYLE = 'https://basemaps.cartocdn.com/gl/dark-matter-gl-style/style.json'

const INITIAL_VIEW: MapViewState = {
  longitude: 20,
  latitude: 20,
  zoom: 1.5,
  bearing: 0,
  pitch: 0,
}

const PLAY_DURATION_MS = 8000

interface FlatNode {
  node: EtymologyNode
  position: [number, number]
  lang: string
  isPrimary: boolean
}

interface FlatEdge {
  source: [number, number]
  target: [number, number]
  path: [number, number][]
  targetEra: number | null
  lang: string
  isPrimary: boolean
}

interface FlowPoint {
  position: [number, number]
}

const DEG = Math.PI / 180
const RAD = 180 / Math.PI

function toVector([lng, lat]: [number, number]): [number, number, number] {
  const lambda = lng * DEG
  const phi = lat * DEG
  const cosPhi = Math.cos(phi)
  return [cosPhi * Math.cos(lambda), cosPhi * Math.sin(lambda), Math.sin(phi)]
}

function fromVector([x, y, z]: [number, number, number]): [number, number] {
  return [Math.atan2(y, x) * RAD, Math.atan2(z, Math.sqrt(x * x + y * y)) * RAD]
}

function greatCirclePosition(a: [number, number], b: [number, number], t: number): [number, number] {
  const va = toVector(a)
  const vb = toVector(b)
  const dot = Math.max(-1, Math.min(1, va[0]*vb[0] + va[1]*vb[1] + va[2]*vb[2]))
  const omega = Math.acos(dot)
  if (omega < 1e-6) return a
  const sinOmega = Math.sin(omega)
  const sa = Math.sin((1 - t) * omega) / sinOmega
  const sb = Math.sin(t * omega) / sinOmega
  return fromVector([sa*va[0]+sb*vb[0], sa*va[1]+sb*vb[1], sa*va[2]+sb*vb[2]])
}

function greatCirclePath(a: [number, number], b: [number, number]): [number, number][] {
  return Array.from({ length: 33 }, (_, i) => greatCirclePosition(a, b, i / 32))
}

const ARROW_ATLAS = `data:image/svg+xml,${encodeURIComponent(
  '<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16"><polygon points="8,1 15,15 8,11 1,15" fill="white"/></svg>'
)}`
const ARROW_MAPPING = {
  arrow: { x: 0, y: 0, width: 16, height: 16, anchorX: 8, anchorY: 8, mask: true },
}

interface ArrowMarker { position: [number, number]; angle: number; isPrimary: boolean; lang: string }
interface StackedPos { position: [number, number]; count: number }

function computeArrowMarkers(edges: FlatEdge[]): ArrowMarker[] {
  return edges.map(edge => {
    const idx = Math.round(edge.path.length * 2 / 3)
    const mid = edge.path[idx]
    const prev = edge.path[idx - 2]
    const next = edge.path[idx + 2]
    const cosLat = Math.cos(mid[1] * DEG)
    const dlng = (next[0] - prev[0]) * cosLat
    const dlat = next[1] - prev[1]
    const bearing = Math.atan2(dlng, dlat) * RAD
    return { position: mid, angle: -bearing, isPrimary: edge.isPrimary, lang: edge.lang }
  })
}

function positionOnPath(path: [number, number][], t: number): [number, number] {
  const clamped = Math.max(0, Math.min(1, t))
  const scaled = clamped * (path.length - 1)
  const idx = Math.min(path.length - 2, Math.floor(scaled))
  const lt = scaled - idx
  const s = path[idx], e = path[idx + 1]
  return [s[0] + (e[0] - s[0]) * lt, s[1] + (e[1] - s[1]) * lt]
}

function nodeKey(node: EtymologyNode): string {
  return `${node.language_qid}::${node.lemma.toLowerCase()}`
}

function graphNodeToEtymologyNode(gn: GraphNode): EtymologyNode {
  return {
    id: gn.id,
    lemma: gn.lemma,
    language: gn.language,
    language_qid: gn.language_qid ?? '',
    coordinates: gn.coordinates,
    era: gn.era,
    source: gn.source,
    children: [],
    ipa: gn.ipa,
    transliteration: gn.transliteration,
    gloss: gn.gloss,
  }
}

function flattenGraph(
  graphNodes: GraphNode[],
  graphEdges: { source_id: string; target_id: string }[],
  lang: string,
  isPrimary: boolean,
): { nodes: FlatNode[]; edges: FlatEdge[] } {
  const nodeById: Record<string, GraphNode> = Object.fromEntries(graphNodes.map(n => [n.id, n]))
  const flatNodes: FlatNode[] = []
  const flatEdges: FlatEdge[] = []

  for (const gn of graphNodes) {
    if (!gn.coordinates) continue
    const [lat, lng] = gn.coordinates
    flatNodes.push({ node: graphNodeToEtymologyNode(gn), position: [lng, lat], lang, isPrimary })
  }

  for (const ge of graphEdges) {
    const child = nodeById[ge.source_id]
    const parent = nodeById[ge.target_id]
    if (!child?.coordinates || !parent?.coordinates) continue
    const [childLat, childLng] = child.coordinates
    const [parentLat, parentLng] = parent.coordinates
    const childPos: [number, number] = [childLng, childLat]
    const parentPos: [number, number] = [parentLng, parentLat]
    flatEdges.push({
      source: parentPos,
      target: childPos,
      path: greatCirclePath(parentPos, childPos),
      targetEra: child.era,
      lang,
      isPrimary,
    })
  }

  return { nodes: flatNodes, edges: flatEdges }
}

function edgeKey(src: [number, number], tgt: [number, number]): string {
  return `${src[0].toFixed(3)},${src[1].toFixed(3)}->${tgt[0].toFixed(3)},${tgt[1].toFixed(3)}`
}

function flattenTree(
  node: EtymologyNode,
  mappedParent: FlatNode | null,
  nodes: FlatNode[],
  edges: FlatEdge[],
  lang: string,
  isPrimary: boolean,
) {
  let current = mappedParent
  if (node.coordinates) {
    const [lat, lng] = node.coordinates
    const mapped: FlatNode = { node, position: [lng, lat], lang, isPrimary }
    nodes.push(mapped)
    if (current) {
      edges.push({
        source: current.position,
        target: mapped.position,
        path: greatCirclePath(current.position, mapped.position),
        targetEra: node.era,
        lang,
        isPrimary,
      })
    }
    current = mapped
  }
  for (const child of node.children) {
    flattenTree(child, current, nodes, edges, lang, isPrimary)
  }
}

function buildAllFlat(
  primaryRoot: EtymologyNode | null,
  familyEntries: FamilyEntry[],
  primaryLanguage: string,
  graphData?: GraphResponse,
) {
  const nodes: FlatNode[] = []
  const edges: FlatEdge[] = []

  // Graph (v2) rendering path: flat edge list, supports multi-parent/multi-root
  if (graphData && graphData.nodes.length > 0) {
    const primary = flattenGraph(graphData.nodes, graphData.edges, primaryLanguage, true)
    nodes.push(...primary.nodes)
    edges.push(...primary.edges)

    const primaryNodeKeys = new Set(nodes.map(n => nodeKey(n.node)))
    const primaryEdgeKeys = new Set(edges.map(e => edgeKey(e.source, e.target)))

    for (const entry of familyEntries) {
      if (entry.is_primary) continue
      const secNodes: FlatNode[] = []
      const secEdges: FlatEdge[] = []
      flattenTree(entry.data.root, null, secNodes, secEdges, entry.lang, false)

      for (const n of secNodes) {
        if (!primaryNodeKeys.has(nodeKey(n.node))) {
          nodes.push(n)
          primaryNodeKeys.add(nodeKey(n.node))
        }
      }
      for (const e of secEdges) {
        const key = edgeKey(e.source, e.target)
        if (!primaryEdgeKeys.has(key)) {
          edges.push(e)
          primaryEdgeKeys.add(key)
        }
      }
    }

    return { nodes, edges }
  }

  if (!primaryRoot) return { nodes, edges }

  // Determine primary lang from family if available
  const primaryEntry = familyEntries.find(e => e.is_primary)
  const primaryLang = primaryEntry?.lang ?? primaryLanguage

  // Flatten primary tree
  flattenTree(primaryRoot, null, nodes, edges, primaryLang, true)

  const primaryNodeKeys = new Set(nodes.map(n => nodeKey(n.node)))
  const primaryEdgeKeys = new Set(edges.map(e => edgeKey(e.source, e.target)))

  // Flatten secondary trees — add only unique nodes and edges
  for (const entry of familyEntries) {
    if (entry.is_primary) continue
    const secNodes: FlatNode[] = []
    const secEdges: FlatEdge[] = []
    flattenTree(entry.data.root, null, secNodes, secEdges, entry.lang, false)

    for (const n of secNodes) {
      if (!primaryNodeKeys.has(nodeKey(n.node))) {
        nodes.push(n)
        primaryNodeKeys.add(nodeKey(n.node))
      }
    }
    for (const e of secEdges) {
      const key = edgeKey(e.source, e.target)
      if (!primaryEdgeKeys.has(key)) {
        edges.push(e)
        primaryEdgeKeys.add(key)
      }
    }
  }

  return { nodes, edges }
}

function PlayIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 14 14" fill="currentColor">
      <polygon points="2,1 13,7 2,13" />
    </svg>
  )
}

function PauseIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 14 14" fill="currentColor">
      <rect x="2" y="1" width="4" height="12" rx="1" />
      <rect x="8" y="1" width="4" height="12" rx="1" />
    </svg>
  )
}

interface TooltipState { nodes: EtymologyNode[]; x: number; y: number }

interface Props {
  root: EtymologyNode | null
  primaryLanguage: string
  familyEntries?: FamilyEntry[]
  familyExpanding?: boolean
  panelMode?: SheetMode | null
  graphData?: GraphResponse
}

function useIsMobile() {
  const [isMobile, setIsMobile] = useState(() => window.matchMedia('(max-width: 767px)').matches)

  useEffect(() => {
    const media = window.matchMedia('(max-width: 767px)')
    const update = () => setIsMobile(media.matches)
    update()
    media.addEventListener('change', update)
    return () => media.removeEventListener('change', update)
  }, [])

  return isMobile
}

export function EtymologyMap({
  root,
  primaryLanguage,
  familyEntries = [],
  familyExpanding = false,
  panelMode = null,
  graphData,
}: Props) {
  const [tooltip, setTooltip] = useState<TooltipState | null>(null)
  const [selectedNodes, setSelectedNodes] = useState<EtymologyNode[] | null>(null)
  const [phase, setPhase] = useState(0)
  const [viewState, setViewState] = useState<MapViewState>(INITIAL_VIEW)
  const containerRef = useRef<HTMLDivElement>(null)
  const isMobile = useIsMobile()

  const [playing, setPlaying] = useState(false)
  const [playbackEra, setPlaybackEra] = useState<number | null>(null)
  const animStartEraRef = useRef<number>(0)

  const { nodes, edges } = useMemo(
    () => buildAllFlat(root, familyEntries, primaryLanguage, graphData),
    [root, familyEntries, primaryLanguage, graphData],
  )

  const eraRange = useMemo(() => {
    const eras = nodes.map(n => n.node.era).filter((e): e is number => e !== null)
    if (eras.length < 2) return null
    return { min: Math.min(...eras), max: Math.max(...eras) }
  }, [nodes])

  useEffect(() => {
    // Defer reset so effects derived from the new root can settle first.
    queueMicrotask(() => {
      setPlaying(false)
      setPlaybackEra(null)
      setSelectedNodes(null)
    })
  }, [root])

  useEffect(() => {
    if (panelMode !== 'collapsed') {
      queueMicrotask(() => setSelectedNodes(null))
    }
  }, [panelMode])

  useEffect(() => {
    if (!playing || !eraRange) return
    const startEra = animStartEraRef.current
    const endEra = eraRange.max
    const rangeToPlay = endEra - startEra
    const totalRange = eraRange.max - eraRange.min
    const duration = PLAY_DURATION_MS * (rangeToPlay / Math.max(totalRange, 1))
    const startTime = performance.now()
    let frame: number

    function tick(time: number) {
      const t = Math.min((time - startTime) / duration, 1)
      setPlaybackEra(startEra + t * rangeToPlay)
      if (t < 1) {
        frame = requestAnimationFrame(tick)
      } else {
        setPlaying(false)
      }
    }
    frame = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(frame)
  }, [playing, eraRange])

  const handlePlayPause = useCallback(() => {
    if (!eraRange) return
    if (playing) {
      setPlaying(false)
    } else {
      const current = playbackEra
      const startEra =
        current !== null && current < eraRange.max ? current : eraRange.min
      animStartEraRef.current = startEra
      setPlaybackEra(startEra)
      setPlaying(true)
    }
  }, [playing, playbackEra, eraRange])

  const handleScrub = useCallback((e: React.ChangeEvent<HTMLInputElement>) => {
    setPlaying(false)
    setPlaybackEra(Number(e.target.value))
  }, [])

  const visibleNodes = useMemo(() => {
    if (playbackEra === null) return nodes
    return nodes.filter(n => n.node.era === null || n.node.era <= playbackEra)
  }, [nodes, playbackEra])

  const visibleEdges = useMemo(() => {
    if (playbackEra === null) return edges
    return edges.filter(e => e.targetEra === null || e.targetEra <= playbackEra)
  }, [edges, playbackEra])

  const visibleArrows = useMemo(
    () => computeArrowMarkers(visibleEdges),
    [visibleEdges],
  )

  const visibleStackedPositions = useMemo((): StackedPos[] => {
    const acc: Record<string, { position: [number, number]; count: number }> = {}
    for (const n of visibleNodes) {
      const key = `${n.position[0].toFixed(1)},${n.position[1].toFixed(1)}`
      if (acc[key]) { acc[key].count++ } else { acc[key] = { position: n.position, count: 1 } }
    }
    return Object.values(acc).filter(e => e.count > 1)
  }, [visibleNodes])

  const mapView = useMemo(() => new MapView({ repeat: true }), [])

  useEffect(() => {
    if (nodes.length === 0) return
    const container = containerRef.current
    const width = container?.clientWidth ?? window.innerWidth
    const height = container?.clientHeight ?? window.innerHeight

    const lngs = nodes.map(n => n.position[0])
    const lats = nodes.map(n => n.position[1])
    const minLng = Math.min(...lngs)
    const maxLng = Math.max(...lngs)
    const minLat = Math.min(...lats)
    const maxLat = Math.max(...lats)

    try {
      const vp = new WebMercatorViewport({ width, height })
      const padding = isMobile
        ? {
            top: 70,
            right: 28,
            bottom: 120,
            left: 28,
          }
        : { top: 80, right: 320, bottom: 80, left: 80 }
      const { longitude, latitude, zoom } = vp.fitBounds(
        [[minLng, minLat], [maxLng, maxLat]],
        { padding },
      )
      setViewState(prev => ({
        ...prev,
        longitude,
        latitude,
        zoom: Math.min(zoom, 6),
        transitionDuration: 1200,
        transitionInterpolator: new FlyToInterpolator({ speed: 1.4 }),
      }))
    } catch {
      setViewState(prev => ({
        ...prev,
        longitude: nodes[0].position[0],
        latitude: nodes[0].position[1],
        zoom: 4,
        transitionDuration: 1200,
        transitionInterpolator: new FlyToInterpolator({ speed: 1.4 }),
      }))
    }
  }, [nodes, isMobile])

  useEffect(() => {
    if (visibleEdges.length === 0) return
    let frame = 0
    function tick(time: number) {
      setPhase((time % 12000) / 12000)
      frame = requestAnimationFrame(tick)
    }
    frame = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(frame)
  }, [visibleEdges.length])

  const totalProgress = phase * visibleEdges.length
  const activeEdge = visibleEdges[Math.floor(totalProgress) % visibleEdges.length]
  const edgeProgress = totalProgress % 1
  const flowPoints: FlowPoint[] = activeEdge
    ? [{ position: positionOnPath(activeEdge.path, edgeProgress) }]
    : []

  const nodesByPosition = useMemo(() => {
    const acc: Record<string, EtymologyNode[]> = {}
    for (const n of visibleNodes) {
      const key = `${n.position[0].toFixed(1)},${n.position[1].toFixed(1)}`
      ;(acc[key] ??= []).push(n.node)
    }
    return acc
  }, [visibleNodes])

  const onHover = useCallback((info: PickingInfo) => {
    if (isMobile) return
    const flat = info.object as FlatNode | undefined
    if (!flat) { setTooltip(null); return }
    const key = `${flat.position[0].toFixed(1)},${flat.position[1].toFixed(1)}`
    setTooltip({ nodes: nodesByPosition[key] ?? [flat.node], x: info.x, y: info.y })
  }, [isMobile, nodesByPosition])

  const onClick = useCallback((info: PickingInfo) => {
    const flat = info.object as FlatNode | undefined
    if (!flat) {
      setSelectedNodes(null)
      return
    }
    const key = `${flat.position[0].toFixed(1)},${flat.position[1].toFixed(1)}`
    const nodesAtPosition = nodesByPosition[key] ?? [flat.node]
    if (isMobile) {
      setTooltip(null)
      setSelectedNodes(nodesAtPosition)
    } else {
      setSelectedNodes(null)
      setTooltip({ nodes: nodesAtPosition, x: info.x, y: info.y })
    }
  }, [isMobile, nodesByPosition])
  // Empty-map taps do not reliably reach layer-level onClick; the popup keeps an explicit Close button.

  const eraNodes = useMemo(() => {
    const oldest: Record<string, FlatNode> = {}
    for (const n of visibleNodes) {
      if (n.node.era === null) continue
      const key = `${n.position[0].toFixed(1)},${n.position[1].toFixed(1)}`
      if (!oldest[key] || n.node.era < oldest[key].node.era!) oldest[key] = n
    }
    return Object.values(oldest)
  }, [visibleNodes])

  const getEdgeColor = useCallback((d: FlatEdge): [number, number, number, number] => {
    if (d.isPrimary) return [185, 130, 74, 110]
    const [r, g, b] = getLangColor(d.lang)
    return [r, g, b, 100]
  }, [])

  const getArrowColor = useCallback((d: ArrowMarker): [number, number, number, number] => {
    if (d.isPrimary) return [185, 130, 74, 220]
    const [r, g, b] = getLangColor(d.lang)
    return [r, g, b, 200]
  }, [])

  const getNodeColor = useCallback((d: FlatNode): [number, number, number, number] => {
    if (d.isPrimary) return [59, 175, 149, 210]
    const [r, g, b] = getLangColor(d.lang)
    return [r, g, b, 190]
  }, [])

  const layers = [
    new PathLayer({
      id: 'etymology-edges',
      data: visibleEdges,
      getPath: (d: FlatEdge) => d.path,
      getColor: getEdgeColor,
      getWidth: 1.4,
      widthUnits: 'pixels',
      updateTriggers: { getColor: [familyEntries.length] },
    }),
    new IconLayer({
      id: 'etymology-arrows',
      data: visibleArrows,
      iconAtlas: ARROW_ATLAS,
      iconMapping: ARROW_MAPPING,
      getIcon: () => 'arrow',
      getPosition: (d: ArrowMarker) => d.position,
      getAngle: (d: ArrowMarker) => d.angle,
      getSize: 9,
      getColor: getArrowColor,
      updateTriggers: { getColor: [familyEntries.length] },
    }),
    new ScatterplotLayer({
      id: 'etymology-flow',
      data: flowPoints,
      getPosition: (d: FlowPoint) => d.position,
      getRadius: 3,
      radiusUnits: 'pixels',
      getFillColor: [241, 236, 226, 200],
      getLineColor: [185, 130, 74, 160],
      lineWidthMinPixels: 1,
      stroked: true,
    }),
    new ScatterplotLayer({
      id: 'etymology-stack-rings',
      data: visibleStackedPositions,
      getPosition: (d: StackedPos) => d.position,
      getRadius: 13,
      radiusUnits: 'pixels',
      getFillColor: [0, 0, 0, 0],
      getLineColor: [59, 175, 149, 90],
      lineWidthMinPixels: 1.5,
      stroked: true,
      pickable: false,
    }),
    new ScatterplotLayer({
      id: 'etymology-nodes',
      data: visibleNodes,
      getPosition: (d: FlatNode) => d.position,
      getRadius: isMobile ? 10 : 6.5,
      radiusUnits: 'pixels',
      getFillColor: getNodeColor,
      getLineColor: [216, 239, 232, 210],
      lineWidthMinPixels: 1.25,
      stroked: true,
      pickable: true,
      onHover,
      onClick,
      updateTriggers: { getFillColor: [familyEntries.length], getRadius: [isMobile] },
    }),
    new TextLayer({
      id: 'etymology-stack-counts',
      data: visibleStackedPositions,
      getPosition: (d: StackedPos) => d.position,
      getText: (d: StackedPos) => String(d.count),
      getPixelOffset: [0, 0],
      getSize: 8,
      getColor: [14, 24, 20, 255],
      getTextAnchor: 'middle',
      getAlignmentBaseline: 'center',
    }),
    new TextLayer({
      id: 'etymology-era-labels',
      data: eraNodes,
      getPosition: (d: FlatNode) => d.position,
      getText: (d: FlatNode) => eraLabel(d.node.era) ?? '',
      getPixelOffset: [0, -18],
      getSize: 10,
      getColor: [241, 236, 226, 200],
      getBackgroundColor: [23, 33, 30, 175],
      background: true,
      backgroundPadding: [5, 3],
      getTextAnchor: 'middle',
      getAlignmentBaseline: 'bottom',
    }),
  ]

  const sliderEra = playbackEra ?? (eraRange?.max ?? 0)
  const displayEra = playbackEra !== null
    ? eraLabel(Math.round(playbackEra))
    : 'All time'

  return (
    <div ref={containerRef} className="absolute inset-0">
      <DeckGL
        views={mapView}
        viewState={viewState}
        onViewStateChange={({ viewState: vs }) => setViewState(vs as MapViewState)}
        controller
        layers={layers}
      >
        <Map mapStyle={MAP_STYLE} />
      </DeckGL>

      {tooltip && (
        <WordTooltip nodes={tooltip.nodes} x={tooltip.x} y={tooltip.y} />
      )}

      <LanguageLegend entries={familyEntries} expanding={familyExpanding} compact={isMobile} />

      {eraRange && !(isMobile && panelMode === 'full') && (
        <div
          style={{
            position: 'absolute',
            bottom: isMobile
              ? panelMode === 'expanded'
                ? 'calc(55dvh + 12px)'
                : '92px'
              : 24,
            left: isMobile ? 12 : '50%',
            right: isMobile ? 12 : 'auto',
            transform: isMobile ? 'none' : 'translateX(-50%)',
            display: 'flex',
            alignItems: 'center',
            gap: 10,
            background: 'rgba(10,18,15,0.75)',
            backdropFilter: 'blur(6px)',
            border: '1px solid rgba(255,255,255,0.08)',
            borderRadius: 12,
            padding: '8px 14px',
            userSelect: 'none',
            zIndex: 15,
          }}
        >
          <button
            onClick={handlePlayPause}
            title={playing ? 'Pause' : 'Play timeline'}
            style={{
              width: 28,
              height: 28,
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              background: 'rgba(59,175,149,0.15)',
              border: '1px solid rgba(59,175,149,0.35)',
              borderRadius: 6,
              color: '#3baf95',
              cursor: 'pointer',
              flexShrink: 0,
              transition: 'background 0.15s',
            }}
          >
            {playing ? <PauseIcon /> : <PlayIcon />}
          </button>

          <span
            style={{
              fontFamily: 'monospace',
              fontSize: 11,
              color: '#e8d8b0',
              width: 72,
              textAlign: 'center',
              flexShrink: 0,
            }}
          >
            {displayEra}
          </span>

          <input
            type="range"
            min={eraRange.min}
            max={eraRange.max}
            step={1}
            value={sliderEra}
            onChange={handleScrub}
            style={{ width: isMobile ? '100%' : 180, minWidth: 0, accentColor: '#3baf95', cursor: 'pointer', flex: isMobile ? 1 : '0 0 auto' }}
          />

          <span style={{ fontSize: 10, color: 'rgba(216,206,186,0.45)', flexShrink: 0 }}>
            {eraLabel(eraRange.min)}
          </span>
        </div>
      )}

      {isMobile && panelMode === 'collapsed' && selectedNodes && (
        <div className="absolute left-3 right-3 bottom-[92px] z-30 max-h-[42dvh] overflow-y-auto rounded-lg border border-[#30403A] bg-[#17211E]/95 backdrop-blur-md shadow-xl">
          <div className="sticky top-0 flex items-center justify-between gap-3 border-b border-[#30403A] bg-[#17211E]/95 px-3 py-2">
            <span className="text-xs font-semibold uppercase tracking-widest text-[#78867D]">Selected Form</span>
            <button
              type="button"
              onClick={() => setSelectedNodes(null)}
              className="min-h-8 px-2 text-sm text-[#B9C2B8]"
            >
              Close
            </button>
          </div>
          <div className="px-3 py-2">
            {selectedNodes.map((node, i) => (
              <div key={node.id} className={i > 0 ? 'border-t border-[#30403A] mt-2 pt-2' : ''}>
                <p className="font-semibold text-[#F1ECE2] text-base leading-snug">{node.lemma}</p>
                <p className="text-[#D0A06B] text-xs mt-0.5">{node.language}</p>
                {node.era !== null && <p className="text-[#78867D] text-xs mt-0.5">{eraLabel(node.era)}</p>}
                {node.historical_note && (
                  <p className="text-[#B9C2B8] text-xs mt-1 leading-relaxed">{node.historical_note}</p>
                )}
                <p className="text-[#78867D] text-[10px] mt-1">source: {node.source}</p>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}
