import { ref } from 'vue'

import { createPinia, setActivePinia } from 'pinia'

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import {
  closeNovakConceptMapGenerateModal,
  openNovakConceptMapGenerateModal,
  useNovakConceptMapGenerate,
} from '@/composables/novakConceptMap/useNovakConceptMapGenerate'
import { useAuthStore, useDiagramStore } from '@/stores'
import * as apiModule from '@/utils/api'

vi.mock('@/composables/canvas/useDiagramKnowledgeSelection', () => ({
  useDiagramKnowledgeSelection: () => ({
    packageIdForGenerate: ref(null),
  }),
}))

vi.mock('@/composables/core/notifications', () => ({
  showReplacingNotification: vi.fn(),
  dismissReplacingNotification: vi.fn(),
}))

vi.mock('@/composables/core/useNotifications', () => ({
  useNotifications: () => ({
    success: vi.fn(),
    warning: vi.fn(),
    warningKey: vi.fn(),
    info: vi.fn(),
    infoKey: vi.fn(),
    error: vi.fn(),
    errorKey: vi.fn(),
  }),
}))

function createSseResponse(events: Array<Record<string, unknown>>): Response {
  const encoder = new TextEncoder()
  const payload = events.map((ev) => `data: ${JSON.stringify(ev)}\n\n`).join('')
  const stream = new ReadableStream<Uint8Array>({
    start(controller) {
      controller.enqueue(encoder.encode(payload))
      controller.close()
    },
  })
  return new Response(stream, {
    status: 200,
    headers: { 'Content-Type': 'text/event-stream' },
  })
}

describe('useNovakConceptMapGenerate', () => {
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
    closeNovakConceptMapGenerateModal()
  })

  afterEach(() => {
    vi.restoreAllMocks()
    closeNovakConceptMapGenerateModal()
  })

  it('pre-fills focus question from active Novak canvas and strips localized prefix', () => {
    const diagramStore = useDiagramStore()
    diagramStore.loadFromSpec(
      {
        type: 'concept_map',
        focus_question: '为什么地球上会有四季变化？',
        nodes: [
          {
            id: 'focus-question',
            type: 'topic',
            text: '焦点问题：为什么地球上会有四季变化？',
            position: { x: 200, y: 20 },
            data: { novakRole: 'focus_question' },
          },
          {
            id: 'c1',
            type: 'branch',
            text: '四季',
            position: { x: 240, y: 120 },
            data: { novakRole: 'root' },
          },
        ],
        connections: [],
      },
      'concept_map'
    )

    const gen = useNovakConceptMapGenerate()
    openNovakConceptMapGenerateModal()

    expect(gen.isOpen.value).toBe(true)
    expect(gen.focusQuestionInput.value).toBe('为什么地球上会有四季变化？')
  })

  it('streams SSE progress events and loads the compiled Novak Canvas Persist Spec', async () => {
    const authStore = useAuthStore()
    authStore.user = { id: 1, username: 'tester', role: 'teacher' } as never
    authStore.token = 'test-token'

    const diagramStore = useDiagramStore()
    const compiledSpec = {
      type: 'concept_map',
      topic: '焦点问题：光合作用如何将光能转化为化学能？',
      focus_question: '光合作用如何将光能转化为化学能？',
      nodes: [
        {
          id: 'focus-question',
          type: 'topic',
          text: '焦点问题：光合作用如何将光能转化为化学能？',
          position: { x: 200, y: 16 },
          data: { novakRole: 'focus_question' },
        },
        {
          id: 'c1',
          type: 'branch',
          text: '光合作用',
          position: { x: 240, y: 120 },
          data: { novakRole: 'root', level: 0 },
        },
        {
          id: 'lp-1',
          type: 'linking_phrase',
          text: '起始于',
          position: { x: 250, y: 185 },
          data: { novakRole: 'linking_phrase' },
        },
        {
          id: 'c2',
          type: 'branch',
          text: '光反应',
          position: { x: 240, y: 250 },
          data: { novakRole: 'concept', level: 1 },
        },
      ],
      connections: [
        {
          id: 'e-c1-lp-1',
          source: 'c1',
          target: 'lp-1',
          arrowheadDirection: 'none',
          arrowheadLocked: true,
          handlesLocked: true,
        },
        {
          id: 'e-lp-1-c2',
          source: 'lp-1',
          target: 'c2',
          arrowheadDirection: 'target',
          arrowheadLocked: true,
          handlesLocked: true,
        },
      ],
    }

    const authFetchSpy = vi.spyOn(apiModule, 'authFetch').mockResolvedValue(
      createSseResponse([
        { event: 'accepted' },
        {
          event: 'progress',
          stage: 'focus_analyzer',
          stage_index: 1,
          stage_total: 5,
          message: '正在解析焦点问题与知识维度...',
        },
        {
          event: 'progress',
          stage: 'compile_layout',
          stage_index: 5,
          stage_total: 5,
          message: '正在折叠共享连接短语并计算零重叠排版...',
        },
        {
          event: 'complete',
          success: true,
          diagram_type: 'concept_map',
          spec: compiledSpec,
        },
      ])
    )

    const gen = useNovakConceptMapGenerate()
    openNovakConceptMapGenerateModal('光合作用如何将光能转化为化学能？')
    const ok = await gen.submitGeneration()

    expect(ok).toBe(true)
    expect(gen.isOpen.value).toBe(false)
    expect(gen.isGenerating.value).toBe(false)
    expect(authFetchSpy).toHaveBeenCalledTimes(1)
    const [url, init] = authFetchSpy.mock.calls[0]
    expect(url).toBe('/api/generate_graph/stream')
    const sentBody = JSON.parse(String(init?.body))
    expect(sentBody.diagram_type).toBe('concept_map')
    expect(sentBody.prompt).toBe('光合作用如何将光能转化为化学能？')

    expect(diagramStore.type).toBe('concept_map')
    expect(diagramStore.data?.nodes.map((n) => n.id)).toEqual([
      'focus-question',
      'c1',
      'lp-1',
      'c2',
    ])
    expect(diagramStore.data?.connections).toHaveLength(2)
  })
})
