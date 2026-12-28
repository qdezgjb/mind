import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import {
  buildNovakStreamRevealPlan,
  prepareConceptMapStreamReveal,
  resetConceptMapStreamReveal,
  skipConceptMapStreamReveal,
  startConceptMapStreamRevealPlayback,
  togglePauseConceptMapStreamReveal,
  useNovakConceptMapStreamReveal,
} from '@/composables/novakConceptMap/useNovakConceptMapStreamReveal'
import type { Connection, DiagramNode } from '@/types'

function makeConcept(
  id: string,
  text: string,
  level: number,
  x: number,
  y: number,
  role: 'root' | 'concept' | 'example' = level === 0 ? 'root' : 'concept'
): DiagramNode {
  return {
    id,
    type: 'branch',
    text,
    position: { x, y },
    data: { novakRole: role, level },
  }
}

function makePhrase(
  id: string,
  text: string,
  x: number,
  y: number,
  isCrossLink = false
): DiagramNode {
  return {
    id,
    type: 'linking_phrase',
    text,
    position: { x, y },
    data: { novakRole: 'linking_phrase', isCrossLink },
  }
}

function makeEdge(id: string, source: string, target: string): Connection {
  return { id, source, target }
}

describe('buildNovakStreamRevealPlan', () => {
  it('orders Focus -> Root -> Edge -> Linking Phrase -> Edge -> Child top-down, Cross-links last', () => {
    const nodes: DiagramNode[] = [
      {
        id: 'focus-question',
        type: 'topic',
        text: '焦点问题：为什么会有四季变化？',
        position: { x: 400, y: 20 },
        data: { novakRole: 'focus_question' },
      },
      makeConcept('c1', '四季变化', 0, 400, 120, 'root'),
      makePhrase('p1', '取决于', 280, 200),
      makePhrase('p2', '导致', 520, 200),
      makeConcept('c2', '太阳光照', 280, 280, 280),
      makeConcept('c3', '温度变化', 520, 280, 280),
      // Fix level for c2 and c3 explicitly
      makePhrase('p3', '包括', 280, 360),
      makeConcept('c4', '白昼长度', 200, 440, 440),
      makeConcept('c5', '太阳高度', 360, 440, 440),
      makePhrase('p_cross', '影响', 420, 380, true),
    ]
    // Assign proper hierarchy levels
    nodes[4] = makeConcept('c2', '太阳光照', 1, 280, 280)
    nodes[5] = makeConcept('c3', '温度变化', 1, 520, 280)
    nodes[7] = makeConcept('c4', '白昼长度', 2, 200, 440)
    nodes[8] = makeConcept('c5', '太阳高度', 2, 360, 440)

    const connections: Connection[] = [
      makeEdge('e1', 'c1', 'p1'),
      makeEdge('e2', 'p1', 'c2'),
      makeEdge('e3', 'c1', 'p2'),
      makeEdge('e4', 'p2', 'c3'),
      // 1:N fan-out from p3 to c4 and c5
      makeEdge('e5', 'c2', 'p3'),
      makeEdge('e6', 'p3', 'c4'),
      makeEdge('e7', 'p3', 'c5'),
      // Cross-link between c5 and c3
      makeEdge('e_cx1', 'c5', 'p_cross'),
      makeEdge('e_cx2', 'p_cross', 'c3'),
    ]

    const plan = buildNovakStreamRevealPlan(nodes, connections)
    const sequence = plan.map(
      (step) => `${step.kind}:${[...step.nodeIds, ...step.edgeIds].join(',')}`
    )

    // 1. Focus first, Root second
    expect(sequence[0]).toBe('focus:focus-question')
    expect(sequence[1]).toBe('root:c1')

    // 2. Left branch of level 0->1 before right branch, strict Edge -> Phrase -> Edge -> Concept
    expect(sequence.slice(2, 10)).toEqual([
      'edge:e1',
      'linking_phrase:p1',
      'edge:e2',
      'concept:c2',
      'edge:e3',
      'linking_phrase:p2',
      'edge:e4',
      'concept:c3',
    ])

    // 3. Level 1->2 1:N fan-out: e5 -> p3 -> e6 -> c4 -> e7 -> c5
    expect(sequence.slice(10, 16)).toEqual([
      'edge:e5',
      'linking_phrase:p3',
      'edge:e6',
      'concept:c4',
      'edge:e7',
      'concept:c5',
    ])

    // 4. Cross-link comes last: incoming -> phrase -> outgoing
    expect(sequence.slice(16)).toEqual([
      'cross_link_edge:e_cx1',
      'cross_link_phrase:p_cross',
      'cross_link_edge:e_cx2',
    ])

    // 5. 100% completeness check
    const allRevealedNodes = new Set(plan.flatMap((s) => s.nodeIds))
    const allRevealedEdges = new Set(plan.flatMap((s) => s.edgeIds))
    expect(allRevealedNodes.size).toBe(nodes.length)
    expect(allRevealedEdges.size).toBe(connections.length)
  })

  it('waits for both parents before revealing an N:1 converging linking phrase', () => {
    const nodes: DiagramNode[] = [
      makeConcept('c1', '根', 0, 300, 100, 'root'),
      makePhrase('p1', '包含', 300, 180),
      makeConcept('c2', '电场力', 1, 200, 260),
      makeConcept('c3', '洛伦兹力', 1, 400, 260),
      makePhrase('p_conv', '参与', 300, 340),
      makeConcept('c4', '受力分析', 2, 300, 420),
    ]
    const connections: Connection[] = [
      makeEdge('e1', 'c1', 'p1'),
      makeEdge('e2', 'p1', 'c2'),
      makeEdge('e3', 'p1', 'c3'),
      makeEdge('e4', 'c2', 'p_conv'),
      makeEdge('e5', 'c3', 'p_conv'),
      makeEdge('e6', 'p_conv', 'c4'),
    ]

    const plan = buildNovakStreamRevealPlan(nodes, connections)
    const idxC2 = plan.findIndex((s) => s.nodeIds.includes('c2'))
    const idxC3 = plan.findIndex((s) => s.nodeIds.includes('c3'))
    const idxConvEdges = plan.findIndex((s) => s.edgeIds.includes('e4') && s.edgeIds.includes('e5'))
    const idxConvPhrase = plan.findIndex((s) => s.nodeIds.includes('p_conv'))
    const idxC4 = plan.findIndex((s) => s.nodeIds.includes('c4'))

    expect(idxConvEdges).toBeGreaterThan(idxC2)
    expect(idxConvEdges).toBeGreaterThan(idxC3)
    expect(idxConvPhrase).toBe(idxConvEdges + 1)
    expect(idxC4).toBeGreaterThan(idxConvPhrase)
  })

  it('supports direct concept-to-concept edges without linking phrases', () => {
    const nodes: DiagramNode[] = [
      makeConcept('c1', '根', 0, 300, 100, 'root'),
      makeConcept('c2', '分支左', 1, 200, 240),
      makeConcept('c3', '分支右', 1, 400, 240),
    ]
    const connections: Connection[] = [makeEdge('e1', 'c1', 'c2'), makeEdge('e2', 'c1', 'c3')]
    const plan = buildNovakStreamRevealPlan(nodes, connections)
    const sequence = plan.map((s) => `${s.kind}:${[...s.nodeIds, ...s.edgeIds].join(',')}`)
    expect(sequence).toEqual(['root:c1', 'edge:e1', 'concept:c2', 'edge:e2', 'concept:c3'])
  })
})

