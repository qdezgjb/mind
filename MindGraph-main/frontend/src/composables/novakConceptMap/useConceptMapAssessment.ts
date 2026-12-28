/**
 * State controller and left/right blank-space callout geometry engine for
 * Novak Concept Map Automated Assessment (「概念图自动评分」).
 *
 * Calls POST /api/novak-concept-map/assess, drives the left complete analysis
 * panel, and positions non-overlapping callout cards with smooth Bézier arrows
 * in the left/right blank margins of the canvas without mutating diagramStore.data.
 */
import { computed, ref } from 'vue'

import { eventBus } from '@/composables/core/useEventBus'
import { useLanguage } from '@/composables/core/useLanguage'
import { useNotifications } from '@/composables/core/useNotifications'
import { resolvePaintDiagramSession } from '@/composables/diagram/useDiagramSession'
import { useOrgCustomLlm } from '@/composables/llm/useOrgCustomLlm'
import { canvasRunModel } from '@/config/canvasLlmMenu'
import { useAuthStore } from '@/stores/auth'
import { useLLMResultsStore } from '@/stores/llmResults'
import { useSavedDiagramsStore } from '@/stores/savedDiagrams'
import { authFetch } from '@/utils/api'

export type AssessmentSeverity = 'error' | 'warning'
export type AssessmentVerdict = 'accurate' | 'improvable' | 'misconception'

export interface AssessmentDimensionScore {
  score: number
  max: number
  summary: string
}

export interface AssessmentTopologyProfile {
  kinchin_class: 'Net' | 'Spoke' | 'Chain' | 'Fragmented'
  canas_topological_level: number
  concept_count: number
  proposition_count: number
  hierarchy_depth: number
  cross_link_count: number
  dynamic_proposition_ratio: number
  isolated_node_count: number
  misconception_count?: number
  improvable_count?: number
  accurate_count?: number
}

export interface AssessmentPropositionDiagnostic {
  id: string
  index: number
  source_node_id: string
  phrase_node_id: string | null
  target_node_id: string
  anchor_node_id: string
  edge_ids: string[]
  statement: string
  is_cross_link: boolean
  accuracy_score: number
  verdict: AssessmentVerdict
  is_dynamic: boolean
  issue_type: string
  short_title: string
  problem: string
  suggestion: string
}

export interface AssessmentCanvasCallout {
  id: string
  anchor_node_id: string
  related_node_ids: string[]
  edge_ids: string[]
  severity: AssessmentSeverity
  category: 'proposition' | 'structure' | 'linking'
  short_title: string
  statement: string
  problem: string
  suggestion: string
}

export interface AssessmentMissingConcept {
  concept: string
  reason: string
  attach_to: string
}

export interface AssessmentSuggestedCrossLink {
  from_concept: string
  to_concept: string
  suggestion: string
}

export interface ConceptMapAssessmentReport {
  assessment_version: string
  language: string
  focus_question: string
  domain: string
  inferred_grade: string
  content_summary: string
  overall_score: number
  grade: { code: string; label: string }
  novak_classic_score: number
  topology_profile: AssessmentTopologyProfile
  dimension_scores: {
    propositional_accuracy: AssessmentDimensionScore
    focus_coverage: AssessmentDimensionScore
    hierarchical_structure: AssessmentDimensionScore
    cross_link_integration: AssessmentDimensionScore
    linking_phrase_quality: AssessmentDimensionScore
  }
  proposition_diagnostics: AssessmentPropositionDiagnostic[]
  canvas_callouts: AssessmentCanvasCallout[]
  missing_key_concepts: AssessmentMissingConcept[]
  suggested_cross_links: AssessmentSuggestedCrossLink[]
  strengths: string[]
  priority_improvements: string[]
  llm_used: boolean
}

export interface AssessmentRectMetrics {
  left: number
  top: number
  width: number
  height: number
}

export type CalloutSide = 'left' | 'right' | 'bottom' | 'top'

export interface ComputedCalloutLayout {
  callout: AssessmentCanvasCallout
  side: CalloutSide
  cardLeft: number
  cardTop: number
  cardWidth: number
  cardHeight: number
  showArrow: boolean
  arrowPath: string
  anchorPoint: { x: number; y: number }
  tipPoint: { x: number; y: number }
  tipAngleDeg: number
}

