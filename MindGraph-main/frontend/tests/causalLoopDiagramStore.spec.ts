import { createPinia, setActivePinia } from 'pinia'

import { beforeEach, describe, expect, it, vi } from 'vitest'

import { diagramInsertActions } from '@/canvas-ribbon/diagramInsertActions'
import {
  resolveEnterKeyEvent,
  resolveTabKeyEvent,
} from '@/composables/canvasPage/canvasPageEditorShortcutRouting'
import { resolveDiagramTypeFromPrompt } from '@/composables/canvasPage/diagramTypeFromPrompt'
import {
  getDefaultDiagramName,
  getDiagramTypeDisplayName,
} from '@/composables/editor/useDiagramLabels'
import { useDiagramStore } from '@/stores/diagram'
import { VALID_DIAGRAM_TYPES } from '@/stores/diagram/constants'

describe('causal_loop_diagram store & canvas integration', () => {
  beforeEach(() => {
    if (typeof window !== 'undefined' && typeof window.matchMedia !== 'function') {
      Object.defineProperty(window, 'matchMedia', {
        writable: true,
        configurable: true,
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

  it('registers causal_loop_diagram in VALID_DIAGRAM_TYPES and loads default template', () => {
    expect(VALID_DIAGRAM_TYPES).toContain('causal_loop_diagram')

    const store = useDiagramStore()
    expect(store.setDiagramType('causal_loop_diagram')).toBe(true)
    expect(store.type).toBe('causal_loop_diagram')

    expect(store.loadDefaultTemplate('causal_loop_diagram')).toBe(true)
    expect(store.data?.type).toBe('causal_loop_diagram')
    expect((store.data?.nodes ?? []).length).toBeGreaterThanOrEqual(6)
    expect((store.data?.connections ?? []).length).toBeGreaterThanOrEqual(5)

    // Variable nodes, loop badges, and the dynamic-question banner must stay draggable
    expect(store.vueFlowNodes.length).toBeGreaterThanOrEqual(6)
    expect(store.vueFlowNodes.every((n) => n.draggable === true)).toBe(true)

    // Arc edges must be selectable cldArc edges with polarity preserved
    expect(store.vueFlowEdges.length).toBeGreaterThanOrEqual(5)
    expect(store.vueFlowEdges.every((e) => e.type === 'cldArc' && e.selectable === true)).toBe(true)
  })

  it('preserves CLD metadata in getSpecForSave', () => {
    const store = useDiagramStore()
    expect(store.loadDefaultTemplate('causal_loop_diagram')).toBe(true)

    const saved = store.getSpecForSave()
    expect(saved).not.toBeNull()
    expect(saved?.type).toBe('causal_loop_diagram')
    expect(typeof saved?.dynamic_question).toBe('string')
    expect(saved?.archetype).toBe('fixes_that_fail')
    expect(saved?.cld_polarity_mode).toBe('plus_minus')
    expect(saved?.cld_loop_badge_style).toBe('rb')
    expect(saved?.cld_node_style_preset).toBe('kumu_card')
  })

  it('provides localized labels, prompt alias detection, insert action, and shortcut guards', () => {
    expect(getDiagramTypeDisplayName('causal_loop_diagram', 'zh')).toBe('因果循环图')
    expect(getDefaultDiagramName('causal_loop_diagram', 'zh')).toBe('新因果循环图')
    expect(getDefaultDiagramName('causal_loop_diagram', 'en')).toBe('New Causal Loop Diagram')

    expect(resolveDiagramTypeFromPrompt('用因果循环图分析熬夜刷题成绩下滑')).toBe(
      'causal_loop_diagram'
    )
    expect(resolveDiagramTypeFromPrompt('Build a causal loop diagram for climate tipping')).toBe(
      'causal_loop_diagram'
    )

    expect(diagramInsertActions('causal_loop_diagram')).toEqual([
      { id: 'node', labelKey: 'canvas.toolbar.addNode', needsSelection: false },
    ])
    expect(resolveTabKeyEvent('causal_loop_diagram')).toBeNull()
    expect(resolveEnterKeyEvent('causal_loop_diagram')).toBeNull()
  })
})
