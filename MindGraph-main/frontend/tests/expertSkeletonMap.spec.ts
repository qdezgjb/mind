import { nextTick } from 'vue'

import { createPinia, setActivePinia } from 'pinia'

import { beforeEach, describe, expect, it, vi } from 'vitest'

import { eventBus } from '@/composables/core/useEventBus'
import {
  addSkeletonConceptsToCanvas,
  exitExpertSkeletonMap,
  extractExpertSkeletonFromData,
  resetExpertSkeletonSession,
  restoreFullMapFromExpertSkeleton,
  startExpertSkeletonMap,
  useExpertSkeletonMap,
} from '@/composables/novakConceptMap/useExpertSkeletonMap'
import { useDiagramStore } from '@/stores/diagram'
import type { DiagramData } from '@/types'

function buildPhysicsElectromagneticMap(): DiagramData {
  return {
    type: 'concept_map',
    _mindmap_theme: 'rainbow',
    focus_question: '高中物理的电磁场综合答题的解题思路是什么',
    nodes: [
      {
        id: 'focus-question',
        type: 'topic',
        text: '焦点问题：高中物理的电磁场综合答题的解题思路是什么',
        position: { x: 400, y: 10 },
        data: { novakRole: 'focus_question' },
      },
      {
        id: 'c1',
        type: 'branch',
        text: '电磁场综合解题',
        position: { x: 460, y: 90 },
        data: { novakRole: 'root', level: 0, branchGroup: 'root' },
      },
      // Root -> L1 linking phrases
      { id: 'lp-r1', type: 'linking_phrase', text: '首先进行', position: { x: 260, y: 160 } },
      { id: 'lp-r2', type: 'linking_phrase', text: '进而建构', position: { x: 420, y: 160 } },
      { id: 'lp-r3', type: 'linking_phrase', text: '可选用', position: { x: 560, y: 160 } },
      { id: 'lp-r4', type: 'linking_phrase', text: '还需处理', position: { x: 720, y: 160 } },
      // Level 1 nodes (left-to-right)
      {
        id: 'l1-field',
        type: 'branch',
        text: '场与力的分析',
        position: { x: 140, y: 230 },
        data: { novakRole: 'concept', level: 1, branchGroup: 'field_force' },
      },
      {
        id: 'l1-motion',
        type: 'branch',
        text: '运动模型建构',
        position: { x: 380, y: 245 },
        data: { novakRole: 'concept', level: 1, branchGroup: 'motion_model' },
      },
      {
        id: 'l1-energy',
        type: 'branch',
        text: '能量与动量方法',
        position: { x: 610, y: 255 },
        data: { novakRole: 'concept', level: 1, branchGroup: 'energy_momentum' },
      },
      {
        id: 'l1-induction',
        type: 'branch',
        text: '电磁感应综合',
        position: { x: 840, y: 235 },
        data: { novakRole: 'concept', level: 1, branchGroup: 'em_induction' },
      },
      // Branch 1: 场与力的分析 (4 subordinate concepts)
      { id: 'lp-f1', type: 'linking_phrase', text: '需明确', position: { x: 80, y: 310 } },
      { id: 'lp-f2', type: 'linking_phrase', text: '计算', position: { x: 200, y: 310 } },
      { id: 'lp-f3', type: 'linking_phrase', text: '参与', position: { x: 220, y: 450 } },
      {
        id: 'c-f1',
        type: 'branch',
        text: '电场与磁场分布',
        position: { x: 20, y: 380 },
        data: { novakRole: 'concept', level: 2, branchGroup: 'field_force' },
      },
      {
        id: 'c-f2',
        type: 'branch',
        text: '电场力F=qE',
        position: { x: 160, y: 390 },
        data: { novakRole: 'concept', level: 2, branchGroup: 'field_force' },
      },
      {
        id: 'c-f3',
        type: 'branch',
        text: '洛伦兹力F=qvB',
        position: { x: 260, y: 385 },
        data: { novakRole: 'concept', level: 2, branchGroup: 'field_force' },
      },
      {
        id: 'c-f4',
        type: 'branch',
        text: '带电粒子受力分析',
        position: { x: 210, y: 520 },
        data: { novakRole: 'concept', level: 3, branchGroup: 'field_force' },
      },
      // Cross-link phrase from 场与力的分析 -> 运动模型建构
      {
        id: 'lp-cross-fm',
        type: 'linking_phrase',
        text: '决定',
        position: { x: 350, y: 490 },
        data: { novakRole: 'linking_phrase', isCrossLink: true },
      },
      // Branch 2: 运动模型建构 (5 subordinate concepts)
      { id: 'lp-m1', type: 'linking_phrase', text: '可抽象为', position: { x: 390, y: 320 } },
      { id: 'lp-m2', type: 'linking_phrase', text: '依赖于', position: { x: 430, y: 480 } },
      { id: 'lp-m3', type: 'linking_phrase', text: '例如', position: { x: 520, y: 480 } },
      {
        id: 'c-m1',
        type: 'branch',
        text: '直线加速模型',
        position: { x: 320, y: 410 },
        data: { novakRole: 'concept', level: 2, branchGroup: 'motion_model' },
      },
      {
        id: 'c-m2',
        type: 'branch',
        text: '类平抛运动模型',
        position: { x: 390, y: 425 },
        data: { novakRole: 'concept', level: 2, branchGroup: 'motion_model' },
      },
      {
        id: 'c-m3',
        type: 'branch',
        text: '匀速圆周运动模型',
        position: { x: 480, y: 405 },
        data: { novakRole: 'concept', level: 2, branchGroup: 'motion_model' },
      },
      {
        id: 'c-m4',
        type: 'branch',
        text: '几何关系与轨迹圆心',
        position: { x: 410, y: 550 },
        data: { novakRole: 'concept', level: 3, branchGroup: 'motion_model' },
      },
      {
        id: 'c-m5',
        type: 'branch',
        text: '加速后垂直进入磁场做圆周运动',
        position: { x: 540, y: 545 },
        data: { novakRole: 'example', level: 3, branchGroup: 'motion_model' },
      },
      // Branch 3: 能量与动量方法 (3 subordinate concepts)
      { id: 'lp-e1', type: 'linking_phrase', text: '可选用', position: { x: 615, y: 325 } },
      { id: 'lp-e2', type: 'linking_phrase', text: '需判断', position: { x: 650, y: 470 } },
      {
        id: 'c-e1',
        type: 'branch',
        text: '动能定理与能量守恒',
        position: { x: 570, y: 390 },
        data: { novakRole: 'concept', level: 2, branchGroup: 'energy_momentum' },
      },
      {
        id: 'c-e2',
        type: 'branch',
        text: '动量定理与动量守恒',
        position: { x: 690, y: 395 },
        data: { novakRole: 'concept', level: 2, branchGroup: 'energy_momentum' },
      },
      {
        id: 'c-e3',
        type: 'branch',
        text: '电场力做功与磁场不做功',
        position: { x: 700, y: 540 },
        data: { novakRole: 'concept', level: 3, branchGroup: 'energy_momentum' },
      },
      // Branch 4: 电磁感应综合 (3 subordinate concepts)
      { id: 'lp-i1', type: 'linking_phrase', text: '核心依据', position: { x: 840, y: 315 } },
      { id: 'lp-i2', type: 'linking_phrase', text: '需结合', position: { x: 790, y: 445 } },
      { id: 'lp-i3', type: 'linking_phrase', text: '常应用于', position: { x: 910, y: 455 } },
      {
        id: 'c-i1',
        type: 'branch',
        text: '法拉第电磁感应定律',
        position: { x: 830, y: 380 },
        data: { novakRole: 'concept', level: 2, branchGroup: 'em_induction' },
      },
      {
        id: 'c-i2',
        type: 'branch',
        text: '楞次定律与感应电流',
        position: { x: 770, y: 495 },
        data: { novakRole: 'concept', level: 3, branchGroup: 'em_induction' },
      },
      {
        id: 'c-i3',
        type: 'branch',
        text: '导体棒切割磁感线',
        position: { x: 930, y: 540 },
        data: { novakRole: 'example', level: 3, branchGroup: 'em_induction' },
      },
    ],
    connections: [
      // Root -> L1
      { id: 'e-r1a', source: 'c1', target: 'lp-r1', arrowheadDirection: 'none' },
      { id: 'e-r1b', source: 'lp-r1', target: 'l1-field', arrowheadDirection: 'target' },
      { id: 'e-r2a', source: 'c1', target: 'lp-r2', arrowheadDirection: 'none' },
      { id: 'e-r2b', source: 'lp-r2', target: 'l1-motion', arrowheadDirection: 'target' },
      { id: 'e-r3a', source: 'c1', target: 'lp-r3', arrowheadDirection: 'none' },
      { id: 'e-r3b', source: 'lp-r3', target: 'l1-energy', arrowheadDirection: 'target' },
      { id: 'e-r4a', source: 'c1', target: 'lp-r4', arrowheadDirection: 'none' },
      { id: 'e-r4b', source: 'lp-r4', target: 'l1-induction', arrowheadDirection: 'target' },
      // Branch 1
      { id: 'e-f1a', source: 'l1-field', target: 'lp-f1', arrowheadDirection: 'none' },
      { id: 'e-f1b', source: 'lp-f1', target: 'c-f1', arrowheadDirection: 'target' },
      { id: 'e-f2a', source: 'l1-field', target: 'lp-f2', arrowheadDirection: 'none' },
      { id: 'e-f2b', source: 'lp-f2', target: 'c-f2', arrowheadDirection: 'target' },
      { id: 'e-f2c', source: 'lp-f2', target: 'c-f3', arrowheadDirection: 'target' },
      { id: 'e-f3a', source: 'c-f2', target: 'lp-f3', arrowheadDirection: 'none' },
      { id: 'e-f3b', source: 'c-f3', target: 'lp-f3', arrowheadDirection: 'none' },
      { id: 'e-f3c', source: 'lp-f3', target: 'c-f4', arrowheadDirection: 'target' },
      // Cross-link from c-f4 -> motion models
      { id: 'e-xf1', source: 'c-f4', target: 'lp-cross-fm', arrowheadDirection: 'none' },
      { id: 'e-xf2', source: 'lp-cross-fm', target: 'c-m1', arrowheadDirection: 'target' },
      { id: 'e-xf3', source: 'lp-cross-fm', target: 'c-m2', arrowheadDirection: 'target' },
      { id: 'e-xf4', source: 'lp-cross-fm', target: 'c-m3', arrowheadDirection: 'target' },
      // Branch 2
      { id: 'e-m1a', source: 'l1-motion', target: 'lp-m1', arrowheadDirection: 'none' },
      { id: 'e-m1b', source: 'lp-m1', target: 'c-m1', arrowheadDirection: 'target' },
      { id: 'e-m1c', source: 'lp-m1', target: 'c-m2', arrowheadDirection: 'target' },
      { id: 'e-m1d', source: 'lp-m1', target: 'c-m3', arrowheadDirection: 'target' },
      { id: 'e-m2a', source: 'c-m3', target: 'lp-m2', arrowheadDirection: 'none' },
      { id: 'e-m2b', source: 'lp-m2', target: 'c-m4', arrowheadDirection: 'target' },
      { id: 'e-m3a', source: 'c-m3', target: 'lp-m3', arrowheadDirection: 'none' },
      { id: 'e-m3b', source: 'lp-m3', target: 'c-m5', arrowheadDirection: 'target' },
      // Branch 3
      { id: 'e-e1a', source: 'l1-energy', target: 'lp-e1', arrowheadDirection: 'none' },
      { id: 'e-e1b', source: 'lp-e1', target: 'c-e1', arrowheadDirection: 'target' },
      { id: 'e-e1c', source: 'lp-e1', target: 'c-e2', arrowheadDirection: 'target' },
      { id: 'e-e2a', source: 'c-e1', target: 'lp-e2', arrowheadDirection: 'none' },
      { id: 'e-e2b', source: 'lp-e2', target: 'c-e3', arrowheadDirection: 'target' },
      // Branch 4
      { id: 'e-i1a', source: 'l1-induction', target: 'lp-i1', arrowheadDirection: 'none' },
      { id: 'e-i1b', source: 'lp-i1', target: 'c-i1', arrowheadDirection: 'target' },
      { id: 'e-i2a', source: 'c-i1', target: 'lp-i2', arrowheadDirection: 'none' },
      { id: 'e-i2b', source: 'lp-i2', target: 'c-i2', arrowheadDirection: 'target' },
      { id: 'e-i3a', source: 'c-i1', target: 'lp-i3', arrowheadDirection: 'none' },
      { id: 'e-i3b', source: 'lp-i3', target: 'c-i3', arrowheadDirection: 'target' },
    ],
  }
}