const DEFAULT_CALLOUT_WIDTH = 304
const DEFAULT_CALLOUT_HEIGHT = 132
const CALLOUT_EDGE_MARGIN = 14
const CALLOUT_EXTERIOR_GAP = 54
const CALLOUT_BOTTOM_GAP = 42
const CALLOUT_STACK_GAP = 16
const CALLOUT_TOP_MARGIN = 18
const CALLOUT_BOTTOM_MARGIN = 22
const CALLOUT_BAND_PAD_Y = 54
const CALLOUT_ARROW_TIP_INSET = 10

function clamp(value: number, min: number, max: number): number {
  if (max < min) return min
  return Math.max(min, Math.min(max, value))
}

interface PositionedSideItem {
  callout: AssessmentCanvasCallout
  anchorRect: AssessmentRectMetrics
  anchorCenterY: number
  width: number
  height: number
  top: number
}

function resolveVerticalStack(
  items: PositionedSideItem[],
  containerHeight: number
): PositionedSideItem[] {
  if (items.length === 0) return []
  const sorted = [...items].sort((a, b) => a.anchorCenterY - b.anchorCenterY)
  const minTop = CALLOUT_TOP_MARGIN
  const maxBottom = Math.max(minTop + 80, containerHeight - CALLOUT_BOTTOM_MARGIN)

  for (const item of sorted) {
    item.top = clamp(item.anchorCenterY - item.height / 2, minTop, maxBottom - item.height)
  }

  // Forward pass: push overlapping cards downward.
  for (let i = 1; i < sorted.length; i += 1) {
    const prev = sorted[i - 1]
    const cur = sorted[i]
    const minAllowed = prev.top + prev.height + CALLOUT_STACK_GAP
    if (cur.top < minAllowed) {
      cur.top = minAllowed
    }
  }

  // Backward pass: if bottom card overflows container, pull the stack upward cleanly.
  const last = sorted[sorted.length - 1]
  if (last.top + last.height > maxBottom) {
    last.top = Math.max(minTop, maxBottom - last.height)
    for (let i = sorted.length - 2; i >= 0; i -= 1) {
      const next = sorted[i + 1]
      const cur = sorted[i]
      const maxAllowed = next.top - CALLOUT_STACK_GAP - cur.height
      if (cur.top > maxAllowed) {
        cur.top = Math.max(minTop, maxAllowed)
      }
    }
  }

  return sorted
}

function inferDynamicCalloutSide(
  cardLeft: number,
  cardTop: number,
  cardWidth: number,
  cardHeight: number,
  anchorRect: AssessmentRectMetrics
): CalloutSide {
  if (cardTop >= anchorRect.top + anchorRect.height - 6) return 'bottom'
  if (cardTop + cardHeight <= anchorRect.top + 6) return 'top'
  const cardCenterX = cardLeft + cardWidth / 2
  const anchorCenterX = anchorRect.left + anchorRect.width / 2
  return cardCenterX <= anchorCenterX ? 'left' : 'right'
}

