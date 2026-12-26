/**
 * CmapTools-style floating ray-clipped straight edge geometry for Novak concept maps.
 *
 * Instead of forcing every line through 4 fixed side midpoints (which causes bent
 * elbows across linking phrases and bunching/collisions on shared borders), each edge
 * projects a straight ray from source center to target center and clips precisely at
 * each node's rectangular boundary:
 * - Concept boxes: flush border clip (`pad = 0`) so lines and arrowheads sit directly
 *   on the crisp rectangular outline.
 * - Linking phrases: small transparent breathing cushion (`padX = 4`, `padY = 3`) so
 *   1:1 propositions form a single collinear line cleanly interrupted by the text.
 * - Close-ray guard: if multiple edges land within `16px` of each other on the same
 *   side of a concept box, nudges only those colliding contact points apart along the
 *   border (ordered by opposite-endpoint position so lines never cross).
 */

export type BoxSide = 'top' | 'bottom' | 'left' | 'right'

export interface FloatingNodeBox {
  id: string
  x: number
  y: number
  width: number
  height: number
  isLinkingPhrase: boolean
}

export interface FloatingEdgeLink {
  id: string
  source: string
  target: string
  hasSourceArrow?: boolean
  hasTargetArrow?: boolean
}

export interface ClippedBorderPoint {
  x: number
  y: number
  side: BoxSide
}

export interface FloatingEdgeSegment {
  startX: number
  startY: number
  endX: number
  endY: number
}

const PHRASE_PAD_X = 4
const PHRASE_PAD_Y = 3
const MIN_ENDPOINT_SEPARATION_PX = 16
const CORNER_INSET_PX = 8

/**
 * Intersect the ray from `box`'s center toward `(toX, toY)` with `box`'s outer
 * rectangle (expanded by optional `padX`/`padY`).
 */
export function clipRayToRect(
  box: FloatingNodeBox,
  toX: number,
  toY: number,
  padX = 0,
  padY = 0
): ClippedBorderPoint {
  const cx = box.x + box.width / 2
  const cy = box.y + box.height / 2
  const dx = toX - cx
  const dy = toY - cy

  const hw = Math.max(1, box.width / 2 + padX)
  const hh = Math.max(1, box.height / 2 + padY)

  if (Math.abs(dx) < 1e-6 && Math.abs(dy) < 1e-6) {
    return { x: cx, y: cy + hh, side: 'bottom' }
  }

  const tx = Math.abs(dx) > 1e-6 ? hw / Math.abs(dx) : Number.POSITIVE_INFINITY
  const ty = Math.abs(dy) > 1e-6 ? hh / Math.abs(dy) : Number.POSITIVE_INFINITY

  if (tx <= ty) {
    const side: BoxSide = dx >= 0 ? 'right' : 'left'
    return {
      x: cx + (dx >= 0 ? hw : -hw),
      y: cy + dy * tx,
      side,
    }
  }

  const side: BoxSide = dy >= 0 ? 'bottom' : 'top'
  return {
    x: cx + dx * ty,
    y: cy + (dy >= 0 ? hh : -hh),
    side,
  }
}

function rawEdgeEndpoints(
  srcBox: FloatingNodeBox,
  tgtBox: FloatingNodeBox
): { start: ClippedBorderPoint; end: ClippedBorderPoint } {
  const srcCx = srcBox.x + srcBox.width / 2
  const srcCy = srcBox.y + srcBox.height / 2
  const tgtCx = tgtBox.x + tgtBox.width / 2
  const tgtCy = tgtBox.y + tgtBox.height / 2

  const srcPadX = srcBox.isLinkingPhrase ? PHRASE_PAD_X : 0
  const srcPadY = srcBox.isLinkingPhrase ? PHRASE_PAD_Y : 0
  const tgtPadX = tgtBox.isLinkingPhrase ? PHRASE_PAD_X : 0
  const tgtPadY = tgtBox.isLinkingPhrase ? PHRASE_PAD_Y : 0

  const start = clipRayToRect(srcBox, tgtCx, tgtCy, srcPadX, srcPadY)
  const end = clipRayToRect(tgtBox, srcCx, srcCy, tgtPadX, tgtPadY)
  return { start, end }
}

interface IncidentContact {
  edgeId: string
  role: 'source' | 'target'
  point: ClippedBorderPoint
  otherCenterX: number
  otherCenterY: number
  hasArrow: boolean
}

