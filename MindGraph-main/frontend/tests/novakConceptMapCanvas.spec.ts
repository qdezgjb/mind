import { createApp, defineComponent, h, nextTick } from 'vue'

import { createPinia, setActivePinia } from 'pinia'

import { beforeEach, describe, expect, it, vi } from 'vitest'

import { eventBus } from '@/composables/core/useEventBus'
import { useDiagramCanvasConceptMapLink } from '@/composables/diagramCanvas/useDiagramCanvasConceptMapLink'
import {
  type FloatingEdgeLink,
  type FloatingNodeBox,
  computeConceptMapEdgePath,
  computeConceptMapFloatingSegment,
} from '@/composables/diagrams/conceptMapFloatingEdge'
import {
  augmentConnectionWithOptimalHandles,
  getConceptMapNodeCenter,
  splitMixedArrowHandleGroups,
} from '@/composables/diagrams/conceptMapHandles'
import { resolveNovakMeasuredOverlaps } from '@/composables/diagrams/novakOverlapGuard'
import { getMindMapThemeById } from '@/config/mindMapThemes'
import { applyThemeToConceptMapSpec } from '@/config/novakConceptMapStyle'
import { useDiagramStore } from '@/stores/diagram'
import { createDiagramSession } from '@/stores/diagram/createDiagramSession'
import type { Connection, DiagramNode, MindGraphEdge } from '@/types'
import {
  connectionToVueFlowEdge,
  diagramNodeToVueFlowNode,
  vueFlowNodeToDiagramNode,
} from '@/types/vueflow'
import {
  parseCubicBezierPath,
  pointOnCubicBezierPath,
  splitBezierPathAtMidpoint,
} from '@/utils/bezierSplit'
import { defaultDisplayedNodeShape } from '@/utils/nodeShapeStyle'