function buildCalloutConnector(
  side: CalloutSide,
  cardLeft: number,
  cardTop: number,
  cardWidth: number,
  cardHeight: number,
  anchorRect: AssessmentRectMetrics,
  allRects: Map<string, AssessmentRectMetrics>,
  anchorNodeId: string,
  diagramCenterY: number,
  diagramCenterX: number
): {
  showArrow: boolean
  arrowPath: string
  anchorPoint: { x: number; y: number }
  tipPoint: { x: number; y: number }
  tipAngleDeg: number
} {
  const anchorCenterX = anchorRect.left + anchorRect.width / 2
  const anchorCenterY = anchorRect.top + anchorRect.height / 2

  let startX: number
  let startY: number
  let tipX: number
  let tipY: number
  let cp1X: number
  let cp1Y: number
  let cp2X: number
  let cp2Y: number

  if (side === 'bottom' || side === 'top') {
    const isBottom = side === 'bottom'
    startX = clamp(anchorCenterX, cardLeft + 34, cardLeft + cardWidth - 34)
    startY = isBottom ? cardTop : cardTop + cardHeight
    tipX = anchorCenterX
    tipY = isBottom
      ? anchorRect.top + anchorRect.height + CALLOUT_ARROW_TIP_INSET
      : anchorRect.top - CALLOUT_ARROW_TIP_INSET

    const verticalSpan = isBottom ? startY - tipY : tipY - startY
    const vDir = isBottom ? -1 : 1
    const dx = tipX - startX
    if (verticalSpan < 14) {
      return {
        showArrow: false,
        arrowPath: '',
        anchorPoint: { x: startX, y: startY },
        tipPoint: { x: tipX, y: tipY },
        tipAngleDeg: 0,
      }
    }

    if (Math.abs(dx) >= 24) {
      // Smooth S-curve sweep vertically into the target node.
      cp1X = startX
      cp1Y = startY + vDir * verticalSpan * 0.48
      cp2X = tipX + (startX - tipX) * 0.22
      cp2Y = tipY - vDir * verticalSpan * 0.34
    } else {
      // Nearly vertically aligned: add a gentle lateral bow so it stays a silky curve.
      const bowSign = anchorCenterX <= diagramCenterX ? -1 : 1
      const bow = clamp(verticalSpan * 0.28, 22, 46)
      cp1X = startX + bowSign * bow
      cp1Y = startY + vDir * verticalSpan * 0.38
      cp2X = tipX + bowSign * (bow * 0.72)
      cp2Y = tipY - vDir * verticalSpan * 0.32
    }
  } else {
    startX = side === 'left' ? cardLeft + cardWidth : cardLeft
    // Anchor flush on card side near upper-middle (same refined proportion as HanddrawnFocusQuestionPrompt).
    startY = clamp(
      cardTop + Math.min(54, Math.round(cardHeight * 0.4)),
      cardTop + 22,
      cardTop + cardHeight - 22
    )
    const dir = side === 'left' ? 1 : -1

    tipX =
      side === 'left'
        ? anchorRect.left - CALLOUT_ARROW_TIP_INSET
        : anchorRect.left + anchorRect.width + CALLOUT_ARROW_TIP_INSET
    tipY = anchorCenterY

    // Detect whether another concept/phrase node lies along the horizontal span between card & target.
    const spanMinX = Math.min(startX, tipX)
    const spanMaxX = Math.max(startX, tipX)
    const spanMinY = Math.min(startY, tipY) - 18
    const spanMaxY = Math.max(startY, tipY) + 18
    let hasBlockingNeighbor = false
    for (const [id, r] of allRects.entries()) {
      if (id === anchorNodeId) continue
      const rx2 = r.left + r.width
      const ry2 = r.top + r.height
      if (rx2 > spanMinX + 8 && r.left < spanMaxX - 8 && ry2 > spanMinY && r.top < spanMaxY) {
        hasBlockingNeighbor = true
        break
      }
    }

    const rawHorizSpan = side === 'left' ? tipX - startX : startX - tipX
    if (rawHorizSpan < 18) {
      // Card is close horizontally (tight viewport): route smoothly into top or bottom of the node.
      const fromAbove = startY < anchorCenterY
      tipX = anchorCenterX
      tipY = fromAbove
        ? anchorRect.top - CALLOUT_ARROW_TIP_INSET
        : anchorRect.top + anchorRect.height + CALLOUT_ARROW_TIP_INSET
      cp1X = startX + dir * 36
      cp1Y = startY
      cp2X = tipX
      cp2Y = tipY + (fromAbove ? -34 : 34)
    } else if (hasBlockingNeighbor) {
      // Target sits inside the map behind sibling nodes: swoop gracefully over or under the row.
      const archAbove = anchorCenterY <= diagramCenterY
      const archSign = archAbove ? -1 : 1
      tipX = anchorCenterX
      tipY = archAbove
        ? anchorRect.top - CALLOUT_ARROW_TIP_INSET
        : anchorRect.top + anchorRect.height + CALLOUT_ARROW_TIP_INSET
      const dx = Math.abs(tipX - startX)
      const archHeight = clamp(dx * 0.24, 48, 92)
      cp1X = startX + dir * dx * 0.42
      cp1Y = startY + archSign * archHeight
      cp2X = tipX - dir * dx * 0.14
      cp2Y = tipY + archSign * Math.max(36, archHeight * 0.72)
    } else {
      // Clear exterior span beside the node: silky cubic Bézier sweep (never a flat straight line).
      const dy = tipY - startY
      if (Math.abs(dy) >= 24) {
        // Natural S-curve sweep modeled directly on HanddrawnFocusQuestionPrompt.
        cp1X = startX + dir * rawHorizSpan * 0.48
        cp1Y = startY
        cp2X = tipX - dir * rawHorizSpan * 0.34
        cp2Y = tipY + (startY - tipY) * 0.22
      } else {
        // Nearly level: add a graceful single-sweep arch so the pointer is unmistakably curved.
        const archSign = anchorCenterY <= diagramCenterY ? -1 : 1
        const archLift = clamp(rawHorizSpan * 0.3, 28, 56)
        cp1X = startX + dir * rawHorizSpan * 0.38
        cp1Y = startY + archSign * archLift
        cp2X = tipX - dir * rawHorizSpan * 0.32
        cp2Y = tipY + archSign * (archLift * 0.72)
      }
    }
  }

  const dist = Math.hypot(tipX - startX, tipY - startY)
  if (dist < 16) {
    return {
      showArrow: false,
      arrowPath: '',
      anchorPoint: { x: startX, y: startY },
      tipPoint: { x: tipX, y: tipY },
      tipAngleDeg: 0,
    }
  }

  const tangentX = tipX - cp2X
  const tangentY = tipY - cp2Y
  const angleRad =
    Math.hypot(tangentX, tangentY) > 0.5
      ? Math.atan2(tangentY, tangentX)
      : Math.atan2(tipY - startY, tipX - startX)

  const arrowPath = `M ${startX.toFixed(1)} ${startY.toFixed(1)} C ${cp1X.toFixed(1)} ${cp1Y.toFixed(1)}, ${cp2X.toFixed(1)} ${cp2Y.toFixed(1)}, ${tipX.toFixed(1)} ${tipY.toFixed(1)}`
  return {
    showArrow: true,
    arrowPath,
    anchorPoint: { x: startX, y: startY },
    tipPoint: { x: tipX, y: tipY },
    tipAngleDeg: Math.round(((angleRad * 180) / Math.PI) * 10) / 10,
  }
}

