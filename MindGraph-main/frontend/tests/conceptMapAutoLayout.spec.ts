import { createPinia, setActivePinia } from 'pinia'

import { beforeEach, describe, expect, it, vi } from 'vitest'

import { useConceptMapAutoLayout } from '@/composables/novakConceptMap/useConceptMapAutoLayout'
import { useAuthStore } from '@/stores/auth'
import { useDiagramStore } from '@/stores/diagram'

const { authFetchMock, notifySuccessMock, notifyWarningMock, notifyWarningKeyMock } = vi.hoisted(
  () => ({
    authFetchMock: vi.fn(),
    notifySuccessMock: vi.fn(),
    notifyWarningMock: vi.fn(),
    notifyWarningKeyMock: vi.fn(),
  })
)

vi.mock('@/utils/api', () => ({
  authFetch: authFetchMock,
}))

vi.mock('@/composables/core/useNotifications', () => ({
  useNotifications: () => ({
    success: notifySuccessMock,
    warning: notifyWarningMock,
    warningKey: notifyWarningKeyMock,
    info: vi.fn(),
    error: vi.fn(),
  }),
}))

vi.mock('@/composables/collab/useCollabGuestAiGate', () => ({
  useCollabGuestAiGate: () => ({
    aiBlockedByCollab: { value: false },
    guardCollabGuestAi: () => true,
    notifyCollabGuestAiBlocked: vi.fn(),
  }),
}))

vi.mock('@/composables/learningSpace/useLearningAiGate', () => ({
  useLearningAiGate: () => ({
    showCanvasAiFeatures: { value: true },
    requireCapability: () => true,
  }),
}))

vi.mock('@/composables/llm/useOrgCustomLlm', () => ({
  useOrgCustomLlm: () => ({
    customLlmEnabled: { value: false },
  }),
}))

describe('useConceptMapAutoLayout', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    Object.defineProperty(window, 'matchMedia', {
      writable: true,
      value: vi.fn().mockImplementation((query: string) => ({
        matches: false,
        media: query,
        onchange: null,
        addEventListener: vi.fn(),
        removeEventListener: vi.fn(),
        addListener: vi.fn(),
        removeListener: vi.fn(),
        dispatchEvent: vi.fn(),
      })),
    })
    setActivePinia(createPinia())
    const authStore = useAuthStore()
    authStore.user = { id: 1, username: 'tester', role: 'teacher' } as never
    authStore.accessToken = 'test-token'
  })

  it('warns without API call when fewer than two concept nodes exist', async () => {
    const diagramStore = useDiagramStore()
    diagramStore.loadFromSpec(
      {
        type: 'concept_map',
        nodes: [
          {
            id: 'focus-question',
            type: 'topic',
            text: '焦点问题：能量',
            position: { x: 200, y: 16 },
            data: { novakRole: 'focus_question' },
          },
          { id: 'c1', type: 'branch', text: '能量', position: { x: 200, y: 120 } },
        ],
        connections: [],
      },
      'concept_map'
    )

    const { runAutoLayout } = useConceptMapAutoLayout()
    const ok = await runAutoLayout()

    expect(ok).toBe(false)
    expect(authFetchMock).not.toHaveBeenCalled()
    expect(notifyWarningMock).toHaveBeenCalledTimes(1)
  })

  it('calls auto-layout endpoint with AI mode + folding and supports undo', async () => {
    const diagramStore = useDiagramStore()
    diagramStore.loadFromSpec(
      {
        type: 'concept_map',
        nodes: [
          { id: 'c1', type: 'branch', text: '生态系统', position: { x: 500, y: 500 } },
          { id: 'c2', type: 'branch', text: '生产者', position: { x: 40, y: 40 } },
        ],
        connections: [{ id: 'e1', source: 'c1', target: 'c2', label: '包括' }],
      },
      'concept_map'
    )
    diagramStore.setNodeDimensions('c1', 130, 46)

    const relaidOutSpec = {
      type: 'concept_map',
      nodes: [
        { id: 'c1', type: 'branch', text: '生态系统', position: { x: 220, y: 32 } },
        { id: 'lp-1', type: 'linking_phrase', text: '包括', position: { x: 250, y: 108 } },
        { id: 'c2', type: 'branch', text: '生产者', position: { x: 220, y: 180 } },
      ],
      connections: [
        { id: 'e-c1-lp-1', source: 'c1', target: 'lp-1', arrowheadDirection: 'none' },
        { id: 'e-lp-1-c2', source: 'lp-1', target: 'c2', arrowheadDirection: 'target' },
      ],
    }

    authFetchMock.mockResolvedValueOnce({
      ok: true,
      json: async () => ({
        success: true,
        mutated: true,
        spec: relaidOutSpec,
        summary: {
          mode_requested: 'ai',
          ai_used: true,
          fallback_used: false,
          folded_shared_phrases: true,
          concept_count: 2,
          proposition_count: 1,
          phrase_node_count: 1,
          isolated_concept_count: 0,
          component_count: 1,
          root_concept_id: 'c1',
          crossing_count: 0,
          warnings: [],
        },
      }),
    })

    const { runAutoLayout } = useConceptMapAutoLayout()
    const ok = await runAutoLayout()

    expect(ok).toBe(true)
    expect(authFetchMock).toHaveBeenCalledTimes(1)
    const [url, init] = authFetchMock.mock.calls[0]
    expect(url).toBe('/api/novak-concept-map/auto-layout')
    const sent = JSON.parse(init.body as string)
    expect(sent.mode).toBe('ai')
    expect(sent.fold_shared_phrases).toBe(true)
    expect(sent.measured_dims.c1).toEqual({ width: 130, height: 46 })

    expect(diagramStore.data?.nodes.find((n) => n.id === 'c1')?.position).toEqual({ x: 220, y: 32 })
    expect(diagramStore.data?.nodes.some((n) => n.type === 'linking_phrase')).toBe(true)
    expect(diagramStore.canUndo).toBe(true)

    diagramStore.undo()
    expect(diagramStore.data?.nodes.find((n) => n.id === 'c1')?.position).toEqual({
      x: 500,
      y: 500,
    })
  })
})
