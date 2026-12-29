/**
 * One-click AI semantic layering + Novak layout client for user-drawn concept maps.
 *
 * Calls `POST /api/novak-concept-map/auto-layout` with `mode: 'ai'` and
 * `fold_shared_phrases: true`, passing live canvas spec + measured DOM dimensions.
 * Applies the relaid-out Canvas Persist Spec with full Undo/Redo support,
 * real-DOM post-measure overlap guard, and smooth viewport framing.
 */
import { ref } from 'vue'

import { useCollabGuestAiGate } from '@/composables/collab/useCollabGuestAiGate'
import { eventBus } from '@/composables/core/useEventBus'
import { useLanguage } from '@/composables/core/useLanguage'
import { useNotifications } from '@/composables/core/useNotifications'
import { useDiagramSession } from '@/composables/diagram/useDiagramSession'
import type { NodeDimensionsMap } from '@/composables/diagrams/conceptMapHandles'
import { useLearningAiGate } from '@/composables/learningSpace/useLearningAiGate'
import { useOrgCustomLlm } from '@/composables/llm/useOrgCustomLlm'
import { isNonFocusConceptNode } from '@/composables/novakConceptMap/useHanddrawnConceptMap'
import { canvasRunModel } from '@/config/canvasLlmMenu'
import { useAuthStore } from '@/stores/auth'
import { useLLMResultsStore } from '@/stores/llmResults'
import { useSavedDiagramsStore } from '@/stores/savedDiagrams'
import { authFetch } from '@/utils/api'

export type ConceptMapAutoLayoutMode = 'ai' | 'fast'

export interface ConceptMapAutoLayoutSummary {
  mode_requested: ConceptMapAutoLayoutMode
  ai_used: boolean
  fallback_used: boolean
  folded_shared_phrases: boolean
  concept_count: number
  proposition_count: number
  phrase_node_count: number
  isolated_concept_count: number
  component_count: number
  root_concept_id: string | null
  crossing_count: number
  warnings: string[]
}

export interface ConceptMapAutoLayoutOptions {
  mode?: ConceptMapAutoLayoutMode
  foldSharedPhrases?: boolean
}

const layoutBusy = ref(false)

function collectMeasuredDims(
  dims: NodeDimensionsMap | undefined
): Record<string, { width: number; height: number }> {
  const out: Record<string, { width: number; height: number }> = {}
  if (!dims) return out
  for (const [id, box] of Object.entries(dims)) {
    if (
      box &&
      Number.isFinite(box.width) &&
      Number.isFinite(box.height) &&
      box.width > 0 &&
      box.height > 0
    ) {
      out[id] = { width: box.width, height: box.height }
    }
  }
  return out
}