/**
 * Compute the lowest node bottom edge overlapping a bottom-callout card's horizontal span,
 * ensuring bottom callout cards never collide with any node in the concept map.
 */
function resolveColumnBottomEdge(
  cardLeft: number,
  cardWidth: number,
  anchorRect: AssessmentRectMetrics,
  allRects: Map<string, AssessmentRectMetrics>
): number {
  const bandLeft = cardLeft - 14
  const bandRight = cardLeft + cardWidth + 14
  let maxBottom = anchorRect.top + anchorRect.height
  for (const r of allRects.values()) {
    const rRight = r.left + r.width
    if (rRight >= bandLeft && r.left <= bandRight && r.top >= anchorRect.top - 16) {
      maxBottom = Math.max(maxBottom, r.top + r.height)
    }
  }
  return maxBottom
}

/**
 * Compute the local exterior left/right contour of the concept map around a card's vertical band.
 * Keeps each callout close to its target node while guaranteeing it stays strictly outside the map.
 */
function resolveRowExteriorBounds(
  cardTop: number,
  cardHeight: number,
  anchorRect: AssessmentRectMetrics,
  allRects: Map<string, AssessmentRectMetrics>,
  diagramBounds: AssessmentRectMetrics
): { exteriorLeft: number; exteriorRight: number } {
  const bandTop = cardTop - CALLOUT_BAND_PAD_Y
  const bandBottom = cardTop + cardHeight + CALLOUT_BAND_PAD_Y
  let minLeft = anchorRect.left
  let maxRight = anchorRect.left + anchorRect.width
  let matchedAny = false

  for (const r of allRects.values()) {
    const rBottom = r.top + r.height
    if (rBottom >= bandTop && r.top <= bandBottom) {
      minLeft = Math.min(minLeft, r.left)
      maxRight = Math.max(maxRight, r.left + r.width)
      matchedAny = true
    }
  }

  if (!matchedAny) {
    return {
      exteriorLeft: diagramBounds.left,
      exteriorRight: diagramBounds.left + diagramBounds.width,
    }
  }
  return { exteriorLeft: minLeft, exteriorRight: maxRight }
}

/**
 * Pure layout solver placing assessment callout cards neatly around the left,
 * right, and bottom exterior margins of the concept map with non-overlapping
 * stacking, user-dragged custom offsets, and silky curved Bézier pointers.
 */
