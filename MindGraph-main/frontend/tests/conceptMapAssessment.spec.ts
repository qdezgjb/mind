import { describe, expect, it } from 'vitest'

import {
  type AssessmentCanvasCallout,
  type AssessmentRectMetrics,
  computeAssessmentCalloutLayouts,
} from '@/composables/novakConceptMap/useConceptMapAssessment'

function makeCallout(
  id: string,
  anchorId: string,
  severity: 'error' | 'warning' = 'warning'
): AssessmentCanvasCallout {
  return {
    id,
    anchor_node_id: anchorId,
    related_node_ids: [anchorId],
    edge_ids: [],
    severity,
    category: 'proposition',
    short_title: `问题 ${id}`,
    statement: 'A —[导致]→ B',
    problem: '示例问题',
    suggestion: '示例改进建议',
  }
}

describe('computeAssessmentCalloutLayouts', () => {
  it('places left-half anchors outside left contour and right-half anchors outside right contour with curved arrows', () => {
    const anchorRects = new Map<string, AssessmentRectMetrics>([
      ['n_left', { left: 460, top: 200, width: 100, height: 40 }],
      ['n_right', { left: 820, top: 220, width: 100, height: 40 }],
    ])
    const diagramBounds: AssessmentRectMetrics = {
      left: 440,
      top: 100,
      width: 500,
      height: 400,
    }

    const layouts = computeAssessmentCalloutLayouts({
      callouts: [makeCallout('c1', 'n_left', 'error'), makeCallout('c2', 'n_right', 'warning')],
      anchorRects,
      diagramBounds,
      containerSize: { width: 1500, height: 760 },
    })

    expect(layouts).toHaveLength(2)
    const leftLayout = layouts.find((l) => l.callout.id === 'c1')
    const rightLayout = layouts.find((l) => l.callout.id === 'c2')
    expect(leftLayout?.side).toBe('left')
    expect(rightLayout?.side).toBe('right')
    // Left card sits strictly outside n_left; right card sits strictly outside n_right.
    expect((leftLayout?.cardLeft ?? 9999) + (leftLayout?.cardWidth ?? 0)).toBeLessThanOrEqual(460)
    expect(rightLayout?.cardLeft ?? 0).toBeGreaterThanOrEqual(920)
    expect(leftLayout?.showArrow).toBe(true)
    expect(leftLayout?.arrowPath.startsWith('M ')).toBe(true)
    expect(rightLayout?.showArrow).toBe(true)
    expect(rightLayout?.arrowPath.startsWith('M ')).toBe(true)

    // Verify cubic Bézier curve never collapses into a flat straight horizontal line
    const match = leftLayout?.arrowPath.match(
      /^M\s+([-\d.]+)\s+([-\d.]+)\s+C\s+([-\d.]+)\s+([-\d.]+),\s+([-\d.]+)\s+([-\d.]+),\s+([-\d.]+)\s+([-\d.]+)$/
    )
    expect(match).not.toBeNull()
    if (match) {
      const startY = Number(match[2])
      const cp1Y = Number(match[4])
      const cp2Y = Number(match[6])
      const tipY = Number(match[8])
      const maxDeviation = Math.max(Math.abs(cp1Y - startY), Math.abs(cp2Y - tipY))
      expect(maxDeviation).toBeGreaterThan(10)
    }
  })

  it('hugs close to an indented upper-row node while staying outside the map contour', () => {
    const anchorRects = new Map<string, AssessmentRectMetrics>([
      // Upper-left indented node
      ['n_upper_left', { left: 680, top: 180, width: 110, height: 40 }],
      // Bottom-left far-out node (far below the upper card band)
      ['n_bottom_left', { left: 440, top: 580, width: 140, height: 40 }],
      ['n_right', { left: 960, top: 300, width: 110, height: 40 }],
    ])
    const diagramBounds: AssessmentRectMetrics = {
      left: 440,
      top: 120,
      width: 630,
      height: 500,
    }

    const layouts = computeAssessmentCalloutLayouts({
      callouts: [makeCallout('c_upper', 'n_upper_left', 'warning')],
      anchorRects,
      diagramBounds,
      containerSize: { width: 1600, height: 860 },
      leftSafeInset: 260,
    })

    expect(layouts).toHaveLength(1)
    const upper = layouts[0]
    expect(upper.side).toBe('left')
    // Card right edge hugs close to n_upper_left (680) instead of jumping all the way to diagramBounds.left (440)
    expect(upper.cardLeft + upper.cardWidth).toBeGreaterThan(560)
    expect(upper.cardLeft + upper.cardWidth).toBeLessThan(680)
  })

  it('places lower-middle anchors cleanly below the concept map and respects dragged custom offsets', () => {
    const anchorRects = new Map<string, AssessmentRectMetrics>([
      ['n_bottom_mid', { left: 720, top: 460, width: 140, height: 32 }],
      ['n_left_eq', { left: 420, top: 540, width: 200, height: 40 }],
      ['n_right_eq', { left: 960, top: 540, width: 200, height: 40 }],
    ])
    const diagramBounds: AssessmentRectMetrics = {
      left: 420,
      top: 100,
      width: 740,
      height: 480,
    }

    // Auto placement: lower-middle anchor goes to 'bottom' zone right below the node
    const autoLayouts = computeAssessmentCalloutLayouts({
      callouts: [makeCallout('c_bot', 'n_bottom_mid', 'warning')],
      anchorRects,
      diagramBounds,
      containerSize: { width: 1600, height: 860 },
      leftSafeInset: 300,
    })
    expect(autoLayouts).toHaveLength(1)
    expect(autoLayouts[0].side).toBe('bottom')
    expect(autoLayouts[0].cardTop).toBeGreaterThanOrEqual(492)
    expect(autoLayouts[0].showArrow).toBe(true)

    // User drags card above the target node: customOffsets moves card & switches connector to 'top'
    const draggedLayouts = computeAssessmentCalloutLayouts({
      callouts: [makeCallout('c_bot', 'n_bottom_mid', 'warning')],
      anchorRects,
      diagramBounds,
      containerSize: { width: 1600, height: 860 },
      customOffsets: new Map([['c_bot', { dx: -40, dy: -220 }]]),
    })
    expect(draggedLayouts).toHaveLength(1)
    expect(draggedLayouts[0].side).toBe('top')
    expect(draggedLayouts[0].cardTop).toBe(240)
    expect(draggedLayouts[0].showArrow).toBe(true)
  })

  it('stacks multiple callouts vertically without overlap and rebalances crowded sides', () => {
    const anchorRects = new Map<string, AssessmentRectMetrics>([
      ['n1', { left: 310, top: 210, width: 90, height: 36 }],
      ['n2', { left: 320, top: 225, width: 90, height: 36 }],
      ['n3', { left: 340, top: 240, width: 90, height: 36 }],
      ['n4', { left: 420, top: 255, width: 90, height: 36 }],
    ])
    const diagramBounds: AssessmentRectMetrics = {
      left: 300,
      top: 120,
      width: 480,
      height: 360,
    }

    const layouts = computeAssessmentCalloutLayouts({
      callouts: [
        makeCallout('c1', 'n1', 'error'),
        makeCallout('c2', 'n2', 'warning'),
        makeCallout('c3', 'n3', 'warning'),
        makeCallout('c4', 'n4', 'warning'),
      ],
      anchorRects,
      diagramBounds,
      containerSize: { width: 1200, height: 820 },
    })

    expect(layouts).toHaveLength(4)
    const leftCards = layouts.filter((l) => l.side === 'left').sort((a, b) => a.cardTop - b.cardTop)
    const rightCards = layouts
      .filter((l) => l.side === 'right')
      .sort((a, b) => a.cardTop - b.cardTop)

    // 4 items all on the left side should rebalance at least 1 card to the empty right side.
    expect(rightCards.length).toBeGreaterThanOrEqual(1)

    // No vertical overlap among cards on the same side.
    for (let i = 1; i < leftCards.length; i += 1) {
      expect(leftCards[i].cardTop).toBeGreaterThanOrEqual(
        leftCards[i - 1].cardTop + leftCards[i - 1].cardHeight
      )
    }
  })

  it('returns empty array when container is too small or callouts are empty', () => {
    const diagramBounds: AssessmentRectMetrics = { left: 50, top: 50, width: 200, height: 200 }
    expect(
      computeAssessmentCalloutLayouts({
        callouts: [],
        anchorRects: new Map(),
        diagramBounds,
        containerSize: { width: 1200, height: 800 },
      })
    ).toEqual([])
    expect(
      computeAssessmentCalloutLayouts({
        callouts: [makeCallout('c1', 'n1')],
        anchorRects: new Map([['n1', { left: 100, top: 100, width: 80, height: 30 }]]),
        diagramBounds,
        containerSize: { width: 300, height: 800 },
      })
    ).toEqual([])
  })
})
