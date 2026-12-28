/**
 * Composable driving the Causal Loop Diagram (CLD) AI generation modal.
 *
 * Streams `POST /api/generate_graph/stream` with `diagram_type: 'causal_loop_diagram'`
 * (handled by backend `CausalLoopDiagramAgent`), shows live 4-stage SSE progress,
 * applies the user's chosen visual preset (Kumu card / Vensim borderless, +/- / 同反,
 * R/B / +/- / snowball-scale), and loads the Canvas Persist Spec into the active session.
 */
import { computed, ref } from 'vue'

import { useDiagramKnowledgeSelection } from '@/composables/canvas/useDiagramKnowledgeSelection'
import {
  type CldLoopBadgeStyle,
  type CldNodeStylePreset,
  type CldPolarityDisplayMode,
  clearCldSpotlight,
  setCldLoopBadgeStyle,
  setCldNodeStylePreset,
  setCldPolarityDisplayMode,
  syncCldDisplayPrefsFromSpec,
} from '@/composables/causalLoop/useCausalLoopState'
import { useCollabGuestAiGate } from '@/composables/collab/useCollabGuestAiGate'
import {
  dismissReplacingNotification,
  showReplacingNotification,
} from '@/composables/core/notifications'
import { useLanguage } from '@/composables/core/useLanguage'
import { useNotifications } from '@/composables/core/useNotifications'
import { resolvePaintDiagramSession } from '@/composables/diagram/useDiagramSession'
import { useLearningAiGate } from '@/composables/learningSpace/useLearningAiGate'
import { useOrgCustomLlm } from '@/composables/llm/useOrgCustomLlm'
import { canvasRunModel } from '@/config/canvasLlmMenu'
import { diagramGenerationLanguages } from '@/diagramBilingual/generationRequest'
import { ensureFontsForLanguageCode } from '@/fonts/promptLanguageFonts'
import { useAuthStore } from '@/stores/auth'
import { useLLMResultsStore } from '@/stores/llmResults'
import { useSavedDiagramsStore } from '@/stores/savedDiagrams'
import { authFetch } from '@/utils/api'
import {
  extractFailureFromPayload,
  resolveGenerateGraphErrorMessage,
} from '@/utils/generateGraphErrors'
import {
  type GenerateGraphCompletePayload,
  consumeGenerateGraphStream,
} from '@/utils/generateGraphStream'
import {
  noteOrgGenerationCacheResult,
  withOrgGenerationCacheBypass,
} from '@/utils/orgGenerationCache'

const MAX_COLLAB_TERMS = 20
const MAX_TERM_LENGTH = 40

export function parseCldCollaborativeTerms(raw: string): string[] {
  const seen = new Set<string>()
  const out: string[] = []
  for (const part of raw.split(/[，,、；;\r\n]+/)) {
    let trimmed = part.trim().replace(/\s+/g, ' ')
    if (!trimmed) continue
    if (trimmed.length > MAX_TERM_LENGTH) trimmed = trimmed.slice(0, MAX_TERM_LENGTH).trim()
    if (!trimmed) continue
    const key = trimmed.toLowerCase()
    if (seen.has(key)) continue
    seen.add(key)
    out.push(trimmed)
    if (out.length >= MAX_COLLAB_TERMS) break
  }
  return out
}

const isOpen = ref(false)
const dynamicQuestionInput = ref('')
const collaborativeTermsInput = ref('')
const selectedNodeStyle = ref<CldNodeStylePreset>('kumu_card')
const selectedPolarityMode = ref<CldPolarityDisplayMode>('plus_minus')
const selectedBadgeStyle = ref<CldLoopBadgeStyle>('rb')
const isGenerating = ref(false)
const stageMessage = ref('')
const stageIndex = ref(0)
const stageTotal = ref(4)
const errorMessage = ref('')
let activeAbortController: AbortController | null = null

function extractCurrentDynamicQuestion(): string {
  const store = resolvePaintDiagramSession()
  const nodes = store.data?.nodes ?? []
  const banner = nodes.find(
    (n) =>
      n.id === 'dynamic-question' ||
      n.data?.cldRole === 'dynamic_question' ||
      n.type === 'topic'
  )
  const raw = String(banner?.data?.dynamicQuestion || banner?.text || '').trim()
  return raw.replace(/^(?:动态问题\s*[：:]\s*|dynamic\s+question\s*:\s*)/i, '').trim()
}