export function computeAssessmentCalloutLayouts(params: {
  callouts: AssessmentCanvasCallout[]
  anchorRects: Map<string, AssessmentRectMetrics>
  diagramBounds: AssessmentRectMetrics
  containerSize: { width: number; height: number }
  cardSizes?: Map<string, { width: number; height: number }>
  leftSafeInset?: number
  customOffsets?: Map<string, { dx: number; dy: number }>
}): ComputedCalloutLayout[] {
  const {
    callouts,
    anchorRects,
    diagramBounds,
    containerSize,
    cardSizes,
    leftSafeInset,
    customOffsets,
  } = params
  if (callouts.length === 0 || containerSize.width < 360 || containerSize.height < 220) {
    return []
  }

  const minLeftEdge = Math.max(CALLOUT_EDGE_MARGIN, leftSafeInset ?? CALLOUT_EDGE_MARGIN)
  const diagramCenterX = diagramBounds.left + diagramBounds.width / 2
  const diagramCenterY = diagramBounds.top + diagramBounds.height / 2

  const leftItems: PositionedSideItem[] = []
  const rightItems: PositionedSideItem[] = []
  const bottomItems: Array<PositionedSideItem & { cardLeft: number; cardTop: number }> = []
  const results: ComputedCalloutLayout[] = []

  for (const callout of callouts) {
    const anchorRect =
      anchorRects.get(callout.anchor_node_id) ??
      callout.related_node_ids.map((id) => anchorRects.get(id)).find((r) => r !== undefined)
    if (!anchorRect || anchorRect.width < 1 || anchorRect.height < 1) continue

    const size = cardSizes?.get(callout.id)
    const width = size && size.width > 40 ? size.width : DEFAULT_CALLOUT_WIDTH
    const height = size && size.height > 40 ? size.height : DEFAULT_CALLOUT_HEIGHT
    const anchorCenterX = anchorRect.left + anchorRect.width / 2
    const anchorCenterY = anchorRect.top + anchorRect.height / 2

    // If user manually dragged this callout card, honor its exact anchor-relative position
    // and dynamically route the curved pointer from the nearest card edge.
    const customOffset = customOffsets?.get(callout.id)
    if (customOffset) {
      const cardLeft = clamp(
        anchorRect.left + customOffset.dx,
        CALLOUT_EDGE_MARGIN,
        Math.max(CALLOUT_EDGE_MARGIN, containerSize.width - width - CALLOUT_EDGE_MARGIN)
      )
      const cardTop = clamp(
        anchorRect.top + customOffset.dy,
        CALLOUT_TOP_MARGIN,
        Math.max(CALLOUT_TOP_MARGIN, containerSize.height - height - CALLOUT_BOTTOM_MARGIN)
      )
      const dynSide = inferDynamicCalloutSide(cardLeft, cardTop, width, height, anchorRect)
      const connector = buildCalloutConnector(
        dynSide,
        cardLeft,
        cardTop,
        width,
        height,
        anchorRect,
        anchorRects,
        callout.anchor_node_id,
        diagramCenterY,
        diagramCenterX
      )
      results.push({
        callout,
        side: dynSide,
        cardLeft,
        cardTop,
        cardWidth: width,
        cardHeight: height,
        ...connector,
      })
      continue
    }

    const item: PositionedSideItem = {
      callout,
      anchorRect,
      anchorCenterY,
      width,
      height,
      top: 0,
    }

    // Lower-middle nodes (such as bottom-center linking phrases/concepts) fit much more naturally
    // in the open space below the concept map rather than stretching an arrow across half the map.
    const relX = (anchorCenterX - diagramBounds.left) / Math.max(diagramBounds.width, 1)
    const relY = (anchorCenterY - diagramBounds.top) / Math.max(diagramBounds.height, 1)
    if (relY >= 0.58 && relX >= 0.25 && relX <= 0.75 && bottomItems.length < 2) {
      const maxCardLeft = Math.max(minLeftEdge, containerSize.width - width - CALLOUT_EDGE_MARGIN)
      const candLeft = clamp(anchorCenterX - width / 2, minLeftEdge, maxCardLeft)
      const colBottom = resolveColumnBottomEdge(candLeft, width, anchorRect, anchorRects)
      const candTop = colBottom + CALLOUT_BOTTOM_GAP
      if (candTop + height <= containerSize.height - CALLOUT_BOTTOM_MARGIN) {
        bottomItems.push({ ...item, cardLeft: candLeft, cardTop: candTop })
        continue
      }
    }

    if (anchorCenterX < diagramCenterX) {
      leftItems.push(item)
    } else {
      rightItems.push(item)
    }
  }

  // Rebalance softly so 3-4 callouts distribute nicely across left & right blank margins.
  while (
    leftItems.length >= 3 &&
    rightItems.length < 2 &&
    leftItems.length - rightItems.length >= 2
  ) {
    leftItems.sort((a, b) => b.anchorRect.left - a.anchorRect.left)
    const moved = leftItems.shift()
    if (moved) rightItems.push(moved)
  }
  while (
    rightItems.length >= 3 &&
    leftItems.length < 2 &&
    rightItems.length - leftItems.length >= 2
  ) {
    rightItems.sort((a, b) => a.anchorRect.left - b.anchorRect.left)
    const moved = rightItems.shift()
    if (moved) leftItems.push(moved)
  }

  const placedLeft = resolveVerticalStack(leftItems, containerSize.height)
  const placedRight = resolveVerticalStack(rightItems, containerSize.height)

  for (const item of placedLeft) {
    const { exteriorLeft } = resolveRowExteriorBounds(
      item.top,
      item.height,
      item.anchorRect,
      anchorRects,
      diagramBounds
    )
    const idealLeft = exteriorLeft - item.width - CALLOUT_EXTERIOR_GAP
    const cardLeft = clamp(
      idealLeft,
      minLeftEdge,
      Math.max(minLeftEdge, containerSize.width - item.width - CALLOUT_EDGE_MARGIN)
    )
    const connector = buildCalloutConnector(
      'left',
      cardLeft,
      item.top,
      item.width,
      item.height,
      item.anchorRect,
      anchorRects,
      item.callout.anchor_node_id,
      diagramCenterY,
      diagramCenterX
    )
    results.push({
      callout: item.callout,
      side: 'left',
      cardLeft,
      cardTop: item.top,
      cardWidth: item.width,
      cardHeight: item.height,
      ...connector,
    })
  }

  for (const item of placedRight) {
    const { exteriorRight } = resolveRowExteriorBounds(
      item.top,
      item.height,
      item.anchorRect,
      anchorRects,
      diagramBounds
    )
    const idealRight = exteriorRight + CALLOUT_EXTERIOR_GAP
    const cardLeft = clamp(
      idealRight,
      minLeftEdge,
      Math.max(minLeftEdge, containerSize.width - item.width - CALLOUT_EDGE_MARGIN)
    )
    const connector = buildCalloutConnector(
      'right',
      cardLeft,
      item.top,
      item.width,
      item.height,
      item.anchorRect,
      anchorRects,
      item.callout.anchor_node_id,
      diagramCenterY,
      diagramCenterX
    )
    results.push({
      callout: item.callout,
      side: 'right',
      cardLeft,
      cardTop: item.top,
      cardWidth: item.width,
      cardHeight: item.height,
      ...connector,
    })
  }

  // Place bottom-exterior cards horizontally without overlap.
  if (bottomItems.length > 0) {
    bottomItems.sort((a, b) => a.cardLeft - b.cardLeft)
    for (let i = 1; i < bottomItems.length; i += 1) {
      const prev = bottomItems[i - 1]
      const cur = bottomItems[i]
      const minAllowed = prev.cardLeft + prev.width + CALLOUT_STACK_GAP
      if (cur.cardLeft < minAllowed) {
        cur.cardLeft = minAllowed
      }
    }
    const last = bottomItems[bottomItems.length - 1]
    const maxRightEdge = containerSize.width - CALLOUT_EDGE_MARGIN
    if (last.cardLeft + last.width > maxRightEdge) {
      last.cardLeft = Math.max(minLeftEdge, maxRightEdge - last.width)
      for (let i = bottomItems.length - 2; i >= 0; i -= 1) {
        const cur = bottomItems[i]
        const next = bottomItems[i + 1]
        const maxAllowed = next.cardLeft - CALLOUT_STACK_GAP - cur.width
        if (cur.cardLeft > maxAllowed) {
          cur.cardLeft = Math.max(minLeftEdge, maxAllowed)
        }
      }
    }

    for (const item of bottomItems) {
      const colBottom = resolveColumnBottomEdge(
        item.cardLeft,
        item.width,
        item.anchorRect,
        anchorRects
      )
      const cardTop = clamp(
        colBottom + CALLOUT_BOTTOM_GAP,
        CALLOUT_TOP_MARGIN,
        Math.max(CALLOUT_TOP_MARGIN, containerSize.height - item.height - CALLOUT_BOTTOM_MARGIN)
      )
      const connector = buildCalloutConnector(
        'bottom',
        item.cardLeft,
        cardTop,
        item.width,
        item.height,
        item.anchorRect,
        anchorRects,
        item.callout.anchor_node_id,
        diagramCenterY,
        diagramCenterX
      )
      results.push({
        callout: item.callout,
        side: 'bottom',
        cardLeft: item.cardLeft,
        cardTop,
        cardWidth: item.width,
        cardHeight: item.height,
        ...connector,
      })
    }
  }

  return results
}