function spreadCloseContactsOnBoxSide(
  box: FloatingNodeBox,
  side: BoxSide,
  contacts: IncidentContact[]
): Map<string, { x: number; y: number }> {
  const adjusted = new Map<string, { x: number; y: number }>()
  if (contacts.length <= 1) return adjusted

  const horizontalEdge = side === 'top' || side === 'bottom'
  const sorted = [...contacts].sort((a, b) => {
    const coordA = horizontalEdge ? a.point.x : a.point.y
    const coordB = horizontalEdge ? b.point.x : b.point.y
    if (Math.abs(coordA - coordB) > 1e-3) return coordA - coordB
    return horizontalEdge ? a.otherCenterX - b.otherCenterX : a.otherCenterY - b.otherCenterY
  })

  // Only spread when at least one pair is closer than MIN_ENDPOINT_SEPARATION_PX
  // and involves an arrowhead or opposing overlap.
  let hasTightPair = false
  for (let i = 1; i < sorted.length; i += 1) {
    const prev = sorted[i - 1]
    const curr = sorted[i]
    const gap = horizontalEdge ? curr.point.x - prev.point.x : curr.point.y - prev.point.y
    if (gap < MIN_ENDPOINT_SEPARATION_PX) {
      hasTightPair = true
      break
    }
  }
  if (!hasTightPair) return adjusted

  const edgeMin =
    (horizontalEdge ? box.x : box.y) +
    Math.min(CORNER_INSET_PX, (horizontalEdge ? box.width : box.height) * 0.15)
  const edgeMax =
    (horizontalEdge ? box.x + box.width : box.y + box.height) -
    Math.min(CORNER_INSET_PX, (horizontalEdge ? box.width : box.height) * 0.15)
  const available = Math.max(0, edgeMax - edgeMin)
  const step = Math.min(
    MIN_ENDPOINT_SEPARATION_PX,
    sorted.length > 1 ? available / (sorted.length - 1) : 0
  )
  if (step < 2) return adjusted

  const coords = sorted.map((c) => (horizontalEdge ? c.point.x : c.point.y))
  const origMean = coords.reduce((acc, v) => acc + v, 0) / coords.length

  // Forward pass to enforce minimum step spacing.
  for (let i = 1; i < coords.length; i += 1) {
    if (coords[i] < coords[i - 1] + step) {
      coords[i] = coords[i - 1] + step
    }
  }

  // Re-center around original mean and clamp smoothly inside [edgeMin, edgeMax].
  const newMean = coords.reduce((acc, v) => acc + v, 0) / coords.length
  let shift = origMean - newMean
  const shiftedMin = coords[0] + shift
  const shiftedMax = coords[coords.length - 1] + shift
  if (shiftedMin < edgeMin) shift += edgeMin - shiftedMin
  if (shiftedMax > edgeMax) shift -= shiftedMax - edgeMax

  sorted.forEach((contact, idx) => {
    const clamped = Math.max(edgeMin, Math.min(edgeMax, coords[idx] + shift))
    const key = `${contact.edgeId}:${contact.role}`
    adjusted.set(
      key,
      horizontalEdge ? { x: clamped, y: contact.point.y } : { x: contact.point.x, y: clamped }
    )
  })
  return adjusted
}

function resolveSpreadContact(
  edgeId: string,
  role: 'source' | 'target',
  box: FloatingNodeBox,
  rawPoint: ClippedBorderPoint,
  allEdges: readonly FloatingEdgeLink[] | undefined,
  boxLookup: (nodeId: string) => FloatingNodeBox | null
): { x: number; y: number } {
  if (box.isLinkingPhrase || !allEdges || allEdges.length <= 1) {
    return { x: rawPoint.x, y: rawPoint.y }
  }

  const sameSideContacts: IncidentContact[] = []
  for (const link of allEdges) {
    const isSrc = link.source === box.id
    const isTgt = link.target === box.id
    if (!isSrc && !isTgt) continue
    const otherId = isSrc ? link.target : link.source
    const otherBox = boxLookup(otherId)
    if (!otherBox) continue
    const otherCx = otherBox.x + otherBox.width / 2
    const otherCy = otherBox.y + otherBox.height / 2
    const pt = clipRayToRect(box, otherCx, otherCy, 0, 0)
    if (pt.side !== rawPoint.side) continue
    sameSideContacts.push({
      edgeId: link.id,
      role: isSrc ? 'source' : 'target',
      point: pt,
      otherCenterX: otherCx,
      otherCenterY: otherCy,
      hasArrow: isSrc ? Boolean(link.hasSourceArrow) : Boolean(link.hasTargetArrow),
    })
  }

  if (sameSideContacts.length <= 1) {
    return { x: rawPoint.x, y: rawPoint.y }
  }
  const adjusted = spreadCloseContactsOnBoxSide(box, rawPoint.side, sameSideContacts)
  return adjusted.get(`${edgeId}:${role}`) ?? { x: rawPoint.x, y: rawPoint.y }
}

/**
 * Compute live floating straight-line segment endpoints for one Novak concept-map edge.
 */
export function computeConceptMapFloatingSegment(
  edge: FloatingEdgeLink,
  boxLookup: (nodeId: string) => FloatingNodeBox | null,
  allEdges?: readonly FloatingEdgeLink[]
): FloatingEdgeSegment | null {
  const srcBox = boxLookup(edge.source)
  const tgtBox = boxLookup(edge.target)
  if (!srcBox || !tgtBox) return null

  const { start, end } = rawEdgeEndpoints(srcBox, tgtBox)
  const resolvedStart = resolveSpreadContact(edge.id, 'source', srcBox, start, allEdges, boxLookup)
  const resolvedEnd = resolveSpreadContact(edge.id, 'target', tgtBox, end, allEdges, boxLookup)

  // Guard against inverted segments when two boxes momentarily overlap during a drag.
  const centerDx = tgtBox.x + tgtBox.width / 2 - (srcBox.x + srcBox.width / 2)
  const centerDy = tgtBox.y + tgtBox.height / 2 - (srcBox.y + srcBox.height / 2)
  const segDx = resolvedEnd.x - resolvedStart.x
  const segDy = resolvedEnd.y - resolvedStart.y
  if (segDx * centerDx + segDy * centerDy <= 0) {
    return {
      startX: srcBox.x + srcBox.width / 2,
      startY: srcBox.y + srcBox.height / 2,
      endX: tgtBox.x + tgtBox.width / 2,
      endY: tgtBox.y + tgtBox.height / 2,
    }
  }

  return {
    startX: Math.round(resolvedStart.x * 10) / 10,
    startY: Math.round(resolvedStart.y * 10) / 10,
    endX: Math.round(resolvedEnd.x * 10) / 10,
    endY: Math.round(resolvedEnd.y * 10) / 10,
  }
}