describe('Novak bipartite concept map Vue Flow support', () => {
  beforeEach(() => {
    if (typeof window !== 'undefined' && typeof window.matchMedia !== 'function') {
      Object.defineProperty(window, 'matchMedia', {
        writable: true,
        value: vi.fn().mockImplementation((query: string) => ({
          matches: false,
          media: query,
          onchange: null,
          addListener: vi.fn(),
          removeListener: vi.fn(),
          addEventListener: vi.fn(),
          removeEventListener: vi.fn(),
          dispatchEvent: vi.fn(),
        })),
      })
    }
    setActivePinia(createPinia())
  })

  it('maps linking_phrase nodes cleanly to and from Vue Flow', () => {
    const node: DiagramNode = {
      id: 'lp-1',
      type: 'linking_phrase',
      text: '决定于',
      position: { x: 240, y: 160 },
      style: { fontSize: 13, fontWeight: 'bold', borderWidth: 0 },
      data: { novakRole: 'linking_phrase', isCrossLink: false },
    }

    const vf = diagramNodeToVueFlowNode(node, 'concept_map')
    expect(vf.type).toBe('linking_phrase')
    expect(vf.draggable).toBe(true)
    expect(vf.selectable).toBe(true)
    expect(vf.data.label).toBe('决定于')
    expect(vf.data.nodeType).toBe('linking_phrase')
    expect(defaultDisplayedNodeShape('concept_map', 'linking_phrase')).toBeNull()

    const roundTrip = vueFlowNodeToDiagramNode(vf)
    expect(roundTrip.type).toBe('linking_phrase')
    expect(roundTrip.text).toBe('决定于')
    expect(roundTrip.position).toEqual({ x: 240, y: 160 })
    expect(roundTrip.data?.novakRole).toBe('linking_phrase')
  })

  it('uses measured nodeDimensions and dynamically snaps handles to closest side midpoints on drag', () => {
    const nodes: DiagramNode[] = [
      { id: 'c1', type: 'branch', text: '四季', position: { x: 100, y: 0 } },
      { id: 'lp1', type: 'linking_phrase', text: '决定于', position: { x: 120, y: 120 } },
    ]
    const dims = {
      c1: { width: 200, height: 60 },
      lp1: { width: 64, height: 24 },
    }

    expect(getConceptMapNodeCenter(nodes[0], dims)).toEqual({ x: 200, y: 30 })
    expect(getConceptMapNodeCenter(nodes[1], dims)).toEqual({ x: 152, y: 132 })

    // Even if a legacy connection carries handlesLocked=true, handles follow live positions.
    const legacyLockedConn: Connection = {
      id: 'e-locked',
      source: 'c1',
      target: 'lp1',
      sourceHandle: 'source-right',
      targetHandle: 'target-left',
      handlesLocked: true,
      arrowheadDirection: 'none',
      arrowheadLocked: true,
    }
    const recomputed = augmentConnectionWithOptimalHandles(legacyLockedConn, nodes, dims)
    expect(recomputed.sourceHandle).toBe('source-bottom')
    expect(recomputed.targetHandle).toBe('target-top')
    expect(recomputed.sourcePosition).toBe('bottom')
    expect(recomputed.targetPosition).toBe('top')

    // Drag lp1 above c1 -> handles automatically flip to top -> bottom without piercing.
    const movedNodes: DiagramNode[] = [nodes[0], { ...nodes[1], position: { x: 168, y: -90 } }]
    const afterDragUp = augmentConnectionWithOptimalHandles(legacyLockedConn, movedNodes, dims)
    expect(afterDragUp.sourceHandle).toBe('source-top')
    expect(afterDragUp.targetHandle).toBe('target-bottom')

    // Drag lp1 to the right of c1 -> handles snap to right -> left.
    const movedRightNodes: DiagramNode[] = [nodes[0], { ...nodes[1], position: { x: 360, y: 18 } }]
    const afterDragRight = augmentConnectionWithOptimalHandles(
      legacyLockedConn,
      movedRightNodes,
      dims
    )
    expect(afterDragRight.sourceHandle).toBe('source-right')
    expect(afterDragRight.targetHandle).toBe('target-left')

    // Diagonally offset upper/lower hierarchical layers always connect upper-bottom -> lower-top.
    const layeredNodes: DiagramNode[] = [
      { id: 'lp-top', type: 'linking_phrase', text: '决定于', position: { x: 340, y: 200 } },
      { id: 'c-left', type: 'branch', text: '白昼长度', position: { x: 150, y: 265 } },
      { id: 'lp-bot', type: 'linking_phrase', text: '共同决定于', position: { x: 330, y: 345 } },
    ]
    const layeredDims = {
      'lp-top': { width: 64, height: 26 },
      'c-left': { width: 110, height: 42 },
      'lp-bot': { width: 90, height: 26 },
    }
    const downLeft = augmentConnectionWithOptimalHandles(
      { id: 'e-dl', source: 'lp-top', target: 'c-left', arrowheadDirection: 'target' },
      layeredNodes,
      layeredDims
    )
    expect(downLeft.sourceHandle).toBe('source-bottom')
    expect(downLeft.targetHandle).toBe('target-top')

    const downRight = augmentConnectionWithOptimalHandles(
      { id: 'e-dr', source: 'c-left', target: 'lp-bot', arrowheadDirection: 'none' },
      layeredNodes,
      layeredDims
    )
    expect(downRight.sourceHandle).toBe('source-bottom')
    expect(downRight.targetHandle).toBe('target-top')

    // Same-level V-dip polyline attaches lines to the linking phrase's LEFT and RIGHT sides
    // so the linking word sits cleanly in the middle (Novak Figure 1 style).
    const vDipNodes: DiagramNode[] = [
      { id: 'ps', type: 'branch', text: '光系统', position: { x: 160, y: 300 } },
      { id: 'wl', type: 'branch', text: '水的光解', position: { x: 340, y: 300 } },
      { id: 'lp-v', type: 'linking_phrase', text: '驱动', position: { x: 265, y: 380 } },
    ]
    const vDipDims = {
      ps: { width: 96, height: 40 },
      wl: { width: 108, height: 40 },
      'lp-v': { width: 56, height: 24 },
    }
    const vDipConns: Connection[] = [
      { id: 'e-in', source: 'ps', target: 'lp-v', arrowheadDirection: 'none' },
      { id: 'e-out', source: 'lp-v', target: 'wl', arrowheadDirection: 'target' },
    ]
    const vIn = augmentConnectionWithOptimalHandles(vDipConns[0], vDipNodes, vDipDims, vDipConns)
    const vOut = augmentConnectionWithOptimalHandles(vDipConns[1], vDipNodes, vDipDims, vDipConns)
    expect(vIn.sourceHandle).toBe('source-bottom')
    expect(vIn.targetHandle).toBe('target-left')
    expect(vOut.sourceHandle).toBe('source-right')
    expect(vOut.targetHandle).toBe('target-bottom')
  })

  it('does not double-suffix already split handles in splitMixedArrowHandleGroups', () => {
    const nodes: DiagramNode[] = [
      { id: 'a', type: 'branch', text: 'A', position: { x: 0, y: 0 } },
      { id: 'b', type: 'branch', text: 'B', position: { x: 200, y: 0 } },
      { id: 'c', type: 'branch', text: 'C', position: { x: 100, y: 150 } },
    ]
    const e1: MindGraphEdge = connectionToVueFlowEdge(
      {
        id: 'e1',
        source: 'a',
        target: 'c',
        targetHandle: 'target-top-2',
        arrowheadDirection: 'target',
      },
      'curved'
    )
    const e2: MindGraphEdge = connectionToVueFlowEdge(
      {
        id: 'e2',
        source: 'b',
        target: 'c',
        targetHandle: 'target-top-2',
        arrowheadDirection: 'none',
      },
      'curved'
    )
    splitMixedArrowHandleGroups([e1, e2], nodes)
    expect(e1.targetHandle).toBe('target-top-2')
    expect(e2.targetHandle).toBe('target-top-2')
  })

  it('preserves linking_phrase nodes, locked edges, and curveOffset across load and save', () => {
    const session = createDiagramSession({ mode: 'readonly', emitDiagramEvents: false })
    const spec: Record<string, unknown> = {
      type: 'concept_map',
      focus_question: '为什么地球上会有四季变化？',
      nodes: [
        {
          id: 'fq',
          type: 'topic',
          text: '焦点问题：为什么地球上会有四季变化？',
          position: { x: 300, y: 0 },
          data: { novakRole: 'focus_question' },
          style: { borderWidth: 0, backgroundColor: 'transparent' },
        },
        {
          id: 'c1',
          type: 'branch',
          text: '四季',
          position: { x: 340, y: 80 },
          data: { novakRole: 'root', level: 0 },
          style: { nodeShape: 'rectangle', borderColor: '#1B2A7A', borderWidth: 2 },
        },
        {
          id: 'lp1',
          type: 'linking_phrase',
          text: '决定于',
          position: { x: 350, y: 170 },
          data: { novakRole: 'linking_phrase' },
        },
        {
          id: 'c2',
          type: 'branch',
          text: '太阳光照量',
          position: { x: 330, y: 240 },
          data: { novakRole: 'concept', level: 1 },
          style: { nodeShape: 'rectangle', borderColor: '#1B2A7A', borderWidth: 2 },
        },
      ],
      connections: [
        {
          id: 'e1',
          source: 'c1',
          target: 'lp1',
          sourceHandle: 'source-bottom',
          targetHandle: 'target-top',
          handlesLocked: true,
          arrowheadDirection: 'none',
          arrowheadLocked: true,
        },
        {
          id: 'e2',
          source: 'lp1',
          target: 'c2',
          sourceHandle: 'source-bottom',
          targetHandle: 'target-top',
          handlesLocked: true,
          arrowheadDirection: 'target',
          arrowheadLocked: true,
          curveOffset: { x: 40, y: -15 },
          style: { strokeColor: '#1B2A7A', strokeDasharray: '6,4' },
        },
      ],
    }

    expect(session.loadFromSpec(spec, 'concept_map')).toBe(true)
    expect(session.vueFlowNodes.value.find((n) => n.id === 'lp1')?.type).toBe('linking_phrase')

    const vfEdge2 = session.vueFlowEdges.value.find((e) => e.id === 'e2')
    expect(vfEdge2?.sourceHandle).toBe('source-bottom')
    expect(vfEdge2?.targetHandle).toBe('target-top')
    expect(vfEdge2?.data?.curveOffset).toEqual({ x: 40, y: -15 })
    expect(vfEdge2?.data?.handlesLocked).toBe(true)

    const saved = session.getSpecForSave() as {
      focus_question?: string
      nodes: DiagramNode[]
      connections: Connection[]
    }
    expect(saved.focus_question).toBe('为什么地球上会有四季变化？')
    expect(saved.nodes.find((n) => n.id === 'lp1')?.type).toBe('linking_phrase')
    expect(saved.connections.find((c) => c.id === 'e2')?.curveOffset).toEqual({ x: 40, y: -15 })
    expect(saved.connections.find((c) => c.id === 'e1')?.handlesLocked).toBe(true)
  })

  it('supports adding linking_phrase nodes and deleting selected connections in edit session', () => {
    const session = createDiagramSession({ mode: 'edit', emitDiagramEvents: false })
    session.setDiagramType('concept_map')
    session.addNode({
      id: 'c1',
      type: 'branch',
      text: '概念A',
      position: { x: 100, y: 100 },
    })
    session.addNode({
      id: 'lp1',
      type: 'linking_phrase',
      text: '促进',
      position: { x: 120, y: 190 },
    })
    expect(session.data.value?.nodes.find((n) => n.id === 'lp1')?.type).toBe('linking_phrase')

    const connId = session.addConnection('c1', 'lp1', '', {
      arrowheadDirection: 'none',
      arrowheadLocked: true,
      handlesLocked: true,
    })
    expect(connId).toBeTruthy()
    if (!connId) {
      throw new Error('Expected connection id')
    }
    session.selectConnection(connId)
    expect(session.selectedConnectionId.value).toBe(connId)

    expect(session.removeConceptMapConnection(connId)).toBe(true)
    expect(session.data.value?.connections).toHaveLength(0)
    expect(session.selectedConnectionId.value).toBeNull()
  })

  it('splits straight line paths cleanly at midpoint for clickable concept map segments', () => {
    const edgePath = 'M100,200 L500,400'
    const mid = pointOnCubicBezierPath(edgePath, 0.5)
    expect(mid).toEqual({ x: 300, y: 300 })

    const split = splitBezierPathAtMidpoint(edgePath)
    expect(split).toEqual({
      segment1: 'M100,200 L300,300',
      segment2: 'M300,300 L500,400',
    })
  })

  it('loads the finished Novak seasons bipartite diagram as the default concept_map template with unified solid straight lines', () => {
    const session = createDiagramSession({ mode: 'edit', emitDiagramEvents: false })
    expect(session.loadDefaultTemplate('concept_map')).toBe(true)
    expect(session.data.value?.focus_question).toBeTruthy()
    const nodes = session.data.value?.nodes ?? []
    const connections = session.data.value?.connections ?? []
    expect(nodes.length).toBeGreaterThanOrEqual(20)
    expect(nodes.some((n) => n.type === 'linking_phrase')).toBe(true)
    expect(nodes.some((n) => n.data?.novakRole === 'root')).toBe(true)
    expect(nodes.some((n) => n.data?.novakRole === 'example')).toBe(true)
    expect(
      nodes
        .filter((n) => n.type === 'branch')
        .every((n) => n.style?.nodeShape === 'rounded' && n.style?.borderRadius === 10)
    ).toBe(true)
    expect(connections.every((c) => !c.curveOffset)).toBe(true)
    expect(connections.every((c) => !c.style?.strokeDasharray)).toBe(true)
    expect(connections.every((c) => c.style?.strokeColor === '#4A72D4')).toBe(true)
    expect(
      nodes
        .filter((n) => n.type === 'branch')
        .every(
          (n) =>
            n.style?.backgroundColor === '#e9eefa' &&
            n.style?.borderColor === '#4A72D4' &&
            n.style?.textColor === '#2a3d66'
        )
    ).toBe(true)
    const focusNode = nodes.find((n) => n.type === 'topic')
    expect(focusNode?.style?.backgroundColor).toBe('#3B5BDB')
    expect(focusNode?.style?.textColor).toBe('#ffffff')

    // Both edges converging on c10 (太阳) must attach to distinct closest handles and BOTH show arrowheads.
    const toSunLeft = session.vueFlowEdges.value.find((e) => e.id === 'e-lp9-c10')
    const toSunRight = session.vueFlowEdges.value.find((e) => e.id === 'e-lp10-c10')
    expect(toSunLeft?.targetHandle).toBeTruthy()
    expect(toSunRight?.targetHandle).toBeTruthy()
    expect(toSunLeft?.targetHandle).not.toBe(toSunRight?.targetHandle)
    expect(toSunLeft?.data?.drawTargetArrowhead).toBe(true)
    expect(toSunRight?.data?.drawTargetArrowhead).toBe(true)

    // When two arrowed edges do share the exact same closest side, they split into -2 / -3 handles.
    session.updateNodePosition('lp9', { x: 376, y: 540 }, false)
    session.updateNodePosition('lp10', { x: 460, y: 540 }, false)
    const splitLeft = session.vueFlowEdges.value.find((e) => e.id === 'e-lp9-c10')
    const splitRight = session.vueFlowEdges.value.find((e) => e.id === 'e-lp10-c10')
    expect(splitLeft?.targetHandle).toBe('target-top-2')
    expect(splitRight?.targetHandle).toBe('target-top-3')
    expect(splitLeft?.data?.drawTargetArrowhead).toBe(true)
    expect(splitRight?.data?.drawTargetArrowhead).toBe(true)

    const addedConnId = session.addConnection('c1', 'c3', '')
    expect(addedConnId).toBeTruthy()
    const addedConn = session.data.value?.connections.find((c) => c.id === addedConnId)
    expect(addedConn?.style?.strokeColor).toBe('#4A72D4')
    expect(addedConn?.style?.strokeDasharray).toBeUndefined()

    // Two connections added in the same synchronous tick (bipartite upper + lower legs) must have unique IDs.
    session.addNode({
      id: 'lp-same-ms',
      type: 'linking_phrase',
      text: '影响',
      position: { x: 560, y: 150 },
    })
    const upperId = session.addConnection('c1', 'lp-same-ms', '', {
      arrowheadDirection: 'none',
      arrowheadLocked: true,
    })
    const lowerId = session.addConnection('lp-same-ms', 'c3', '', {
      arrowheadDirection: 'target',
      arrowheadLocked: true,
    })
    expect(upperId).toBeTruthy()
    expect(lowerId).toBeTruthy()
    expect(upperId).not.toBe(lowerId)
    expect(session.vueFlowEdges.value.some((e) => e.id === upperId)).toBe(true)
    expect(session.vueFlowEdges.value.some((e) => e.id === lowerId)).toBe(true)
  })

  it('resolves real-DOM measured horizontal and vertical node overlaps cleanly', () => {
    // Reproduces the exact case where a 10-char Chinese box renders wider than estimated
    // and overlaps its right-hand sibling on the same Novak level row.
    const nodes: DiagramNode[] = [
      {
        id: 'n1',
        type: 'branch',
        text: '碳固定与化学能储存',
        position: { x: 100, y: 200 },
        data: { novakRole: 'concept', level: 1 },
      },
      {
        id: 'n2',
        type: 'branch',
        text: '电子传递与能量载体生成',
        position: { x: 310, y: 192 },
        data: { novakRole: 'concept', level: 1 },
      },
      {
        id: 'n3',
        type: 'branch',
        text: '光能捕获与激发',
        position: { x: 470, y: 200 },
        data: { novakRole: 'concept', level: 1 },
      },
    ]
    const measuredDims = {
      n1: { width: 176, height: 40 },
      n2: { width: 224, height: 40 },
      n3: { width: 152, height: 40 },
    }

    const patches = resolveNovakMeasuredOverlaps(nodes, measuredDims)
    expect(patches.length).toBeGreaterThan(0)

    const updated = new Map(nodes.map((n) => [n.id, { ...n.position }]))
    for (const p of patches) {
      updated.set(p.id, { x: p.x, y: p.y })
    }
    const p1 = updated.get('n1')
    const p2 = updated.get('n2')
    const p3 = updated.get('n3')
    if (!p1 || !p2 || !p3) throw new Error('Missing positions')

    // All three boxes on Level 1 must be horizontally separated by >= 30px and share same Y.
    expect(p2.x).toBeGreaterThanOrEqual(p1.x + measuredDims.n1.width + 30)
    expect(p3.x).toBeGreaterThanOrEqual(p2.x + measuredDims.n2.width + 30)
    expect(Math.abs(p1.y - p2.y)).toBeLessThan(1)
    expect(Math.abs(p2.y - p3.y)).toBeLessThan(1)
  })

  it('pulls drifted same-row linking phrases back underneath their two connected concepts', () => {
    const nodes: DiagramNode[] = [
      { id: 'c1', type: 'branch', text: '光合作用', position: { x: 260, y: 300 } },
      { id: 'c2', type: 'branch', text: '细胞呼吸', position: { x: 420, y: 300 } },
      {
        id: 'lp-drifted',
        type: 'linking_phrase',
        text: '通过释放CO2供给',
        position: { x: 20, y: 310 },
      },
    ]
    const connections: Connection[] = [
      { id: 'e1', source: 'c2', target: 'lp-drifted', arrowheadDirection: 'none' },
      { id: 'e2', source: 'lp-drifted', target: 'c1', arrowheadDirection: 'target' },
    ]
    const dims = {
      c1: { width: 100, height: 40 },
      c2: { width: 100, height: 40 },
      'lp-drifted': { width: 120, height: 26 },
    }
    const patches = resolveNovakMeasuredOverlaps(nodes, dims, connections)
    const lpPatch = patches.find((p) => p.id === 'lp-drifted')
    expect(lpPatch).toBeTruthy()
    if (!lpPatch) throw new Error('Expected drifted linking phrase patch')
    const lpCenterX = lpPatch.x + dims['lp-drifted'].width / 2
    expect(lpCenterX).toBeGreaterThan(260)
    expect(lpCenterX).toBeLessThan(520)
    expect(lpPatch.y).toBeGreaterThan(340)
  })

  it('preserves intentional organic vertical stagger and centers 1:1 phrases between visible borders', () => {
    const nodes: DiagramNode[] = [
      {
        id: 'c1',
        type: 'branch',
        text: '三角形基本构成与边角关系',
        position: { x: 80, y: 120 },
        data: { novakRole: 'concept', level: 1 },
      },
      {
        id: 'c2',
        type: 'branch',
        text: '相似三角形',
        position: { x: 360, y: 158 },
        data: { novakRole: 'concept', level: 1 },
      },
      {
        id: 'c3',
        type: 'branch',
        text: '内角和',
        position: { x: 220, y: 310 },
        data: { novakRole: 'concept', level: 2 },
      },
      {
        id: 'lp1',
        type: 'linking_phrase',
        text: '决定',
        position: { x: 200, y: 290 },
      },
    ]
    const connections: Connection[] = [
      { id: 'e1', source: 'c1', target: 'lp1', arrowheadDirection: 'none' },
      { id: 'e2', source: 'lp1', target: 'c3', arrowheadDirection: 'target' },
    ]
    const dims = {
      c1: { width: 220, height: 40 },
      c2: { width: 110, height: 40 },
      c3: { width: 84, height: 40 },
      lp1: { width: 52, height: 26 },
    }
    const patches = resolveNovakMeasuredOverlaps(nodes, dims, connections)
    const updated = new Map(nodes.map((n) => [n.id, { ...n.position }]))
    for (const p of patches) {
      updated.set(p.id, { x: p.x, y: p.y })
    }
    // Intentional 38px organic stagger between c1 (120) and c2 (158) is preserved (not flattened).
    expect(
      Math.abs((updated.get('c2')?.y ?? 0) - (updated.get('c1')?.y ?? 0))
    ).toBeGreaterThanOrEqual(30)
    // lp1 moves off the cramped bottom stub (y=290) to the visual border midpoint between c1 bottom (160) and c3 top (310).
    const lpY = updated.get('lp1')?.y ?? 0
    const lpCy = lpY + dims.lp1.height / 2
    expect(lpCy).toBeGreaterThan(215)
    expect(lpCy).toBeLessThan(255)
  })

  it('propagates selected theme color to existing lines, new nodes, new edges, and AI-generated specs', () => {
    const session = createDiagramSession({ mode: 'edit', emitDiagramEvents: false })
    expect(session.loadDefaultTemplate('concept_map')).toBe(true)

    const orangePreset = getMindMapThemeById('vibrantOrange')
    session.applyMindMapAppearance({ themeId: 'vibrantOrange', diagramStyleId: 'classic' })

    // Existing concept nodes and connections adopt the selected theme; linking phrases stay borderless/unfilled.
    const existingRoot = session.data.value?.nodes.find((n) => n.id === 'c1')
    const existingPhrase = session.data.value?.nodes.find((n) => n.type === 'linking_phrase')
    const existingEdge = session.vueFlowEdges.value[0]
    expect(existingRoot?.style?.borderColor).toBe(orangePreset.borderColor)
    expect(existingRoot?.style?.backgroundColor).toBe(orangePreset.backgroundColor)
    expect(existingPhrase?.style?.backgroundColor).toBeUndefined()
    expect(existingEdge?.data?.style?.strokeColor).toBe(orangePreset.borderColor)

    // Newly added nodes and connections after theme selection inherit the active theme.
    session.addNode({
      id: 'new-concept',
      type: 'branch',
      text: '新概念',
      position: { x: 400, y: 400 },
    })
    const addedNode = session.data.value?.nodes.find((n) => n.id === 'new-concept')
    expect(addedNode?.style?.backgroundColor).toBe(orangePreset.backgroundColor)
    expect(addedNode?.style?.borderColor).toBe(orangePreset.borderColor)
    expect(addedNode?.style?.textColor).toBe(orangePreset.textColor)

    const newConnId = session.addConnection('c1', 'new-concept', '')
    const addedConn = session.data.value?.connections.find((c) => c.id === newConnId)
    expect(addedConn?.style?.strokeColor).toBe(orangePreset.borderColor)

    // AI-generated Novak specs also preserve the active theme when loaded.
    const themedSpec = applyThemeToConceptMapSpec(
      {
        type: 'concept_map',
        nodes: [
          { id: 'focus-question', type: 'topic', text: '焦点问题：测试', position: { x: 0, y: 0 } },
          { id: 'c1', type: 'branch', text: '根概念', position: { x: 0, y: 100 } },
          { id: 'lp1', type: 'linking_phrase', text: '包含', position: { x: 0, y: 160 } },
        ],
        connections: [{ id: 'e1', source: 'c1', target: 'lp1', style: { strokeColor: '#1B2A7A' } }],
      },
      'vibrantOrange'
    )
    expect(themedSpec._mindmap_theme).toBe('vibrantOrange')
    const specNodes = themedSpec.nodes as DiagramNode[]
    const specConns = themedSpec.connections as Connection[]
    expect(specNodes[0].style?.backgroundColor).toBe(orangePreset.topicBackgroundColor)
    expect(specNodes[1].style?.borderColor).toBe(orangePreset.borderColor)
    expect(specNodes[2].style?.backgroundColor).toBeUndefined()
    expect(specConns[0].style?.strokeColor).toBe(orangePreset.borderColor)
  })

  it('computes CmapTools-style collinear floating ray-clipped edges and separates colliding border endpoints', () => {
    const boxes: Record<string, FloatingNodeBox> = {
      root: { id: 'root', x: 300, y: 0, width: 120, height: 44, isLinkingPhrase: false },
      lpLeft: { id: 'lpLeft', x: 180, y: 80, width: 60, height: 24, isLinkingPhrase: true },
      childLeft: { id: 'childLeft', x: 0, y: 150, width: 120, height: 44, isLinkingPhrase: false },
      childRight: {
        id: 'childRight',
        x: 600,
        y: 150,
        width: 120,
        height: 44,
        isLinkingPhrase: false,
      },
      lpRight: { id: 'lpRight', x: 480, y: 80, width: 60, height: 24, isLinkingPhrase: true },
    }
    const lookup = (id: string) => boxes[id] ?? null

    // Place lpLeft at exact midpoint between root center (360,22) and childLeft center (60,172) -> (210,97)
    boxes.lpLeft.x = 210 - boxes.lpLeft.width / 2
    boxes.lpLeft.y = 97 - boxes.lpLeft.height / 2

    const links: FloatingEdgeLink[] = [
      { id: 'e1', source: 'root', target: 'lpLeft' },
      { id: 'e2', source: 'lpLeft', target: 'childLeft', hasTargetArrow: true },
      { id: 'e3', source: 'root', target: 'lpRight' },
    ]
    const seg1 = computeConceptMapFloatingSegment(links[0], lookup, links)
    const seg2 = computeConceptMapFloatingSegment(links[1], lookup, links)
    const seg3 = computeConceptMapFloatingSegment(links[2], lookup, links)
    if (!seg1 || !seg2 || !seg3) throw new Error('Expected floating segments')

    // Segment 1 and Segment 2 share the exact same slope (collinear across lpLeft, zero elbow!).
    const slope1 = (seg1.endY - seg1.startY) / (seg1.endX - seg1.startX)
    const slope2 = (seg2.endY - seg2.startY) / (seg2.endX - seg2.startX)
    expect(Math.abs(slope1 - slope2)).toBeLessThan(0.02)

    // Left and right fan-out rays exit different positions on root's border (never bunched at 1 pixel).
    expect(seg1.startX).toBeLessThan(seg3.startX - 40)

    // Two nearly-parallel incoming arrows to the same concept border are spread apart cleanly.
    const narrowBoxes: Record<string, FloatingNodeBox> = {
      srcA: { id: 'srcA', x: 195, y: 0, width: 60, height: 24, isLinkingPhrase: true },
      srcB: { id: 'srcB', x: 205, y: 0, width: 60, height: 24, isLinkingPhrase: true },
      tgt: { id: 'tgt', x: 170, y: 150, width: 120, height: 40, isLinkingPhrase: false },
    }
    const narrowLinks: FloatingEdgeLink[] = [
      { id: 'a1', source: 'srcA', target: 'tgt', hasTargetArrow: true },
      { id: 'a2', source: 'srcB', target: 'tgt', hasTargetArrow: true },
    ]
    const narrow1 = computeConceptMapFloatingSegment(
      narrowLinks[0],
      (id) => narrowBoxes[id] ?? null,
      narrowLinks
    )
    const narrow2 = computeConceptMapFloatingSegment(
      narrowLinks[1],
      (id) => narrowBoxes[id] ?? null,
      narrowLinks
    )
    if (!narrow1 || !narrow2) throw new Error('Expected spread segments')
    expect(Math.abs(narrow2.endX - narrow1.endX)).toBeGreaterThanOrEqual(15)
  })

  it('centers focus-question over measured root and preserves obstacle-avoiding & bidirectional phrases', () => {
    const nodes: DiagramNode[] = [
      {
        id: 'focus-question',
        type: 'topic',
        text: '焦点问题：一个很长的中小学重难点测试标题用来验证自动居中对齐效果？',
        position: { x: 250, y: 16 },
        data: { novakRole: 'focus_question', estimatedWidth: 360, estimatedHeight: 58 },
      },
      {
        id: 'c1',
        type: 'branch',
        text: '核心概念',
        position: { x: 380, y: 110 },
        data: { novakRole: 'root', level: 0 },
      },
      {
        id: 'c2',
        type: 'branch',
        text: '中层阻碍',
        position: { x: 380, y: 250 },
        data: { novakRole: 'concept', level: 1 },
      },
      {
        id: 'c3',
        type: 'branch',
        text: '下层目标',
        position: { x: 380, y: 390 },
        data: { novakRole: 'concept', level: 2 },
      },
      {
        id: 'lp-detour',
        type: 'linking_phrase',
        text: '绕行连接',
        position: { x: 540, y: 255 },
        data: { novakRole: 'linking_phrase' },
      },
      {
        id: 'lp-fwd',
        type: 'linking_phrase',
        text: '调节',
        position: { x: 330, y: 315 },
        data: { novakRole: 'linking_phrase' },
      },
      {
        id: 'lp-rev',
        type: 'linking_phrase',
        text: '反馈',
        position: { x: 450, y: 315 },
        data: { novakRole: 'linking_phrase' },
      },
    ]
    const connections: Connection[] = [
      { id: 'e1', source: 'c1', target: 'lp-detour' },
      { id: 'e2', source: 'lp-detour', target: 'c3' },
      { id: 'e3', source: 'c2', target: 'lp-fwd' },
      { id: 'e4', source: 'lp-fwd', target: 'c3' },
      { id: 'e5', source: 'c3', target: 'lp-rev' },
      { id: 'e6', source: 'lp-rev', target: 'c2' },
    ]
    // Real measured focus banner is 610px wide (250px wider than backend estimate!).
    const measuredDims = {
      'focus-question': { width: 610, height: 64 },
      c1: { width: 120, height: 42 },
      c2: { width: 120, height: 40 },
      c3: { width: 120, height: 40 },
      'lp-detour': { width: 76, height: 26 },
      'lp-fwd': { width: 48, height: 26 },
      'lp-rev': { width: 48, height: 26 },
    }
    const patches = resolveNovakMeasuredOverlaps(nodes, measuredDims, connections)
    const patchMap = new Map(patches.map((p) => [p.id, p]))

    // Focus banner must be centered cleanly over root center (380 + 60 = 440 -> x = 440 - 305 = 135).
    const fqPatch = patchMap.get('focus-question')
    expect(fqPatch).toBeDefined()
    expect(Math.abs((fqPatch?.x ?? 0) + 305 - 440)).toBeLessThan(1)
    expect((fqPatch?.y ?? 0) + 64).toBeLessThanOrEqual(110 - 30)

    // Bidirectional pair stays separated (not collapsed onto the same x).
    const fwdX = patchMap.get('lp-fwd')?.x ?? 330
    const revX = patchMap.get('lp-rev')?.x ?? 450
    expect(Math.abs(revX - fwdX)).toBeGreaterThan(60)

    // Detour phrase is NOT snapped back onto the straight vertical ray through c2!
    const detourX = patchMap.get('lp-detour')?.x ?? 540
    expect(detourX).toBeGreaterThan(500)
  })

  it('creates direct connections without linking phrases when holding Ctrl during link drag', async () => {
    const pinia = createPinia()
    setActivePinia(pinia)
    const diagramStore = useDiagramStore()
    diagramStore.setDiagramType('concept_map')
    diagramStore.addNode({
      id: 'c1',
      type: 'branch',
      text: '光合作用',
      position: { x: 100, y: 100 },
    })
    diagramStore.addNode({
      id: 'c2',
      type: 'branch',
      text: '细胞呼吸',
      position: { x: 360, y: 100 },
    })

    const container = document.createElement('div')
    document.body.appendChild(container)
    const targetNodeEl = document.createElement('div')
    targetNodeEl.className = 'vue-flow__node'
    targetNodeEl.setAttribute('data-id', 'c2')
    container.appendChild(targetNodeEl)

    let linkApi: ReturnType<typeof useDiagramCanvasConceptMapLink> | null = null
    const Harness = defineComponent({
      setup() {
        linkApi = useDiagramCanvasConceptMapLink({
          diagramStore: diagramStore as unknown as Parameters<
            typeof useDiagramCanvasConceptMapLink
          >[0]['diagramStore'],
          screenToFlowCoordinate: (pos) => ({ x: pos.x, y: pos.y }),
          t: (key) => (key === 'diagram.defaultNewConcept' ? '新概念' : '输入关系...'),
          generateRelationship: vi.fn(),
        })
        return () => h('div')
      },
    })
    const app = createApp(Harness)
    app.use(pinia)
    app.mount(container)

    const origElementFromPoint = document.elementFromPoint
    const mockElementFromPoint = vi.fn((x: number, y: number) =>
      x === 380 && y === 120 ? targetNodeEl : null
    )
    Object.defineProperty(document, 'elementFromPoint', {
      configurable: true,
      writable: true,
      value: mockElementFromPoint,
    })

    const makePointerEvent = (
      type: string,
      opts: { clientX: number; clientY: number; ctrlKey?: boolean }
    ) => {
      const evt = new MouseEvent(type, {
        bubbles: true,
        cancelable: true,
        button: 0,
        clientX: opts.clientX,
        clientY: opts.clientY,
        ctrlKey: opts.ctrlKey ?? false,
      })
      Object.defineProperty(evt, 'pointerId', { value: 7 })
      Object.defineProperty(evt, 'pointerType', { value: 'mouse' })
      return evt
    }

    const editRequests: string[] = []
    const unsubEdit = eventBus.on('node:edit_requested', (p: { nodeId: string }) => {
      editRequests.push(p.nodeId)
    })

    try {
      // 1. Ctrl+drag from c1 to existing concept c2 -> direct edge, NO linking_phrase node.
      eventBus.emit('concept_map:link_handle_pointer_start', {
        pointerId: 7,
        clientX: 160,
        clientY: 100,
        ctrlKey: true,
        sourceId: 'c1',
      })
      expect(linkApi?.linkPreviewNoLinkingPhrase.value).toBe(true)

      window.dispatchEvent(
        makePointerEvent('pointermove', { clientX: 380, clientY: 120, ctrlKey: true })
      )
      expect(linkApi?.linkPreviewNoLinkingPhrase.value).toBe(true)

      window.dispatchEvent(
        makePointerEvent('pointerup', { clientX: 380, clientY: 120, ctrlKey: true })
      )
      expect(linkApi?.linkPreviewNoLinkingPhrase.value).toBe(false)

      const nodesAfterDirect = diagramStore.data?.nodes ?? []
      const connsAfterDirect = diagramStore.data?.connections ?? []
      expect(nodesAfterDirect.filter((n) => n.type === 'linking_phrase')).toHaveLength(0)
      expect(connsAfterDirect).toHaveLength(1)
      expect(connsAfterDirect[0]).toMatchObject({
        source: 'c1',
        target: 'c2',
        label: '',
        arrowheadDirection: 'target',
        arrowheadLocked: true,
        noLinkingPhrase: true,
      })

      // Ensure noLinkingPhrase survives Vue Flow mapping, syncFromVueFlow, and save.
      const vfDirectEdge = diagramStore.vueFlowEdges.find((e) => e.id === connsAfterDirect[0].id)
      expect(vfDirectEdge?.data?.noLinkingPhrase).toBe(true)
      diagramStore.syncFromVueFlow(diagramStore.vueFlowNodes, diagramStore.vueFlowEdges)
      expect(diagramStore.data?.connections[0]?.noLinkingPhrase).toBe(true)

      // 2. Press Ctrl mid-drag and drop on blank canvas -> new concept + direct edge, NO phrase.
      eventBus.emit('concept_map:link_handle_pointer_start', {
        pointerId: 7,
        clientX: 160,
        clientY: 100,
        ctrlKey: false,
        sourceId: 'c1',
      })
      expect(linkApi?.linkPreviewNoLinkingPhrase.value).toBe(false)

      window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Control', ctrlKey: true }))
      expect(linkApi?.linkPreviewNoLinkingPhrase.value).toBe(true)

      window.dispatchEvent(new KeyboardEvent('keyup', { key: 'Control', ctrlKey: false }))
      expect(linkApi?.linkPreviewNoLinkingPhrase.value).toBe(false)

      window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Control', ctrlKey: true }))
      window.dispatchEvent(
        makePointerEvent('pointerup', { clientX: 520, clientY: 260, ctrlKey: true })
      )
      await nextTick()

      const nodesAfterBlank = diagramStore.data?.nodes ?? []
      const connsAfterBlank = diagramStore.data?.connections ?? []
      expect(nodesAfterBlank.filter((n) => n.type === 'linking_phrase')).toHaveLength(0)
      const createdConcept = nodesAfterBlank.find((n) => n.id !== 'c1' && n.id !== 'c2')
      expect(createdConcept?.type).toBe('branch')
      expect(editRequests).toContain(createdConcept?.id)

      const blankDirectConn = connsAfterBlank.find(
        (c) => c.source === 'c1' && c.target === createdConcept?.id
      )
      expect(blankDirectConn).toMatchObject({
        label: '',
        arrowheadDirection: 'target',
        arrowheadLocked: true,
        noLinkingPhrase: true,
      })

      // 3. Normal drag (without Ctrl) from c2 to c1 still creates a linking_phrase + 2 bipartite legs.
      eventBus.emit('concept_map:link_drop', { sourceId: 'c2', targetId: 'c1' })
      const phrasesAfterNormal = (diagramStore.data?.nodes ?? []).filter(
        (n) => n.type === 'linking_phrase'
      )
      expect(phrasesAfterNormal).toHaveLength(1)
      const phraseId = phrasesAfterNormal[0].id
      expect(
        diagramStore.data?.connections.some((c) => c.source === 'c2' && c.target === phraseId)
      ).toBe(true)
      expect(
        diagramStore.data?.connections.some((c) => c.source === phraseId && c.target === 'c1')
      ).toBe(true)
    } finally {
      unsubEdit()
      Object.defineProperty(document, 'elementFromPoint', {
        configurable: true,
        writable: true,
        value: origElementFromPoint,
      })
      app.unmount()
      container.remove()
    }
  })

  it('keeps standard hierarchical edges straight while curving cross-links, bidirectional pairs, and manual drags (Scheme B)', () => {
    const boxes: Record<string, FloatingNodeBox> = {
      cTop: { id: 'cTop', x: 300, y: 40, width: 120, height: 40, isLinkingPhrase: false },
      cMid: { id: 'cMid', x: 300, y: 240, width: 120, height: 40, isLinkingPhrase: false },
      cBot: { id: 'cBot', x: 300, y: 380, width: 120, height: 40, isLinkingPhrase: false },
      lpHier: {
        id: 'lpHier',
        x: 330,
        y: 145,
        width: 60,
        height: 24,
        isLinkingPhrase: true,
        isCrossLink: false,
      },
      lpCross: {
        id: 'lpCross',
        x: 520,
        y: 205,
        width: 90,
        height: 24,
        isLinkingPhrase: true,
        isCrossLink: true,
      },
      cLeft: { id: 'cLeft', x: 40, y: 500, width: 100, height: 40, isLinkingPhrase: false },
      cRight: { id: 'cRight', x: 260, y: 500, width: 100, height: 40, isLinkingPhrase: false },
      lpFwd: {
        id: 'lpFwd',
        x: 165,
        y: 445,
        width: 50,
        height: 24,
        isLinkingPhrase: true,
        isCrossLink: false,
      },
      lpRev: {
        id: 'lpRev',
        x: 165,
        y: 570,
        width: 50,
        height: 24,
        isLinkingPhrase: true,
        isCrossLink: false,
      },
      dA: { id: 'dA', x: 520, y: 500, width: 100, height: 40, isLinkingPhrase: false },
      dB: { id: 'dB', x: 740, y: 500, width: 100, height: 40, isLinkingPhrase: false },
    }
    const lookup = (id: string) => boxes[id] ?? null
    const allEdges: FloatingEdgeLink[] = [
      // Standard hierarchical proposition (cTop -> lpHier -> cMid)
      { id: 'hier-1', source: 'cTop', target: 'lpHier' },
      { id: 'hier-2', source: 'lpHier', target: 'cMid', hasTargetArrow: true },
      // Multi-level off-axis outer-corridor cross-link proposition (cBot -> lpCross -> cTop)
      { id: 'cross-1', source: 'cBot', target: 'lpCross' },
      { id: 'cross-2', source: 'lpCross', target: 'cTop', hasTargetArrow: true },
      // Bidirectional bipartite pair (cLeft -> lpFwd -> cRight AND cRight -> lpRev -> cLeft)
      { id: 'bi-f1', source: 'cLeft', target: 'lpFwd' },
      { id: 'bi-f2', source: 'lpFwd', target: 'cRight', hasTargetArrow: true },
      { id: 'bi-r1', source: 'cRight', target: 'lpRev' },
      { id: 'bi-r2', source: 'lpRev', target: 'cLeft', hasTargetArrow: true },
      // Bidirectional direct edges without linking phrase (dA <-> dB)
      { id: 'dir-fwd', source: 'dA', target: 'dB', hasTargetArrow: true },
      { id: 'dir-rev', source: 'dB', target: 'dA', hasTargetArrow: true },
    ]

    // 1. Standard hierarchical edges remain straight lines.
    const hier1 = computeConceptMapEdgePath(allEdges[0], lookup, allEdges)
    const hier2 = computeConceptMapEdgePath(allEdges[1], lookup, allEdges)
    expect(hier1?.isCurved).toBe(false)
    expect(hier1?.curveMode).toBe('straight')
    expect(hier1?.edgePath).toMatch(/^M[\d.-]+,[\d.-]+ L[\d.-]+,[\d.-]+$/)
    expect(hier2?.isCurved).toBe(false)

    // 2. Cross-link arch produces smooth C1-continuous cubic Bézier legs across lpCross.
    const cross1 = computeConceptMapEdgePath(allEdges[2], lookup, allEdges)
    const cross2 = computeConceptMapEdgePath(allEdges[3], lookup, allEdges)
    expect(cross1?.isCurved).toBe(true)
    expect(cross1?.curveMode).toBe('cross_link')
    expect(cross2?.isCurved).toBe(true)
    expect(cross2?.curveMode).toBe('cross_link')
    const c1Pts = parseCubicBezierPath(cross1?.edgePath ?? '')
    const c2Pts = parseCubicBezierPath(cross2?.edgePath ?? '')
    expect(c1Pts).not.toBeNull()
    expect(c2Pts).not.toBeNull()
    expect(splitBezierPathAtMidpoint(cross1?.edgePath ?? '')).not.toBeNull()
    if (c1Pts && c2Pts) {
      // Arrival tangent into lpCross smoothly aligns with departure tangent out of lpCross
      // (a straight-line polyline elbow here would have dot ~ -0.19; the C1 Bézier arch stays > 0.9).
      const inDx = c1Pts[3].x - c1Pts[2].x
      const inDy = c1Pts[3].y - c1Pts[2].y
      const outDx = c2Pts[1].x - c2Pts[0].x
      const outDy = c2Pts[1].y - c2Pts[0].y
      const dot =
        (inDx * outDx + inDy * outDy) / (Math.hypot(inDx, inDy) * Math.hypot(outDx, outDy))
      expect(dot).toBeGreaterThan(0.9)
    }

    // 3. Bidirectional bipartite pair auto-curves smoothly through both linking phrases.
    const biF1 = computeConceptMapEdgePath(allEdges[4], lookup, allEdges)
    const biR2 = computeConceptMapEdgePath(allEdges[7], lookup, allEdges)
    expect(biF1?.isCurved).toBe(true)
    expect(biF1?.curveMode).toBe('bidirectional')
    expect(biR2?.isCurved).toBe(true)
    expect(biR2?.curveMode).toBe('bidirectional')

    // 4. Bidirectional direct edges (Ctrl+drag) bow cleanly to opposite sides.
    const dirFwd = computeConceptMapEdgePath(allEdges[8], lookup, allEdges)
    const dirRev = computeConceptMapEdgePath(allEdges[9], lookup, allEdges)
    expect(dirFwd?.isCurved).toBe(true)
    expect(dirFwd?.curveMode).toBe('bidirectional')
    expect(dirRev?.isCurved).toBe(true)
    expect(Math.abs((dirFwd?.midY ?? 0) - (dirRev?.midY ?? 0))).toBeGreaterThanOrEqual(30)

    // 5. Manual curveOffset overrides any straight edge and persists/resets via store action.
    const manualHier = computeConceptMapEdgePath(
      { ...allEdges[0], curveOffset: { x: 45, y: 0 } },
      lookup,
      allEdges
    )
    expect(manualHier?.isCurved).toBe(true)
    expect(manualHier?.curveMode).toBe('manual')
    expect(parseCubicBezierPath(manualHier?.edgePath ?? '')).not.toBeNull()

    const session = createDiagramSession({ mode: 'edit', emitDiagramEvents: false })
    session.setDiagramType('concept_map')
    session.addNode({ id: 'a', type: 'branch', text: 'A', position: { x: 100, y: 100 } })
    session.addNode({ id: 'b', type: 'branch', text: 'B', position: { x: 100, y: 280 } })
    const connId = session.addConnection('a', 'b', '', {
      arrowheadDirection: 'target',
      arrowheadLocked: true,
      noLinkingPhrase: true,
    })
    expect(connId).toBeTruthy()
    if (!connId) throw new Error('Expected connection id')
    expect(session.updateConceptMapConnectionCurveOffset(connId, { x: 42.34, y: -12.86 })).toBe(
      true
    )
    expect(session.data.value?.connections[0]?.curveOffset).toEqual({ x: 42.3, y: -12.9 })
    expect(session.vueFlowEdges.value[0]?.data?.curveOffset).toEqual({ x: 42.3, y: -12.9 })

    // Resetting clears curveOffset cleanly.
    expect(session.updateConceptMapConnectionCurveOffset(connId, undefined)).toBe(true)
    expect(session.data.value?.connections[0]?.curveOffset).toBeUndefined()
  })

  it('automatically bows and curves 1-level upward cross-links and wide crossing diagonals while keeping vertical parent-child stems straight', () => {
    // Reproduces the exact Shang Yang Reform cluster:
    // - 富国强兵 (L2) -> 增强 -> 秦国军事力量增强 (L3): wide diagonal crossing 秦国 -> 例如 -> 秦国由弱变强
    // - 秦国 (L2) -> 例如 -> 秦国由弱变强 (L3): short vertical stem (must stay straight!)
    // - 秦国军事力量增强 (L3) -> 提供条件给 -> 为秦统一六国奠定基础 (L2): 1-level upward cross-link
    const nodes: DiagramNode[] = [
      {
        id: 'fgqb',
        type: 'branch',
        text: '富国强兵',
        position: { x: 460, y: 280 },
        data: { novakRole: 'concept', level: 2, branchGroup: 'military' },
      },
      {
        id: 'qg',
        type: 'branch',
        text: '秦国',
        position: { x: 580, y: 268 },
        data: { novakRole: 'concept', level: 2, branchGroup: 'military' },
      },
      {
        id: 'tylg',
        type: 'branch',
        text: '为秦统一六国奠定基础',
        position: { x: 690, y: 280 },
        data: { novakRole: 'concept', level: 2, branchGroup: 'impact' },
      },
      {
        id: 'qgyrbq',
        type: 'branch',
        text: '秦国由弱变强',
        position: { x: 575, y: 400 },
        data: { novakRole: 'example', level: 3, branchGroup: 'military' },
      },
      {
        id: 'qgjs',
        type: 'branch',
        text: '秦国军事力量增强',
        position: { x: 720, y: 420 },
        data: { novakRole: 'concept', level: 3, branchGroup: 'military' },
      },
      {
        id: 'lp-eg',
        type: 'linking_phrase',
        text: '例如',
        position: { x: 600, y: 340 },
        data: { novakRole: 'linking_phrase', isCrossLink: false },
      },
      {
        id: 'lp-zq',
        type: 'linking_phrase',
        text: '增强',
        position: { x: 630, y: 350 },
        data: { novakRole: 'linking_phrase', isCrossLink: false },
      },
      {
        id: 'lp-up',
        type: 'linking_phrase',
        text: '提供条件给',
        position: { x: 745, y: 350 },
        data: { novakRole: 'linking_phrase', isCrossLink: true },
      },
    ]
    const connections: Connection[] = [
      { id: 'e-eg-1', source: 'qg', target: 'lp-eg', arrowheadDirection: 'none' },
      { id: 'e-eg-2', source: 'lp-eg', target: 'qgyrbq', arrowheadDirection: 'target' },
      { id: 'e-zq-1', source: 'fgqb', target: 'lp-zq', arrowheadDirection: 'none' },
      { id: 'e-zq-2', source: 'lp-zq', target: 'qgjs', arrowheadDirection: 'target' },
      { id: 'e-up-1', source: 'qgjs', target: 'lp-up', arrowheadDirection: 'none' },
      { id: 'e-up-2', source: 'lp-up', target: 'tylg', arrowheadDirection: 'target' },
    ]
    const dims: Record<string, { width: number; height: number }> = {
      fgqb: { width: 92, height: 38 },
      qg: { width: 64, height: 38 },
      tylg: { width: 170, height: 38 },
      qgyrbq: { width: 112, height: 38 },
      qgjs: { width: 140, height: 38 },
      'lp-eg': { width: 38, height: 22 },
      'lp-zq': { width: 38, height: 22 },
      'lp-up': { width: 72, height: 22 },
    }

    const patches = resolveNovakMeasuredOverlaps(nodes, dims, connections)
    const posById = new Map(nodes.map((n) => [n.id, { ...n.position }]))
    for (const p of patches) {
      posById.set(p.id, { x: p.x, y: p.y })
    }

    const floatingBoxes: Record<string, FloatingNodeBox> = {}
    for (const n of nodes) {
      const pos = posById.get(n.id) ?? n.position
      const d = dims[n.id]
      floatingBoxes[n.id] = {
        id: n.id,
        x: pos.x,
        y: pos.y,
        width: d.width,
        height: d.height,
        isLinkingPhrase: n.type === 'linking_phrase',
        isCrossLink: n.data?.isCrossLink === true,
        branchGroup: typeof n.data?.branchGroup === 'string' ? n.data.branchGroup : undefined,
      }
    }
    const floatingLinks: FloatingEdgeLink[] = connections.map((c) => ({
      id: c.id,
      source: c.source,
      target: c.target,
      hasTargetArrow: c.arrowheadDirection === 'target',
    }))
    const lookup = (id: string) => floatingBoxes[id] ?? null

    // Vertical parent-child stem (秦国 -> 例如 -> 秦国由弱变强) stays crisp and straight!
    const eg1 = computeConceptMapEdgePath(floatingLinks[0], lookup, floatingLinks)
    const eg2 = computeConceptMapEdgePath(floatingLinks[1], lookup, floatingLinks)
    expect(eg1?.isCurved).toBe(false)
    expect(eg2?.isCurved).toBe(false)

    // Wide crossing diagonal (富国强兵 -> 增强 -> 秦国军事力量增强) bows cleanly into a smooth curve!
    const zq1 = computeConceptMapEdgePath(floatingLinks[2], lookup, floatingLinks)
    const zq2 = computeConceptMapEdgePath(floatingLinks[3], lookup, floatingLinks)
    expect(zq1?.isCurved).toBe(true)
    expect(zq2?.isCurved).toBe(true)

    // 1-level upward cross-link (秦国军事力量增强 -> 提供条件给 -> 为秦统一六国奠定基础) bows cleanly into a smooth curve!
    const up1 = computeConceptMapEdgePath(floatingLinks[4], lookup, floatingLinks)
    const up2 = computeConceptMapEdgePath(floatingLinks[5], lookup, floatingLinks)
    expect(up1?.isCurved).toBe(true)
    expect(up2?.isCurved).toBe(true)
  })
})