describe('Expert Skeleton Concept Map (专家骨架图)', () => {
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
    resetExpertSkeletonSession()
  })

  it('retains only Focus Question + Root + Level-1 nodes and groups deeper concepts accurately per branch', () => {
    const extraction = extractExpertSkeletonFromData(buildPhysicsElectromagneticMap())
    expect(extraction).not.toBeNull()
    if (!extraction) return

    // Skeleton retains Focus Question + Root + 4 L1 nodes + 4 Root->L1 linking phrases = 10 nodes, 8 edges.
    const skeletonNodeIds = extraction.skeletonData.nodes.map((n) => n.id)
    expect(skeletonNodeIds).toEqual(
      expect.arrayContaining([
        'focus-question',
        'c1',
        'lp-r1',
        'lp-r2',
        'lp-r3',
        'lp-r4',
        'l1-field',
        'l1-motion',
        'l1-energy',
        'l1-induction',
      ])
    )
    expect(extraction.skeletonData.nodes).toHaveLength(10)
    expect(extraction.skeletonData.connections).toHaveLength(8)

    // Direction tabs match the retained Level-1 nodes left-to-right.
    expect(extraction.branches.map((b) => b.name)).toEqual([
      '场与力的分析',
      '运动模型建构',
      '能量与动量方法',
      '电磁感应综合',
    ])

    // Exact subordinate concepts per branch without cross-link leakage.
    expect(extraction.branches[0].items.map((item) => item.text)).toEqual([
      '电场与磁场分布',
      '电场力F=qE',
      '洛伦兹力F=qvB',
      '带电粒子受力分析',
    ])
    expect(extraction.branches[1].items.map((item) => item.text)).toEqual([
      '直线加速模型',
      '类平抛运动模型',
      '匀速圆周运动模型',
      '几何关系与轨迹圆心',
      '加速后垂直进入磁场做圆周运动',
    ])
    expect(extraction.branches[2].items.map((item) => item.text)).toEqual([
      '动能定理与能量守恒',
      '动量定理与动量守恒',
      '电场力做功与磁场不做功',
    ])
    expect(extraction.branches[3].items.map((item) => item.text)).toEqual([
      '法拉第电磁感应定律',
      '楞次定律与感应电流',
      '导体棒切割磁感线',
    ])
    expect(extraction.totalExtractedConcepts).toBe(15)
  })

  it('groups concepts accurately via downward backbone BFS even without Novak branchGroup metadata', () => {
    const manualData = buildPhysicsElectromagneticMap()
    manualData.nodes = manualData.nodes.map((node) => {
      if (node.id === 'focus-question' || node.type === 'linking_phrase') return node
      return { ...node, data: undefined }
    })

    const extraction = extractExpertSkeletonFromData(manualData)
    expect(extraction).not.toBeNull()
    if (!extraction) return

    expect(extraction.rootNode.id).toBe('c1')
    expect(extraction.branches.map((b) => b.name)).toEqual([
      '场与力的分析',
      '运动模型建构',
      '能量与动量方法',
      '电磁感应综合',
    ])
    expect(extraction.branches[0].items.map((item) => item.text)).toEqual([
      '电场与磁场分布',
      '电场力F=qE',
      '洛伦兹力F=qvB',
      '带电粒子受力分析',
    ])
  })

  it('activates skeleton mode, adds selected concepts back to canvas, and restores full map cleanly', async () => {
    const store = useDiagramStore()
    store.updateDiagram({ type: 'concept_map', data: buildPhysicsElectromagneticMap() })
    const originalNodeCount = store.data?.nodes.length ?? 0

    const fitSpy = vi.fn()
    eventBus.on('view:fit_to_nodes_requested', fitSpy)

    const result = startExpertSkeletonMap(store)
    await nextTick()
    eventBus.off('view:fit_to_nodes_requested', fitSpy)

    expect(result).toEqual({ ok: true, branchCount: 4, conceptCount: 15 })
    expect(store.data?.nodes).toHaveLength(10)
    expect(fitSpy).toHaveBeenCalledTimes(1)

    const skeleton = useExpertSkeletonMap()
    expect(skeleton.isOpen.value).toBe(true)
    expect(skeleton.branches.value).toHaveLength(4)
    expect(skeleton.activeBranchId.value).toBe('l1-field')

    // Adding two selected items from '场与力的分析' spawns 2 unconnected concept nodes beneath l1-field.
    const toAdd = skeleton.branches.value[0].items.slice(0, 2)
    const addedIds = addSkeletonConceptsToCanvas(store, 'l1-field', toAdd)
    expect(addedIds).toHaveLength(2)
    expect(store.data?.nodes).toHaveLength(12)

    // Exiting Expert Skeleton mode restores all original nodes & resets the session cleanly.
    expect(exitExpertSkeletonMap(store)).toBe(true)
    expect(store.data?.nodes).toHaveLength(originalNodeCount)
    expect(skeleton.isOpen.value).toBe(false)
    expect(skeleton.branches.value).toEqual([])

    // Re-entering Expert Skeleton mode after exiting extracts all 4 branches & 15 concepts fresh.
    const reentered = startExpertSkeletonMap(store)
    expect(reentered).toEqual({ ok: true, branchCount: 4, conceptCount: 15 })
    expect(restoreFullMapFromExpertSkeleton(store)).toBe(true)
    expect(store.data?.nodes).toHaveLength(originalNodeCount)
  })
})
