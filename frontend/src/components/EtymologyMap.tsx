import { useState, useCallback, useEffect, useMemo, useRef } from 'react'
import DeckGL from '@deck.gl/react'
import { MapView, WebMercatorViewport, FlyToInterpolator } from '@deck.gl/core'
import { ScatterplotLayer, PathLayer, TextLayer, IconLayer } from '@deck.gl/layers'
import type { PickingInfo, MapViewState } from '@deck.gl/core'
import { Map } from 'react-map-gl/maplibre'
import 'maplibre-gl/dist/maplibre-gl.css'
import type { EtymologyNode } from '../types/etymology'
import { WordTooltip } from './WordTooltip'

const MAP_STYLE = 'https://basemaps.cartocdn.com/gl/dark-matter-gl-style/style.json'

const INITIAL_VIEW: MapViewState = {
  longitude: 20,
  latitude: 20,
  zoom: 1.5,
  bearing: 0,
  pitch: 0,
}

interface FlatNode {
  node: EtymologyNode
  position: [number, number]
}

interface FlatEdge {
  source: [number, number]
  target: [number, number]
  path: [number, number][]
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

// Upward-pointing triangle; deck.gl rotates it to match edge bearing
const ARROW_ATLAS = `data:image/svg+xml,${encodeURIComponent(
  '<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16"><polygon points="8,1 15,15 8,11 1,15" fill="white"/></svg>'
)}`
const ARROW_MAPPING = {
  arrow: { x: 0, y: 0, width: 16, height: 16, anchorX: 8, anchorY: 8, mask: true },
}

interface ArrowMarker { position: [number, number]; angle: number }

// One arrow per edge, placed at the 2/3 mark, rotated to match travel direction.
// Bearing is computed in isometric space to stay accurate at high latitudes.
function computeArrowMarkers(edges: FlatEdge[]): ArrowMarker[] {
  return edges.map(edge => {
    const idx = Math.round(edge.path.length * 2 / 3)
    const mid = edge.path[idx]
    const prev = edge.path[idx - 2]
    const next = edge.path[idx + 2]
    const cosLat = Math.cos(mid[1] * DEG)
    const dlng = (next[0] - prev[0]) * cosLat
    const dlat = next[1] - prev[1]
    // Bearing clockwise from north; deck.gl getAngle is counter-clockwise
    const bearing = Math.atan2(dlng, dlat) * RAD
    return { position: mid, angle: -bearing }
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

function eraLabel(era: number | null): string {
  if (era === null) return ''
  return era < 0 ? `${Math.abs(era)} BCE` : `${era} CE`
}

function flattenTree(
  node: EtymologyNode,
  mappedParent: FlatNode | null,
  nodes: FlatNode[],
  edges: FlatEdge[],
) {
  let current = mappedParent
  if (node.coordinates) {
    const [lat, lng] = node.coordinates
    const mapped: FlatNode = { node, position: [lng, lat] }
    nodes.push(mapped)
    if (current) {
      edges.push({
        source: current.position,
        target: mapped.position,
        path: greatCirclePath(current.position, mapped.position),
      })
    }
    current = mapped
  }
  for (const child of node.children) {
    flattenTree(child, current, nodes, edges)
  }
}

interface TooltipState { node: EtymologyNode; x: number; y: number }
interface Props { root: EtymologyNode | null }

export function EtymologyMap({ root }: Props) {
  const [tooltip, setTooltip] = useState<TooltipState | null>(null)
  const [phase, setPhase] = useState(0)
  const [viewState, setViewState] = useState<MapViewState>(INITIAL_VIEW)
  const containerRef = useRef<HTMLDivElement>(null)

  const { nodes, edges, arrowMarkers } = useMemo(() => {
    const nodes: FlatNode[] = []
    const edges: FlatEdge[] = []
    if (root) flattenTree(root, null, nodes, edges)
    return { nodes, edges, arrowMarkers: computeArrowMarkers(edges) }
  }, [root])

  const mapView = useMemo(() => new MapView({ repeat: true }), [])

  // Fly to fit all nodes when etymology data changes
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
      const { longitude, latitude, zoom } = vp.fitBounds(
        [[minLng, minLat], [maxLng, maxLat]],
        { padding: 80 },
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
      // single-point or degenerate bbox — just center on the first node
      setViewState(prev => ({
        ...prev,
        longitude: nodes[0].position[0],
        latitude: nodes[0].position[1],
        zoom: 4,
        transitionDuration: 1200,
        transitionInterpolator: new FlyToInterpolator({ speed: 1.4 }),
      }))
    }
  }, [nodes])

  useEffect(() => {
    if (edges.length === 0) return
    let frame = 0
    function tick(time: number) {
      setPhase((time % 12000) / 12000)
      frame = requestAnimationFrame(tick)
    }
    frame = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(frame)
  }, [edges.length])

  const totalProgress = phase * edges.length
  const activeEdge = edges[Math.floor(totalProgress) % edges.length]
  const edgeProgress = totalProgress % 1
  const flowPoints: FlowPoint[] = activeEdge
    ? [{ position: positionOnPath(activeEdge.path, edgeProgress) }]
    : []

  const onHover = useCallback((info: PickingInfo) => {
    const flat = info.object as FlatNode | undefined
    setTooltip(flat ? { node: flat.node, x: info.x, y: info.y } : null)
  }, [])

  const eraNodes = nodes.filter(n => n.node.era !== null)

  const layers = [
    new PathLayer({
      id: 'etymology-edges',
      data: edges,
      getPath: (d: FlatEdge) => d.path,
      getColor: [185, 130, 74, 110],
      getWidth: 1.4,
      widthUnits: 'pixels',
    }),
    new IconLayer({
      id: 'etymology-arrows',
      data: arrowMarkers,
      iconAtlas: ARROW_ATLAS,
      iconMapping: ARROW_MAPPING,
      getIcon: () => 'arrow',
      getPosition: (d: ArrowMarker) => d.position,
      getAngle: (d: ArrowMarker) => d.angle,
      getSize: 9,
      getColor: [185, 130, 74, 220],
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
      id: 'etymology-nodes',
      data: nodes,
      getPosition: (d: FlatNode) => d.position,
      getRadius: 6.5,
      radiusUnits: 'pixels',
      getFillColor: [59, 175, 149, 210],
      getLineColor: [216, 239, 232, 210],
      lineWidthMinPixels: 1.25,
      stroked: true,
      pickable: true,
      onHover,
    }),
    new TextLayer({
      id: 'etymology-era-labels',
      data: eraNodes,
      getPosition: (d: FlatNode) => d.position,
      getText: (d: FlatNode) => eraLabel(d.node.era),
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
        <WordTooltip node={tooltip.node} x={tooltip.x} y={tooltip.y} />
      )}
    </div>
  )
}