describe('useNovakConceptMapStreamReveal playback controller', () => {
  beforeEach(() => {
    vi.useFakeTimers()
    resetConceptMapStreamReveal()
  })

  afterEach(() => {
    resetConceptMapStreamReveal()
    vi.useRealTimers()
  })

  it('reveals progressively, supports pause/resume, and cleans up on skip or finish', () => {
    const spec: Record<string, unknown> = {
      nodes: [
        {
          id: 'focus-question',
          type: 'topic',
          text: '焦点问题：测试',
          position: { x: 300, y: 20 },
          data: { novakRole: 'focus_question' },
        },
        makeConcept('c1', '根概念', 0, 300, 120, 'root'),
        makePhrase('p1', '导致', 300, 200),
        makeConcept('c2', '子概念', 1, 300, 280),
      ],
      connections: [makeEdge('e1', 'c1', 'p1'), makeEdge('e2', 'p1', 'c2')],
    }

    const ctrl = useNovakConceptMapStreamReveal()
    const prepared = prepareConceptMapStreamReveal(spec)
    expect(prepared).toBe(true)
    expect(ctrl.isRevealing.value).toBe(true)
    // Focus question is visible immediately; root, phrase, child, and edges are hidden.
    expect(ctrl.isNodeHidden('focus-question')).toBe(false)
    expect(ctrl.isNodeHidden('c1')).toBe(true)
    expect(ctrl.isNodeHidden('p1')).toBe(true)
    expect(ctrl.isNodeHidden('c2')).toBe(true)
    expect(ctrl.isEdgeHidden('e1')).toBe(true)

    startConceptMapStreamRevealPlayback()
    // Advance past initial fitView settle delay -> root c1 appears
    vi.advanceTimersByTime(500)
    expect(ctrl.isNodeHidden('c1')).toBe(false)
    expect(ctrl.isEdgeHidden('e1')).toBe(true)

    // Pause freezes playback
    togglePauseConceptMapStreamReveal()
    expect(ctrl.isPaused.value).toBe(true)
    vi.advanceTimersByTime(2000)
    expect(ctrl.isEdgeHidden('e1')).toBe(true)

    // Resume continues playback -> edge e1 starts drawing
    togglePauseConceptMapStreamReveal()
    expect(ctrl.isPaused.value).toBe(false)
    vi.advanceTimersByTime(100)
    expect(ctrl.isEdgeHidden('e1')).toBe(false)
    expect(ctrl.isEdgeDrawing('e1')).toBe(true)

    // Skip immediately reveals everything and exits reveal phase cleanly
    skipConceptMapStreamReveal()
    expect(ctrl.phase.value).toBe('idle')
    expect(ctrl.isNodeHidden('c2')).toBe(false)
    expect(ctrl.isEdgeHidden('e2')).toBe(false)
  })
})