export function openCausalLoopGenerateModal(initialQuestion?: string): void {
  errorMessage.value = ''
  if (!isGenerating.value) {
    stageMessage.value = ''
    stageIndex.value = 0
    stageTotal.value = 4
    const preset =
      typeof initialQuestion === 'string' && initialQuestion.trim()
        ? initialQuestion.trim()
        : extractCurrentDynamicQuestion()
    dynamicQuestionInput.value = preset
  }
  isOpen.value = true
}

export function closeCausalLoopGenerateModal(): void {
  if (isGenerating.value) return
  isOpen.value = false
  errorMessage.value = ''
}

export function useCausalLoopGenerate() {
  const authStore = useAuthStore()
  const llmResultsStore = useLLMResultsStore()
  const savedDiagramsStore = useSavedDiagramsStore()
  const { packageIdForGenerate } = useDiagramKnowledgeSelection()
  const { customLlmEnabled } = useOrgCustomLlm()
  const { guardCollabGuestAi } = useCollabGuestAiGate()
  const { requireCapability } = useLearningAiGate()
  const { t, currentLanguage } = useLanguage()
  const notify = useNotifications()

  const progressPercent = computed(() => {
    if (!isGenerating.value) return 0
    if (stageTotal.value <= 0) return 15
    if (stageIndex.value <= 0) return 14
    return Math.min(96, Math.round((stageIndex.value / stageTotal.value) * 92))
  })

  function cancelGeneration(): void {
    activeAbortController?.abort()
    activeAbortController = null
    isGenerating.value = false
    stageMessage.value = ''
    stageIndex.value = 0
    dismissReplacingNotification()
    notify.infoKey('notification.generationCancelled')
  }

  async function readHttpError(response: Response): Promise<string> {
    const body = await response.json().catch(() => ({ detail: `HTTP ${response.status}` }))
    if (typeof body.detail === 'string' && body.detail.trim()) {
      return body.detail
    }
    return `HTTP ${response.status}`
  }

  async function submitGeneration(): Promise<boolean> {
    if (isGenerating.value) return false
    const question = dynamicQuestionInput.value.trim()
    const isZh = String(currentLanguage.value || 'zh').startsWith('zh')
    if (question.length < 2) {
      errorMessage.value = isZh
        ? '请输入一个动态问题或系统现象，例如：为什么熬夜刷题长期反而成绩下滑？'
        : 'Please enter a dynamic question or system phenomenon.'
      return false
    }
    if (!authStore.isAuthenticated) {
      notify.warningKey('notification.signInToUse')
      return false
    }
    if (!requireCapability('topic_generate')) return false
    if (!guardCollabGuestAi()) return false

    errorMessage.value = ''
    isGenerating.value = true
    stageIndex.value = 1
    stageTotal.value = 4
    stageMessage.value = isZh
      ? '正在启动因果循环图神经符号生成引擎…'
      : 'Starting neuro-symbolic Causal Loop Diagram engine...'

    const controller = new AbortController()
    activeAbortController = controller

    const fail = (message: string): false => {
      dismissReplacingNotification()
      errorMessage.value = message
      notify.error(message)
      return false
    }

    try {
      const outputLanguages = diagramGenerationLanguages()
      await ensureFontsForLanguageCode(outputLanguages.language)
      if (outputLanguages.secondaryLanguage) {
        await ensureFontsForLanguageCode(outputLanguages.secondaryLanguage)
      }

      const collaborativeTerms = parseCldCollaborativeTerms(collaborativeTermsInput.value)
      const model = canvasRunModel(llmResultsStore.canvasModelChoice, customLlmEnabled.value)
      const payload: Record<string, unknown> = {
        prompt: question,
        diagram_type: 'causal_loop_diagram',
        language: outputLanguages.language,
        llm: model,
        request_type: 'diagram_generation',
        ...(outputLanguages.secondaryLanguage
          ? { secondary_language: outputLanguages.secondaryLanguage }
          : {}),
        ...(collaborativeTerms.length > 0 ? { collaborative_terms: collaborativeTerms } : {}),
        ...(savedDiagramsStore.activeDiagramId
          ? { diagram_id: savedDiagramsStore.activeDiagramId }
          : {}),
        ...(packageIdForGenerate.value !== null
          ? { knowledge_package_id: packageIdForGenerate.value }
          : {}),
      }

      showReplacingNotification(
        isZh ? '正在生成因果循环图…' : 'Generating Causal Loop Diagram...',
        'info',
        12000
      )

      const response = await authFetch('/api/generate_graph/stream', {
        method: 'POST',
        body: JSON.stringify(withOrgGenerationCacheBypass(payload)),
        signal: controller.signal,
      })

      if (!response.ok) {
        const httpErr = await readHttpError(response)
        return fail(
          resolveGenerateGraphErrorMessage(httpErr, 'http', t, 'autoComplete.generationFailedRetry')
        )
      }

      let streamError: string | undefined
      let streamErrorType: string | undefined
      let completePayload: GenerateGraphCompletePayload | undefined

      const { usedStream } = await consumeGenerateGraphStream(
        response,
        {
          onProgress: (metadata) => {
            if (typeof metadata.stage_index === 'number') {
              stageIndex.value = metadata.stage_index
            }
            if (typeof metadata.stage_total === 'number' && metadata.stage_total > 0) {
              stageTotal.value = metadata.stage_total
            }
            if (metadata.message) {
              stageMessage.value = metadata.message
              showReplacingNotification(
                `[${stageIndex.value}/${stageTotal.value}] ${metadata.message}`,
                'info',
                10000
              )
            }
          },
          onComplete: (donePayload) => {
            completePayload = donePayload
          },
          onError: (message, errorType) => {
            streamError = message
            streamErrorType = errorType
          },
        },
        controller.signal
      )

      if (!usedStream) {
        completePayload = (await response.json()) as GenerateGraphCompletePayload
      }

      if (streamError) {
        return fail(
          resolveGenerateGraphErrorMessage(
            streamError,
            streamErrorType,
            t,
            'autoComplete.generationFailedRetry'
          )
        )
      }

      if (!completePayload) {
        return fail(String(t('autoComplete.generationFailedRetry')))
      }

      const failure = extractFailureFromPayload(completePayload)
      if (failure) {
        return fail(
          resolveGenerateGraphErrorMessage(
            failure.error,
            failure.errorType,
            t,
            'autoComplete.generationFailedRetry'
          )
        )
      }

      const spec = (completePayload.spec ?? {}) as Record<string, unknown>
      if (!Array.isArray(spec.nodes) || spec.nodes.length === 0) {
        return fail(
          isZh ? '生成的因果循环图缺少有效变量节点。' : 'Generated CLD has no variable nodes.'
        )
      }

      spec.cld_node_style_preset = selectedNodeStyle.value
      spec.cld_polarity_mode = selectedPolarityMode.value
      spec.cld_loop_badge_style = selectedBadgeStyle.value

      const diagramStore = resolvePaintDiagramSession()
      clearCldSpotlight()
      const loaded = diagramStore.loadFromSpec(spec, 'causal_loop_diagram')
      if (!loaded) {
        return fail(String(t('autoComplete.generationFailedRetry')))
      }

      syncCldDisplayPrefsFromSpec(spec)
      setCldNodeStylePreset(selectedNodeStyle.value)
      setCldPolarityDisplayMode(selectedPolarityMode.value)
      setCldLoopBadgeStyle(selectedBadgeStyle.value)
      noteOrgGenerationCacheResult(completePayload)

      dismissReplacingNotification()
      notify.success(isZh ? '因果循环图生成完成！' : 'Causal Loop Diagram generated!')
      isOpen.value = false
      stageMessage.value = ''
      stageIndex.value = 0
      return true
    } catch (error) {
      dismissReplacingNotification()
      if (error instanceof Error && error.name === 'AbortError') {
        return false
      }
      const raw = error instanceof Error ? error.message : 'Unknown error'
      return fail(
        resolveGenerateGraphErrorMessage(raw, 'generation', t, 'autoComplete.generationFailedRetry')
      )
    } finally {
      if (activeAbortController === controller) {
        activeAbortController = null
      }
      isGenerating.value = false
    }
  }

  return {
    isOpen,
    dynamicQuestionInput,
    collaborativeTermsInput,
    selectedNodeStyle,
    selectedPolarityMode,
    selectedBadgeStyle,
    isGenerating,
    stageMessage,
    stageIndex,
    stageTotal,
    progressPercent,
    errorMessage,
    openModal: openCausalLoopGenerateModal,
    closeModal: closeCausalLoopGenerateModal,
    cancelGeneration,
    submitGeneration,
  }
}
