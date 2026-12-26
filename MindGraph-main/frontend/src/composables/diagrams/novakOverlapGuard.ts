/**
 * Real-DOM post-measure zero-overlap & phrase-anchoring guard for Novak bipartite concept maps.
 *
 * Backend Sugiyama coordinates already avoid overlaps using estimated text widths,
 * but real browser fonts, bold glyphs, and KaTeX formulas can measure wider than
 * estimated. Running this lightweight pass once after Vue Flow measures actual
 * DOM dimensions guarantees 0 overlapping nodes while keeping linking phrases
 * anchored near their connected concept nodes.
 */
import type { NodeDimensionsMap } from '@/composables/diagrams/conceptMapHandles'
import type { Connection, DiagramNode } from '@/types'

export interface NodePositionPatch {
  id: string
  x: number
  y: number
}

interface MeasuredBox {
  id: string
  type: DiagramNode['type']
  isFocus: boolean
  isRoot: boolean
  x: number
  y: number
  width: number
  height: number
  origX: number
  origY: number
}

const ROW_CLUSTER_TOLERANCE_PX = 24
const CONCEPT_MIN_H_GAP_PX = 30
const PHRASE_MIN_H_GAP_PX = 22
const PAIRWISE_CLEARANCE_PX = 14
const FOCUS_TO_ROOT_MIN_GAP_PX = 30

function segmentIntersectsBox(
  x1: number,
  y1: number,
  x2: number,
  y2: number,
  box: MeasuredBox,
  shrink = 2
): boolean {
  const left = box.x + shrink
  const top = box.y + shrink
  const right = box.x + box.width - shrink
  const bottom = box.y + box.height - shrink
  if (left >= right || top >= bottom) return false

  const dx = x2 - x1
  const dy = y2 - y1
  let t0 = 0
  let t1 = 1
  const checks: Array<[number, number]> = [
    [-dx, x1 - left],
    [dx, right - x1],
    [-dy, y1 - top],
    [dy, bottom - y1],
  ]
  for (const [pVal, qVal] of checks) {
    if (Math.abs(pVal) < 1e-9) {
      if (qVal < 0) return false
    } else {
      const r = qVal / pVal
      if (pVal < 0) {
        if (r > t1) return false
        if (r > t0) t0 = r
      } else {
        if (r < t0) return false
        if (r < t1) t1 = r
      }
    }
  }
  return t0 <= t1
}

function countPhraseRayPiercings(
  candCx: number,
  candCy: number,
  a: MeasuredBox,
  b: MeasuredBox,
  conceptBoxes: readonly MeasuredBox[]
): number {
  const aCx = a.x + a.width / 2
  const aCy = a.y + a.height / 2
  const bCx = b.x + b.width / 2
  const bCy = b.y + b.height / 2
  let count = 0
  for (const obs of conceptBoxes) {
    if (obs.id === a.id || obs.id === b.id || obs.isFocus) continue
    if (segmentIntersectsBox(aCx, aCy, candCx, candCy, obs, 2)) count += 1
    if (segmentIntersectsBox(candCx, candCy, bCx, bCy, obs, 2)) count += 1
  }
  return count
}

function resolveBoxSize(
  node: DiagramNode,
  nodeDimensions?: NodeDimensionsMap
): { width: number; height: number } {
  const measured = nodeDimensions?.[node.id]
  const estW = typeof node.data?.estimatedWidth === 'number' ? node.data.estimatedWidth : undefined
  const estH =
    typeof node.data?.estimatedHeight === 'number' ? node.data.estimatedHeight : undefined
  const isPhrase = node.type === 'linking_phrase'
  const width = measured?.width ?? node.style?.width ?? estW ?? (isPhrase ? 80 : 120)
  const height = measured?.height ?? node.style?.height ?? estH ?? (isPhrase ? 26 : 40)
  return { width, height }
}

function requiredHorizontalGap(a: MeasuredBox, b: MeasuredBox): number {
  if (a.type === 'linking_phrase' && b.type === 'linking_phrase') {
    return PHRASE_MIN_H_GAP_PX
  }
  return CONCEPT_MIN_H_GAP_PX
}