export function useConceptMapAutoLayout() {
  const diagramStore = useDiagramSession()
  const authStore = useAuthStore()
  const llmResultsStore = useLLMResultsStore()
  const savedDiagramsStore = useSavedDiagramsStore()
  const { customLlmEnabled } = useOrgCustomLlm()
  const { currentLanguage } = useLanguage()
  const notify = useNotifications()
  const { guardCollabGuestAi } = useCollabGuestAiGate()
  const { requireCapability } = useLearningAiGate()

  function localizedText(zh: string, zhTw: string, en: string): string {
    if (currentLanguage.value === 'zh') return zh
    if (currentLanguage.value === 'zh-tw') return zhTw
    return en
  }

  async function runAutoLayout(options: ConceptMapAutoLayoutOptions = {}): Promise<boolean> {
    if (layoutBusy.value) return false

    const mode: ConceptMapAutoLayoutMode = options.mode ?? 'ai'
    const foldSharedPhrases = options.foldSharedPhrases ?? true

    if (diagramStore.type !== 'concept_map') {
      return false
    }
    if (diagramStore.isReadonly) {
      notify.warningKey('canvas.optimize.readOnly')
      return false
    }
    if (mode === 'ai') {
      if (!authStore.isAuthenticated) {
        notify.warningKey('notification.signInToUse')
        return false
      }
      if (!requireCapability('conversational_edit')) {
        return false
      }
      if (!guardCollabGuestAi()) {
        return false
      }
    }

    const data = diagramStore.data
    const nodes = data?.nodes ?? []
    const conceptCount = nodes.filter(
      (node) => node.type !== 'boundary' && isNonFocusConceptNode(node)
    ).length
    if (conceptCount < 2) {
      notify.warning(
        localizedText(
          '请至少绘制 2 个概念节点后再使用 AI 一键布局。',
          '請至少繪製 2 個概念節點後再使用 AI 一鍵佈局。',
          'Draw at least 2 concept nodes before running AI auto-layout.'
        )
      )
      return false
    }

    const liveSpec: Record<string, unknown> = {
      ...(diagramStore.getSpecForSave() ?? {}),
      type: 'concept_map',
      topic: data?.topic ?? '',
      focus_question: (data as Record<string, unknown> | null)?.focus_question ?? '',
      _mindmap_theme: data?._mindmap_theme,
      novak_meta: (data as Record<string, unknown> | null)?.novak_meta,
      nodes,
      connections: data?.connections ?? [],
    }

    const model = canvasRunModel(llmResultsStore.canvasModelChoice, customLlmEnabled.value)
    const lang = currentLanguage.value === 'zh' || currentLanguage.value === 'zh-tw' ? 'zh' : 'en'
    const diagramId = savedDiagramsStore.activeDiagramId?.trim()

    layoutBusy.value = true
    try {
      const response = await authFetch('/api/novak-concept-map/auto-layout', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          spec: liveSpec,
          measured_dims: collectMeasuredDims(diagramStore.nodeDimensions),
          mode,
          fold_shared_phrases: foldSharedPhrases,
          language: lang,
          model,
          ...(diagramId ? { diagram_id: diagramId } : {}),
        }),
      })

      const payload = (await response.json().catch(() => null)) as {
        success?: boolean
        mutated?: boolean
        spec?: Record<string, unknown>
        summary?: ConceptMapAutoLayoutSummary
        detail?: string
        error_type?: string
      } | null

      if (!response.ok) {
        if (payload && payload.error_type === 'thinking_coin_insufficient') {
          eventBus.emit('thinking_coins:insufficient', {})
        }
        const detail =
          typeof payload?.detail === 'string' && payload.detail.trim()
            ? payload.detail.trim()
            : localizedText(
                'AI 一键布局失败，请稍后重试。',
                'AI 一鍵佈局失敗，請稍後重試。',
                'AI auto-layout failed. Please try again.'
              )
        notify.warning(detail)
        return false
      }

      if (!payload?.mutated || !payload.spec || typeof payload.spec !== 'object') {
        notify.info(
          localizedText(
            '当前概念图已处于规整布局。',
            '目前概念圖已處於規整佈局。',
            'Concept map layout is already up to date.'
          )
        )
        return false
      }

      diagramStore.seedHistoryBaselineIfEmpty('initial')
      const loaded = diagramStore.loadFromSpec(payload.spec, 'concept_map', {
        structuralEdit: true,
      })
      if (!loaded) {
        notify.warning(
          localizedText(
            '应用布局结果失败，请重试。',
            '套用佈局結果失敗，請重試。',
            'Failed to apply layout result.'
          )
        )
        return false
      }

      diagramStore.clearSelection()
      diagramStore.pushHistory('novak_auto_layout')

      const usedFallback = Boolean(payload.summary?.fallback_used)
      if (usedFallback) {
        notify.success(
          localizedText(
            '已完成概念图一键布局（已自动切换为快速拓扑排版，按 Ctrl+Z 可撤销）。',
            '已完成概念圖一鍵佈局（已自動切換為快速拓撲排版，按 Ctrl+Z 可復原）。',
            'Layout applied via fast topology fallback (Ctrl+Z to undo).'
          )
        )
      } else {
        notify.success(
          localizedText(
            '已完成 AI 一键布局（按 Ctrl+Z 可撤销）。',
            '已完成 AI 一鍵佈局（按 Ctrl+Z 可復原）。',
            'AI auto-layout applied (Ctrl+Z to undo).'
          )
        )
      }
      return true
    } catch {
      notify.warning(
        localizedText(
          'AI 一键布局请求异常，请稍后重试。',
          'AI 一鍵佈局請求異常，請稍後重試。',
          'AI auto-layout request failed. Please try again.'
        )
      )
      return false
    } finally {
      layoutBusy.value = false
    }
  }

  return {
    layoutBusy,
    runAutoLayout,
  }
}
