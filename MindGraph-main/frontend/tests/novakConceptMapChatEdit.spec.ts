import { createPinia, setActivePinia } from 'pinia'

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import {
  executeNovakConceptMapChatEdit,
  resolveLocalAddedNodeOverlaps,
} from '@/composables/novakConceptMap/useNovakConceptMapChatEdit'
import {
  buildConceptMapOneSentenceGuideRows,
  buildConceptMapOneSentenceSuggestions,
  conceptMapOneSentenceWelcome,
} from '@/config/conceptMapOneSentenceSuggestions'
import { useDiagramStore } from '@/stores'
import type { DiagramNode } from '@/types'
import * as apiModule from '@/utils/api'

describe('Novak concept-map conversational edit', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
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
  })

  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('applies chat-edit mutations with theme colors, undo history, and added-node selection', async () => {
    const diagramStore = useDiagramStore()
    diagramStore.loadFromSpec(
      {
        type: 'concept_map',
        focus_question: '为什么地球上会有四季变化？',
        _mindmap_theme: 'emerald',
        nodes: [
          {
            id: 'focus-question',
            type: 'topic',
            text: '焦点问题：为什么地球上会有四季变化？',
            position: { x: 200, y: 16 },
            data: { novakRole: 'focus_question' },
          },
          {
            id: 'c1',
            type: 'branch',
            text: '四季',
            position: { x: 260, y: 110 },
            data: { novakRole: 'root', level: 0 },
          },
        ],
        connections: [],
      },
      'concept_map'
    )
    diagramStore.selectNodes(['c1'])

    const mutatedSpec = {
      type: 'concept_map',
      focus_question: '为什么地球上会有四季变化？',
      nodes: [
        ...(diagramStore.data?.nodes ?? []),
        {
          id: 'c-new-1',
          type: 'branch',
          text: '太阳光照量',
          position: { x: 140, y: 270 },
          data: { novakRole: 'concept', level: 1 },
        },
        {
          id: 'c-new-2',
          type: 'branch',
          text: '白昼长度',
          position: { x: 340, y: 270 },
          data: { novakRole: 'concept', level: 1 },
        },
        {
          id: 'c-new-3',
          type: 'branch',
          text: '太阳地平高度',
          position: { x: 540, y: 270 },
          data: { novakRole: 'concept', level: 1 },
        },
        {
          id: 'lp-new-1',
          type: 'linking_phrase',
          text: '决定于',
          position: { x: 280, y: 190 },
          data: { novakRole: 'linking_phrase' },
        },
      ],
      connections: [
        {
          id: 'e-new-1',
          source: 'c1',
          target: 'lp-new-1',
          arrowheadDirection: 'none',
          arrowheadLocked: true,
          handlesLocked: false,
        },
        {
          id: 'e-new-2',
          source: 'lp-new-1',
          target: 'c-new-1',
          arrowheadDirection: 'target',
          arrowheadLocked: true,
          handlesLocked: false,
        },
      ],
    }

    const fetchSpy = vi.spyOn(apiModule, 'authFetch').mockResolvedValue(
      new Response(
        JSON.stringify({
          success: true,
          mutated: true,
          reply: '已在「四季」附近拓展了 3 个相互关联的新概念。',
          spec: mutatedSpec,
          summary: {
            added_node_ids: ['c-new-1', 'c-new-2', 'c-new-3', 'lp-new-1'],
            deleted_node_ids: [],
            updated_node_ids: [],
            added_connection_ids: ['e-new-1', 'e-new-2'],
            deleted_connection_ids: [],
            expanded_anchor_id: 'c1',
          },
          clarify_choices: [],
        }),
        { status: 200, headers: { 'Content-Type': 'application/json' } }
      )
    )

    const outcome = await executeNovakConceptMapChatEdit({
      instruction: '在四季附近拓展部分内容',
      diagramStore,
      history: [],
      language: 'zh',
      canvasModelChoice: 'express',
      customLlmEnabled: false,
    })

    expect(fetchSpy).toHaveBeenCalledTimes(1)
    expect(outcome.ok).toBe(true)
    expect(outcome.mutated).toBe(true)
    expect(diagramStore.data?.nodes?.length).toBe(6)
    expect(diagramStore.selectedNodes).toEqual(['c-new-1', 'c-new-2', 'c-new-3'])

    // Newly added concept inherits active emerald theme; linking_phrase stays borderless/unfilled.
    const addedConcept = diagramStore.data?.nodes?.find((n) => n.id === 'c-new-1')
    const addedPhrase = diagramStore.data?.nodes?.find((n) => n.id === 'lp-new-1')
    expect(addedConcept?.style?.borderColor).toBeTruthy()
    expect(addedConcept?.style?.borderColor).not.toBe('#1B2A7A')
    expect(addedPhrase?.style?.backgroundColor).toBeUndefined()

    // Undo cleanly reverts to the 2-node baseline.
    expect(diagramStore.canUndo).toBe(true)
    diagramStore.undo()
    expect(diagramStore.data?.nodes?.length).toBe(2)
  })

  it('nudges only newly added nodes during local overlap clearance', () => {
    const nodes: DiagramNode[] = [
      { id: 'old-1', type: 'branch', text: '已有概念', position: { x: 100, y: 100 } },
      { id: 'new-1', type: 'branch', text: '新增概念', position: { x: 120, y: 105 } },
    ]
    const patches = resolveLocalAddedNodeOverlaps(nodes, ['new-1'], {
      'old-1': { width: 120, height: 40 },
      'new-1': { width: 120, height: 40 },
    })
    expect(patches.length).toBe(1)
    expect(patches[0].id).toBe('new-1')
    expect(patches[0].x !== 120 || patches[0].y !== 105).toBe(true)
  })

  it('builds dynamic concept-map suggestions and action guide rows from live canvas nodes', () => {
    const nodes: DiagramNode[] = [
      { id: 'focus-question', type: 'topic', text: '焦点问题：为什么地球上会有四季变化？' },
      { id: 'c1', type: 'branch', text: '四季', data: { novakRole: 'root' } },
      { id: 'c2', type: 'branch', text: '太阳光照量' },
      { id: 'c3', type: 'branch', text: '白昼长度' },
      { id: 'lp1', type: 'linking_phrase', text: '决定于' },
    ]
    const zhSuggestions = buildConceptMapOneSentenceSuggestions(nodes, true)
    expect(zhSuggestions[0]).toContain('太阳光照量')
    expect(zhSuggestions.some((s) => s.includes('决定于'))).toBe(true)

    const guideRows = buildConceptMapOneSentenceGuideRows(nodes, true)
    expect(guideRows.some((r) => r.id === 'expand_around_node')).toBe(true)
    expect(guideRows.some((r) => r.id === 'add_link')).toBe(true)
    expect(guideRows.some((r) => r.id === 'delete_link')).toBe(true)
    expect(conceptMapOneSentenceWelcome(true)).toContain('3 个')
  })
})