// ---------------------------------------------------------------------------
// Module-level reactive session state
// ---------------------------------------------------------------------------

const isOpen = ref(false)
const isLoading = ref(false)
const errorMessage = ref('')
const report = ref<ConceptMapAssessmentReport | null>(null)
const previousScore = ref<number | null>(null)
const showCallouts = ref(true)
const dismissedCalloutIds = ref<Set<string>>(new Set())
const customCalloutOffsets = ref<Map<string, { dx: number; dy: number }>>(new Map())
const activeCalloutId = ref<string | null>(null)
let activeController: AbortController | null = null

export function closeConceptMapAssessmentPanel(): void {
  activeController?.abort()
  activeController = null
  isLoading.value = false
  isOpen.value = false
  activeCalloutId.value = null
}

export function resetConceptMapAssessmentSession(): void {
  activeController?.abort()
  activeController = null
  isLoading.value = false
  isOpen.value = false
  errorMessage.value = ''
  report.value = null
  previousScore.value = null
  dismissedCalloutIds.value = new Set()
  customCalloutOffsets.value = new Map()
  activeCalloutId.value = null
}

export function useConceptMapAssessment() {
  const authStore = useAuthStore()
  const llmResultsStore = useLLMResultsStore()
  const savedDiagramsStore = useSavedDiagramsStore()
  const { customLlmEnabled } = useOrgCustomLlm()
  const { currentLanguage } = useLanguage()
  const notify = useNotifications()

  const visibleCallouts = computed<AssessmentCanvasCallout[]>(() => {
    if (!isOpen.value || !showCallouts.value || !report.value) return []
    return report.value.canvas_callouts.filter((c) => !dismissedCalloutIds.value.has(c.id))
  })

  const scoreDelta = computed<number | null>(() => {
    if (report.value === null || previousScore.value === null) return null
    return Math.round((report.value.overall_score - previousScore.value) * 10) / 10
  })

  /** Quick O(1) lookup of active assessment severity highlight for canvas nodes. */
  const nodeSeverityMap = computed<Map<string, AssessmentSeverity>>(() => {
    const map = new Map<string, AssessmentSeverity>()
    if (!isOpen.value || !showCallouts.value || !report.value) return map
    for (const callout of visibleCallouts.value) {
      const existing = map.get(callout.anchor_node_id)
      if (!existing || callout.severity === 'error') {
        map.set(callout.anchor_node_id, callout.severity)
      }
      if (activeCalloutId.value === callout.id) {
        for (const relId of callout.related_node_ids) {
          const prev = map.get(relId)
          if (!prev || callout.severity === 'error') {
            map.set(relId, callout.severity)
          }
        }
      }
    }
    return map
  })

  function getNodeAssessmentSeverity(nodeId: string): AssessmentSeverity | null {
    return nodeSeverityMap.value.get(nodeId) ?? null
  }

  function isNodeActivelySpotlighted(nodeId: string): boolean {
    if (!activeCalloutId.value || !isOpen.value) return false
    const active = visibleCallouts.value.find((c) => c.id === activeCalloutId.value)
    if (!active) return false
    return active.anchor_node_id === nodeId || active.related_node_ids.includes(nodeId)
  }

  function dismissCallout(calloutId: string): void {
    const next = new Set(dismissedCalloutIds.value)
    next.add(calloutId)
    dismissedCalloutIds.value = next
    if (activeCalloutId.value === calloutId) {
      activeCalloutId.value = null
    }
  }

  function setCalloutOffset(calloutId: string, dx: number, dy: number): void {
    const next = new Map(customCalloutOffsets.value)
    next.set(calloutId, { dx, dy })
    customCalloutOffsets.value = next
  }

  function restoreAllCallouts(): void {
    dismissedCalloutIds.value = new Set()
    customCalloutOffsets.value = new Map()
    showCallouts.value = true
  }

  function focusCalloutOnCanvas(calloutId: string, nodeIds: string[]): void {
    activeCalloutId.value = calloutId
    const validIds = nodeIds.filter(Boolean)
    if (validIds.length > 0) {
      eventBus.emit('view:fit_to_nodes_requested', {
        nodeIds: validIds,
        animate: true,
        duration: 320,
        maxZoom: 1.2,
        padding: 0.45,
        userInitiated: true,
      })
    }
  }

  async function runAssessment(): Promise<boolean> {
    if (isLoading.value) return false
    const diagramStore = resolvePaintDiagramSession()
    const data = diagramStore.data
    if (!data || !Array.isArray(data.nodes) || data.nodes.length === 0) {
      notify.warning(
        currentLanguage.value === 'zh'
          ? '当前画布暂无可评分的概念图内容。'
          : 'No concept map content on canvas to assess.'
      )
      return false
    }

    if (!authStore.isAuthenticated) {
      notify.warningKey('notification.signInToUse')
      return false
    }

    if (report.value !== null) {
      previousScore.value = report.value.overall_score
    }
    errorMessage.value = ''
    isOpen.value = true
    isLoading.value = true
    activeCalloutId.value = null

    activeController?.abort()
    const controller = new AbortController()
    activeController = controller

    try {
      const model = canvasRunModel(llmResultsStore.canvasModelChoice, customLlmEnabled.value)
      const lang = currentLanguage.value === 'zh' || currentLanguage.value === 'zh-tw' ? 'zh' : 'en'
      const body: Record<string, unknown> = {
        spec: {
          type: 'concept_map',
          topic: data.topic ?? '',
          focus_question: data.focus_question ?? '',
          nodes: data.nodes,
          connections: data.connections ?? [],
        },
        language: lang,
        model,
      }
      if (savedDiagramsStore.activeDiagramId) {
        body.diagram_id = savedDiagramsStore.activeDiagramId
      }

      const response = await authFetch('/api/novak-concept-map/assess', {
        method: 'POST',
        body: JSON.stringify(body),
        signal: controller.signal,
      })
      if (!response.ok) {
        const errBody = await response.json().catch(() => ({ detail: `HTTP ${response.status}` }))
        throw new Error(
          typeof errBody.detail === 'string' && errBody.detail.trim()
            ? errBody.detail
            : `HTTP ${response.status}`
        )
      }

      const payload = (await response.json()) as {
        success?: boolean
        report?: ConceptMapAssessmentReport
      }
      if (!payload.success || !payload.report) {
        throw new Error(
          currentLanguage.value === 'zh'
            ? '评分结果解析失败，请稍后重试。'
            : 'Failed to parse assessment report.'
        )
      }

      report.value = payload.report
      dismissedCalloutIds.value = new Set()
      customCalloutOffsets.value = new Map()
      showCallouts.value = true

      // Fit the concept map in the open canvas area to the right of the floating left assessment frame,
      // leaving comfortable room on the left, right, and bottom for floating callout cards.
      const allNodeIds = data.nodes.map((n) => n.id).filter(Boolean)
      if (allNodeIds.length > 0) {
        eventBus.emit('view:fit_to_nodes_requested', {
          nodeIds: allNodeIds,
          animate: true,
          duration: 340,
          padding: { left: 0.36, right: 0.14, top: 0.1, bottom: 0.22 },
          userInitiated: true,
        })
      } else {
        eventBus.emit('view:fit_to_canvas_requested', {
          animate: true,
          userInitiated: true,
        })
      }
      return true
    } catch (error) {
      if (error instanceof Error && error.name === 'AbortError') {
        return false
      }
      const msg = error instanceof Error ? error.message : String(error)
      errorMessage.value =
        currentLanguage.value === 'zh' ? `自动评分失败：${msg}` : `Assessment failed: ${msg}`
      return false
    } finally {
      if (activeController === controller) {
        activeController = null
      }
      isLoading.value = false
    }
  }

  return {
    isOpen,
    isLoading,
    errorMessage,
    report,
    previousScore,
    scoreDelta,
    showCallouts,
    visibleCallouts,
    dismissedCalloutIds,
    customCalloutOffsets,
    activeCalloutId,
    getNodeAssessmentSeverity,
    isNodeActivelySpotlighted,
    setCalloutOffset,
    dismissCallout,
    restoreAllCallouts,
    focusCalloutOnCanvas,
    runAssessment,
    closePanel: closeConceptMapAssessmentPanel,
    resetSession: resetConceptMapAssessmentSession,
  }
}