function clusterByRow(items: MeasuredBox[]): MeasuredBox[][] {
  const byCenterY = [...items].sort((a, b) => a.y + a.height / 2 - (b.y + b.height / 2))
  const rows: MeasuredBox[][] = []
  for (const box of byCenterY) {
    const cy = box.y + box.height / 2
    const lastRow = rows[rows.length - 1]
    if (!lastRow) {
      rows.push([box])
      continue
    }
    const rowMeanY =
      lastRow.reduce((acc, item) => acc + item.y + item.height / 2, 0) / lastRow.length
    if (Math.abs(cy - rowMeanY) <= ROW_CLUSTER_TOLERANCE_PX) {
      lastRow.push(box)
    } else {
      rows.push([box])
    }
  }
  return rows
}

/**
 * Resolve any horizontal or 2D bounding-box overlaps using actual measured node
 * sizes, and keep inline / same-row linking phrases centered between their endpoints.
 * Returns only the nodes whose positions changed (empty when already clean).
 */
export function resolveNovakMeasuredOverlaps(
  nodes: DiagramNode[],
  nodeDimensions?: NodeDimensionsMap,
  connections?: Connection[]
): NodePositionPatch[] {
  if (nodes.length <= 1) return []

  const boxes: MeasuredBox[] = nodes.map((node) => {
    const { width, height } = resolveBoxSize(node, nodeDimensions)
    const x = node.position?.x ?? 0
    const y = node.position?.y ?? 0
    const isFocus = node.id === 'focus-question' || node.data?.novakRole === 'focus_question'
    const isRoot =
      !isFocus &&
      (node.data?.novakRole === 'root' ||
        (node.type !== 'linking_phrase' && node.data?.level === 0))
    return {
      id: node.id,
      type: node.type,
      isFocus,
      isRoot,
      x,
      y,
      width,
      height,
      origX: x,
      origY: y,
    }
  })

  const boxById = new Map(boxes.map((box) => [box.id, box]))
  const neighborsByPhrase = new Map<string, string[]>()
  const sourcesByPhrase = new Map<string, string[]>()
  const targetsByPhrase = new Map<string, string[]>()
  if (connections && connections.length > 0) {
    for (const conn of connections) {
      const src = boxById.get(conn.source)
      const tgt = boxById.get(conn.target)
      if (!src || !tgt) continue
      if (src.type === 'linking_phrase' && tgt.type !== 'linking_phrase') {
        const list = neighborsByPhrase.get(src.id) ?? []
        if (!list.includes(tgt.id)) list.push(tgt.id)
        neighborsByPhrase.set(src.id, list)
        const tgts = targetsByPhrase.get(src.id) ?? []
        if (!tgts.includes(tgt.id)) tgts.push(tgt.id)
        targetsByPhrase.set(src.id, tgts)
      } else if (tgt.type === 'linking_phrase' && src.type !== 'linking_phrase') {
        const list = neighborsByPhrase.get(tgt.id) ?? []
        if (!list.includes(src.id)) list.push(src.id)
        neighborsByPhrase.set(tgt.id, list)
        const srcs = sourcesByPhrase.get(tgt.id) ?? []
        if (!srcs.includes(src.id)) srcs.push(src.id)
        sourcesByPhrase.set(tgt.id, srcs)
      }
    }
  }

  // Identify bidirectional 1:1 phrase pairs (A -> p1 -> B and B -> p2 -> A) so Pass 1d
  // preserves their symmetric separation instead of collapsing them onto a shared midpoint.
  const bidirectionalPhraseIds = new Set<string>()
  const directedPairToPhrase = new Map<string, string>()
  for (const [pid, srcs] of sourcesByPhrase.entries()) {
    const tgts = targetsByPhrase.get(pid)
    if (srcs.length === 1 && tgts && tgts.length === 1) {
      const forwardKey = `${srcs[0]}->${tgts[0]}`
      const reverseKey = `${tgts[0]}->${srcs[0]}`
      const opposingPid = directedPairToPhrase.get(reverseKey)
      if (opposingPid) {
        bidirectionalPhraseIds.add(pid)
        bidirectionalPhraseIds.add(opposingPid)
      }
      directedPairToPhrase.set(forwardKey, pid)
    }
  }

  // Pass 1: Resolve non-focus concept rows first so all concept boxes sit on crisp baselines.
  const focusBox = boxes.find((b) => b.isFocus)
  const rootBox = boxes.find((b) => b.isRoot)
  const conceptBoxesOnly = boxes.filter((b) => b.type !== 'linking_phrase')
  const nonFocusConceptBoxes = conceptBoxesOnly.filter((b) => !b.isFocus)
  const phraseBoxesOnly = boxes.filter((b) => b.type === 'linking_phrase')
  const conceptRows = clusterByRow(nonFocusConceptBoxes)

  const alignFocusOverRoot = (): void => {
    if (!focusBox) return
    const anchor = rootBox ?? nonFocusConceptBoxes[0]
    if (!anchor) return
    const anchorCx = anchor.x + anchor.width / 2
    focusBox.x = Math.round((anchorCx - focusBox.width / 2) * 10) / 10
    const maxAllowedFocusY = anchor.y - focusBox.height - FOCUS_TO_ROOT_MIN_GAP_PX
    if (focusBox.y > maxAllowedFocusY) {
      focusBox.y = Math.round(maxAllowedFocusY * 10) / 10
    }
  }

  let anyConceptShifted = false
  for (const row of conceptRows) {
    if (row.length <= 1) continue
    row.sort((a, b) => a.x - b.x)

    const nonFocus = row.filter((b) => !b.isFocus)
    if (nonFocus.length >= 2) {
      const avgCenterY =
        nonFocus.reduce((acc, item) => acc + item.y + item.height / 2, 0) / nonFocus.length
      for (const cb of nonFocus) {
        cb.y = Math.round((avgCenterY - cb.height / 2) * 10) / 10
      }
    }

    const origMeanCenterX = row.reduce((acc, item) => acc + item.x + item.width / 2, 0) / row.length
    let rowShifted = false
    for (let i = 1; i < row.length; i += 1) {
      const prev = row[i - 1]
      const curr = row[i]
      const minX = prev.x + prev.width + requiredHorizontalGap(prev, curr)
      if (curr.x < minX) {
        curr.x = minX
        rowShifted = true
      }
    }
    if (rowShifted) {
      anyConceptShifted = true
      const newMeanCenterX =
        row.reduce((acc, item) => acc + item.x + item.width / 2, 0) / row.length
      const deltaX = origMeanCenterX - newMeanCenterX
      for (const item of row) {
        item.x = Math.round((item.x + deltaX) * 10) / 10
      }
    }
  }

  // Pass 1b: Pull drifted same-row linking phrases back under the midpoint of their
  // two connected concepts (forming a clean V-shaped polyline), and re-center phrases
  // when concept rows shifted.
  if (neighborsByPhrase.size > 0) {
    for (const phrase of phraseBoxesOnly) {
      const neighborIds = neighborsByPhrase.get(phrase.id)
      if (!neighborIds || neighborIds.length < 2) continue
      const neighborBoxes = neighborIds
        .map((id) => boxById.get(id))
        .filter((b): b is MeasuredBox => b !== undefined)
      if (neighborBoxes.length < 2) continue

      const minEndX = Math.min(...neighborBoxes.map((b) => b.x))
      const maxEndX = Math.max(...neighborBoxes.map((b) => b.x + b.width))
      const avgCx =
        neighborBoxes.reduce((acc, b) => acc + b.x + b.width / 2, 0) / neighborBoxes.length
      const origPhraseCx = phrase.origX + phrase.width / 2

      const minCy = Math.min(...neighborBoxes.map((b) => b.y + b.height / 2))
      const maxCy = Math.max(...neighborBoxes.map((b) => b.y + b.height / 2))
      const endpointsSameRow = maxCy - minCy <= ROW_CLUSTER_TOLERANCE_PX

      if (endpointsSameRow && (origPhraseCx < minEndX - 50 || origPhraseCx > maxEndX + 50)) {
        const maxBottom = Math.max(...neighborBoxes.map((b) => b.y + b.height))
        phrase.x = Math.round((avgCx - phrase.width / 2) * 10) / 10
        phrase.y = Math.round((maxBottom + 36) * 10) / 10
      } else if (anyConceptShifted) {
        const origMinX = Math.min(...neighborBoxes.map((b) => b.origX))
        const origMaxX = Math.max(...neighborBoxes.map((b) => b.origX + b.width))
        if (origPhraseCx >= origMinX - 48 && origPhraseCx <= origMaxX + 48) {
          phrase.x = Math.round((avgCx - phrase.width / 2) * 10) / 10
        }
      }
    }
  }

  // Pass 1c: Resolve overlaps among linking phrases on each phrase row.
  const phraseRows = clusterByRow(phraseBoxesOnly)
  for (const row of phraseRows) {
    if (row.length <= 1) continue
    row.sort((a, b) => a.x - b.x)
    const desiredMeanCenterX =
      row.reduce((acc, item) => acc + item.x + item.width / 2, 0) / row.length
    let rowShifted = false
    for (let i = 1; i < row.length; i += 1) {
      const prev = row[i - 1]
      const curr = row[i]
      const minX = prev.x + prev.width + requiredHorizontalGap(prev, curr)
      if (curr.x < minX) {
        curr.x = minX
        rowShifted = true
      }
    }
    if (rowShifted) {
      const newMeanCenterX =
        row.reduce((acc, item) => acc + item.x + item.width / 2, 0) / row.length
      const deltaX = desiredMeanCenterX - newMeanCenterX
      for (const item of row) {
        item.x = Math.round((item.x + deltaX) * 10) / 10
      }
    }
  }

  // Pass 1d: Snap cross-level 1:1 main-grid linking phrases onto the exact straight ray
  // between their source and target centers (trying t=0.50 first, then staggered points
  // along the same ray) so propositions stay razor-straight and collinear without elbows.
  if (neighborsByPhrase.size > 0) {
    const isClearAt = (
      phraseId: string,
      candX: number,
      candY: number,
      w: number,
      h: number,
      otherBoxes: readonly MeasuredBox[],
      clearance: number
    ): boolean => {
      for (const other of otherBoxes) {
        if (other.id === phraseId) continue
        const ox = Math.min(candX + w, other.x + other.width) - Math.max(candX, other.x) + clearance
        const oy =
          Math.min(candY + h, other.y + other.height) - Math.max(candY, other.y) + clearance
        if (ox > 0 && oy > 0) return false
      }
      return true
    }

    const rayCandidates = [0.5, 0.56, 0.44, 0.62, 0.38, 0.68, 0.32]
    const crossLevelPhrases: Array<{ phrase: MeasuredBox; a: MeasuredBox; b: MeasuredBox }> = []

    for (const phrase of phraseBoxesOnly) {
      if (bidirectionalPhraseIds.has(phrase.id)) continue
      const neighborIds = neighborsByPhrase.get(phrase.id)
      if (!neighborIds || neighborIds.length !== 2) continue
      const a = boxById.get(neighborIds[0])
      const b = boxById.get(neighborIds[1])
      if (!a || !b) continue
      const aCy = a.y + a.height / 2
      const bCy = b.y + b.height / 2
      if (Math.abs(bCy - aCy) <= 36) continue

      // Keep outer-corridor bypass phrases outside the main bounding span untouched.
      const minSpanX = Math.min(a.x, b.x) - 48
      const maxSpanX = Math.max(a.x + a.width, b.x + b.width) + 48
      const origCx = phrase.origX + phrase.width / 2
      if (origCx < minSpanX || origCx > maxSpanX) continue

      crossLevelPhrases.push({ phrase, a, b })
    }

    crossLevelPhrases.sort((left, right) => {
      const lMid = (left.a.x + left.a.width / 2 + left.b.x + left.b.width / 2) / 2
      const rMid = (right.a.x + right.a.width / 2 + right.b.x + right.b.width / 2) / 2
      return lMid - rMid
    })

    for (const { phrase, a, b } of crossLevelPhrases) {
      const aCx = a.x + a.width / 2
      const aCy = a.y + a.height / 2
      const bCx = b.x + b.width / 2
      const bCy = b.y + b.height / 2
      const currentPiercings = countPhraseRayPiercings(
        phrase.x + phrase.width / 2,
        phrase.y + phrase.height / 2,
        a,
        b,
        nonFocusConceptBoxes
      )
      for (const t of rayCandidates) {
        const candX = Math.round((aCx + t * (bCx - aCx) - phrase.width / 2) * 10) / 10
        const candY = Math.round((aCy + t * (bCy - aCy) - phrase.height / 2) * 10) / 10
        if (
          !isClearAt(phrase.id, candX, candY, phrase.width, phrase.height, conceptBoxesOnly, 14)
        ) {
          continue
        }
        if (!isClearAt(phrase.id, candX, candY, phrase.width, phrase.height, phraseBoxesOnly, 16)) {
          continue
        }
        // Never snap an obstacle-avoiding pocket back onto a ray that pierces an unrelated box.
        const candPiercings = countPhraseRayPiercings(
          candX + phrase.width / 2,
          candY + phrase.height / 2,
          a,
          b,
          nonFocusConceptBoxes
        )
        if (candPiercings > currentPiercings) {
          continue
        }
        phrase.x = candX
        phrase.y = candY
        break
      }
    }
  }

  // Center the focus-question banner over the real measured root concept box.
  alignFocusOverRoot()

  // Pass 2: Final 2D pairwise safety sweep for any remaining cross-row overlaps.
  for (let pass = 0; pass < 3; pass += 1) {
    let anyMoved = false
    for (let i = 0; i < boxes.length; i += 1) {
      for (let j = i + 1; j < boxes.length; j += 1) {
        const a = boxes[i]
        const b = boxes[j]
        const overlapX =
          Math.min(a.x + a.width, b.x + b.width) - Math.max(a.x, b.x) + PAIRWISE_CLEARANCE_PX
        const overlapY =
          Math.min(a.y + a.height, b.y + b.height) - Math.max(a.y, b.y) + PAIRWISE_CLEARANCE_PX
        if (overlapX <= 0 || overlapY <= 0) continue

        anyMoved = true
        const aCx = a.x + a.width / 2
        const bCx = b.x + b.width / 2
        const aCy = a.y + a.height / 2
        const bCy = b.y + b.height / 2

        if (overlapX <= overlapY) {
          const push = overlapX / 2 + 1
          if (aCx <= bCx) {
            a.x = Math.round((a.x - push) * 10) / 10
            b.x = Math.round((b.x + push) * 10) / 10
          } else {
            a.x = Math.round((a.x + push) * 10) / 10
            b.x = Math.round((b.x - push) * 10) / 10
          }
        } else {
          const push = overlapY / 2 + 1
          if (a.isFocus) {
            b.y = Math.round((b.y + overlapY + 2) * 10) / 10
          } else if (b.isFocus) {
            a.y = Math.round((a.y + overlapY + 2) * 10) / 10
          } else if (aCy <= bCy) {
            a.y = Math.round((a.y - push) * 10) / 10
            b.y = Math.round((b.y + push) * 10) / 10
          } else {
            a.y = Math.round((a.y + push) * 10) / 10
            b.y = Math.round((b.y - push) * 10) / 10
          }
        }
      }
    }
    if (!anyMoved) break
  }

  // Re-lock focus banner centering over root after any Pass-2 micro-shifts.
  alignFocusOverRoot()

  return boxes
    .filter((b) => Math.abs(b.x - b.origX) > 0.5 || Math.abs(b.y - b.origY) > 0.5)
    .map((b) => ({ id: b.id, x: b.x, y: b.y }))
}
