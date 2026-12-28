<script setup lang="ts">
/**
 * NovakConceptMapGenerateModal — Clean focus-question modal for generating
 * Novak hierarchical bipartite concept maps via POST /api/generate_graph/stream.
 */
import { computed, nextTick, ref, watch } from 'vue'

import { ElDialog, ElSwitch } from 'element-plus'

import { Loader2, Settings2, Sparkles, X } from '@lucide/vue'

import { useLanguage } from '@/composables/core/useLanguage'
import {
  parseCollaborativeTerms,
  useNovakConceptMapGenerate,
} from '@/composables/novakConceptMap/useNovakConceptMapGenerate'
import { useUIStore } from '@/stores/ui'

const { t, currentLanguage } = useLanguage()
const uiStore = useUIStore()
const {
  isOpen,
  focusQuestionInput,
  collaborativeTermsInput,
  includeLinkingPhrases,
  streamConceptMap,
  isGenerating,
  stageMessage,
  stageIndex,
  stageTotal,
  progressPercent,
  errorMessage,
  closeModal,
  cancelGeneration,
  submitGeneration,
} = useNovakConceptMapGenerate()

const textareaRef = ref<HTMLTextAreaElement | null>(null)

const isChineseUi = computed(() => String(uiStore.language || 'zh').startsWith('zh'))

const parsedCollaborativeTerms = computed<string[]>(() =>
  parseCollaborativeTerms(collaborativeTermsInput.value)
)

const advancedCopy = computed(() => {
  if (currentLanguage.value === 'zh') {
    return {
      sectionTitle: '高级设置',
      collabTitle: '人机协作生成概念图',
      collabBadge: '必含内容',
      collabPlaceholder:
        '请输入相关的概念、连接词等，用「，」隔开（例如：地轴倾斜，公转，决定于，导致）',
      collabHelp: '后续生成的概念图中必须用到这里输入的内容，可输入概念、连接词等，用「，」隔开。',
      collabCount: (n: number) => `已识别 ${n} 项`,
      collabClear: '清空',
      collabRemoveTerm: (term: string) => `移除「${term}」`,
      linkingTitle: '是否需要连接词',
      linkingDesc: '开启后在概念连线上生成连接词；关闭则仅保留概念节点与连线',
      streamTitle: '是否流式输出概念图',
      streamDesc: '开启后逐步实时在画布上呈现概念图；关闭则生成完成后整体呈现',
    }
  }
  if (currentLanguage.value === 'zh-tw') {
    return {
      sectionTitle: '進階設定',
      collabTitle: '人機協作生成概念圖',
      collabBadge: '必含內容',
      collabPlaceholder:
        '請輸入相關的概念、連接詞等，用「，」隔開（例如：地軸傾斜，公轉，決定於，導致）',
      collabHelp: '後續生成的概念圖中必須用到這裡輸入的內容，可輸入概念、連接詞等，用「，」隔開。',
      collabCount: (n: number) => `已識別 ${n} 項`,
      collabClear: '清空',
      collabRemoveTerm: (term: string) => `移除「${term}」`,
      linkingTitle: '是否需要連接詞',
      linkingDesc: '開啟後在概念連線上生成連接詞；關閉則僅保留概念節點與連線',
      streamTitle: '是否串流輸出概念圖',
      streamDesc: '開啟後逐步即時在畫布上呈現概念圖；關閉則生成完成後整體呈現',
    }
  }
  return {
    sectionTitle: 'Advanced Settings',
    collabTitle: 'Human-AI Co-Creation',
    collabBadge: 'Required',
    collabPlaceholder:
      'Enter related concepts, linking phrases, etc., separated by commas (e.g. axial tilt, orbit, determines, causes)',
    collabHelp:
      'Items entered here must be included in the generated concept map. Separate concepts or linking phrases with commas.',
    collabCount: (n: number) => `${n} item${n === 1 ? '' : 's'}`,
    collabClear: 'Clear',
    collabRemoveTerm: (term: string) => `Remove "${term}"`,
    linkingTitle: 'Include Linking Phrases',
    linkingDesc:
      'Show linking phrases along connections when enabled, or clean direct links when off.',
    streamTitle: 'Stream Concept Map Output',
    streamDesc: 'Progressively render nodes and links on the canvas as they generate.',
  }
})

function handleRemoveCollaborativeTerm(targetTerm: string): void {
  if (isGenerating.value) return
  const separator = isChineseUi.value ? '，' : ', '
  const remaining = parsedCollaborativeTerms.value.filter((item) => item !== targetTerm)
  collaborativeTermsInput.value = remaining.join(separator)
}

function handleClearCollaborativeTerms(): void {
  if (isGenerating.value) return
  collaborativeTermsInput.value = ''
}

const quickExamples = computed(() =>
  isChineseUi.value
    ? [
        '为什么地球上会有四季变化？',
        '光合作用如何将光能转化为化学能？',
        '细胞呼吸与光合作用有什么联系？',
        'Transformer 架构是如何工作的？',
      ]
    : [
        'What is a concept map?',
        'Why do we have seasons on Earth?',
        'How does photosynthesis convert light energy into chemical energy?',
        'How does the Transformer architecture work?',
      ]
)

watch(isOpen, async (open) => {
  if (!open) return
  await nextTick()
  textareaRef.value?.focus()
})

function handleSelectExample(example: string): void {
  if (isGenerating.value) return
  focusQuestionInput.value = example
  errorMessage.value = ''
  textareaRef.value?.focus()
}

function handleKeydown(event: KeyboardEvent): void {
  if (event.key === 'Enter' && !event.shiftKey) {
    event.preventDefault()
    void submitGeneration()
  }
}

function handleClose(): void {
  if (isGenerating.value) {
    cancelGeneration()
  }
  closeModal()
}
</script>

<template>
  <ElDialog
    v-model="isOpen"
    :close-on-click-modal="!isGenerating"
    :close-on-press-escape="!isGenerating"
    :show-close="false"
    width="560px"
    class="novak-generate-dialog"
    align-center
    append-to-body
  >
    <div class="novak-modal">
      <div class="novak-modal__header">
        <div class="novak-modal__title-wrap">
          <span class="novak-modal__badge">
            <Sparkles
              class="h-3.5 w-3.5"
              aria-hidden="true"
            />
            {{ t('swissGlass.hero.focusQuestion.ribbon') }}
          </span>
          <h3 class="novak-modal__title">
            {{ t('swissGlass.hero.focusQuestion.title') }}
          </h3>
          <p class="novak-modal__subtitle">
            {{ t('swissGlass.hero.focusQuestion.line1') }}
          </p>
        </div>
        <button
          type="button"
          class="novak-modal__close"
          :aria-label="t('common.cancel')"
          @click="handleClose"
        >
          <X class="h-4 w-4" />
        </button>
      </div>

      <div class="novak-modal__body">
        <textarea
          ref="textareaRef"
          v-model="focusQuestionInput"
          class="novak-modal__input"
          rows="3"
          :disabled="isGenerating"
          :placeholder="t('focusQuestion.placeholder')"
          @keydown="handleKeydown"
        />

        <p class="novak-modal__help">
          {{ t('focusQuestion.help') }}
        </p>

        <div
          v-if="!isGenerating"
          class="novak-modal__examples"
        >
          <button
            v-for="example in quickExamples"
            :key="example"
            type="button"
            class="novak-modal__chip"
            @click="handleSelectExample(example)"
          >
            {{ example }}
          </button>
        </div>

        <div
          class="novak-advanced"
          data-testid="novak-advanced-panel"
        >
          <div class="novak-advanced__header">
            <Settings2
              class="novak-advanced__header-icon h-3.5 w-3.5 shrink-0"
              aria-hidden="true"
            />
            <span class="novak-advanced__title">{{ advancedCopy.sectionTitle }}</span>
          </div>

          <div class="novak-advanced__panel">
            <div class="novak-advanced__field">
              <div class="novak-advanced__field-head">
                <div class="novak-advanced__field-label-wrap">
                  <label
                    for="novak-collab-terms-input"
                    class="novak-advanced__label"
                  >
                    {{ advancedCopy.collabTitle }}
                  </label>
                  <span class="novak-advanced__tag">{{ advancedCopy.collabBadge }}</span>
                </div>
                <div
                  v-if="parsedCollaborativeTerms.length > 0"
                  class="novak-advanced__field-meta"
                >
                  <span class="novak-advanced__count">
                    {{ advancedCopy.collabCount(parsedCollaborativeTerms.length) }}
                  </span>
                  <button
                    type="button"
                    class="novak-advanced__clear"
                    :disabled="isGenerating"
                    @click="handleClearCollaborativeTerms"
                  >
                    {{ advancedCopy.collabClear }}
                  </button>
                </div>
              </div>

              <textarea
                id="novak-collab-terms-input"
                v-model="collaborativeTermsInput"
                class="novak-advanced__textarea"
                data-testid="novak-collab-terms-input"
                rows="2"
                :disabled="isGenerating"
                :placeholder="advancedCopy.collabPlaceholder"
              />

              <p class="novak-advanced__hint">
                {{ advancedCopy.collabHelp }}
              </p>

              <div
                v-if="parsedCollaborativeTerms.length > 0"
                class="novak-advanced__terms"
              >
                <span
                  v-for="term in parsedCollaborativeTerms"
                  :key="term"
                  class="novak-advanced__term-chip"
                >
                  <span class="novak-advanced__term-text">{{ term }}</span>
                  <button
                    type="button"
                    class="novak-advanced__term-remove"
                    :disabled="isGenerating"
                    :aria-label="advancedCopy.collabRemoveTerm(term)"
                    @click="handleRemoveCollaborativeTerm(term)"
                  >
                    <X class="h-3 w-3" />
                  </button>
                </span>
              </div>
            </div>

            <div class="novak-advanced__switches">
              <div class="novak-advanced__switch-row">
                <div class="novak-advanced__switch-info">
                  <span class="novak-advanced__label">{{ advancedCopy.linkingTitle }}</span>
                  <span class="novak-advanced__desc">{{ advancedCopy.linkingDesc }}</span>
                </div>
                <ElSwitch
                  v-model="includeLinkingPhrases"
                  size="small"
                  data-testid="novak-include-linking-switch"
                  :disabled="isGenerating"
                  :aria-label="advancedCopy.linkingTitle"
                />
              </div>

              <div class="novak-advanced__switch-row">
                <div class="novak-advanced__switch-info">
                  <span class="novak-advanced__label">{{ advancedCopy.streamTitle }}</span>
                  <span class="novak-advanced__desc">{{ advancedCopy.streamDesc }}</span>
                </div>
                <ElSwitch
                  v-model="streamConceptMap"
                  size="small"
                  data-testid="novak-stream-output-switch"
                  :disabled="isGenerating"
                  :aria-label="advancedCopy.streamTitle"
                />
              </div>
            </div>
          </div>
        </div>

        <div
          v-if="isGenerating"
          class="novak-modal__progress"
          role="status"
          aria-live="polite"
        >
          <div class="novak-modal__progress-head">
            <span class="novak-modal__progress-text">
              <Loader2
                class="h-4 w-4 animate-spin shrink-0"
                aria-hidden="true"
              />
              {{ stageMessage || t('landing.international.phaseGenerating') }}
            </span>
            <span class="novak-modal__progress-step"> {{ stageIndex }} / {{ stageTotal }} </span>
          </div>
          <div class="novak-modal__progress-track">
            <div
              class="novak-modal__progress-bar"
              :style="{ width: `${progressPercent}%` }"
            />
          </div>
        </div>

        <p
          v-if="errorMessage"
          class="novak-modal__error"
          role="alert"
        >
          {{ errorMessage }}
        </p>
      </div>

      <div class="novak-modal__footer">
        <button
          v-if="isGenerating"
          type="button"
          class="novak-modal__btn novak-modal__btn--secondary"
          @click="cancelGeneration"
        >
          {{ t('aiModel.cancelGeneration') }}
        </button>
        <button
          v-else
          type="button"
          class="novak-modal__btn novak-modal__btn--secondary"
          @click="closeModal"
        >
          {{ t('common.cancel') }}
        </button>
        <button
          type="button"
          class="novak-modal__btn novak-modal__btn--primary"
          :disabled="isGenerating || focusQuestionInput.trim().length < 2"
          @click="void submitGeneration()"
        >
          <Loader2
            v-if="isGenerating"
            class="h-4 w-4 animate-spin"
            aria-hidden="true"
          />
          <Sparkles
            v-else
            class="h-4 w-4"
            aria-hidden="true"
          />
          {{ isGenerating ? t('canvas.toolbar.aiGenerating') : t('canvas.toolbar.aiGenerate') }}
        </button>
      </div>
    </div>
  </ElDialog>
</template>

<style scoped>
.novak-modal {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.novak-modal__header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
}

.novak-modal__title-wrap {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.novak-modal__badge {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  width: fit-content;
  padding: 2px 10px;
  border-radius: 999px;
  background: rgba(59, 91, 219, 0.08);
  color: #3b5bdb;
  font-size: 12px;
  font-weight: 600;
}

.novak-modal__title {
  margin: 2px 0 0;
  font-size: 18px;
  font-weight: 700;
  color: #0f172a;
}

.novak-modal__subtitle {
  margin: 0;
  font-size: 13px;
  color: #475569;
}

.novak-modal__close {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 30px;
  height: 30px;
  border: none;
  border-radius: 8px;
  background: transparent;
  color: #64748b;
  cursor: pointer;
}

.novak-modal__close:hover {
  background: #f1f5f9;
  color: #0f172a;
}

.novak-modal__body {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.novak-modal__input {
  width: 100%;
  box-sizing: border-box;
  padding: 12px 14px;
  border: 1.5px solid #cbd5e1;
  border-radius: 10px;
  font-size: 14px;
  line-height: 1.5;
  color: #0f172a;
  background: #fff;
  resize: vertical;
  transition:
    border-color 0.15s ease,
    box-shadow 0.15s ease;
}

.novak-modal__input:focus {
  outline: none;
  border-color: #4a72d4;
  box-shadow: 0 0 0 3px rgba(74, 114, 212, 0.14);
}

.novak-modal__input:disabled {
  background: #f8fafc;
  color: #64748b;
}

.novak-modal__help {
  margin: 0;
  font-size: 12px;
  line-height: 1.55;
  color: #64748b;
}

.novak-modal__examples {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.novak-modal__chip {
  padding: 5px 10px;
  border: 1px solid #dbe4f0;
  border-radius: 999px;
  background: #f8fafc;
  color: #1e293b;
  font-size: 12px;
  cursor: pointer;
  transition:
    background 0.15s ease,
    border-color 0.15s ease;
}

.novak-modal__chip:hover {
  background: #e9eefa;
  border-color: #4a72d4;
  color: #2a3d66;
}

.novak-advanced {
  display: flex;
  flex-direction: column;
  gap: 10px;
  margin-top: 12px;
  padding-top: 18px;
  border-top: 1px solid #e2e8f0;
}

.novak-advanced__header {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.novak-advanced__header-icon {
  color: #3b5bdb;
}

.novak-advanced__title {
  font-size: 13.5px;
  font-weight: 700;
  color: #1e293b;
  line-height: 1.3;
}

.novak-advanced__panel {
  display: flex;
  flex-direction: column;
  gap: 14px;
  padding: 14px;
  border: 1px solid #e2e8f0;
  border-radius: 10px;
  background: #f8fafc;
}

.novak-advanced__field {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.novak-advanced__field-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.novak-advanced__field-label-wrap {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.novak-advanced__label {
  font-size: 13px;
  font-weight: 600;
  color: #1e293b;
  line-height: 1.3;
}

.novak-advanced__tag {
  padding: 1px 6px;
  border-radius: 999px;
  background: rgba(59, 91, 219, 0.08);
  color: #3b5bdb;
  font-size: 11px;
  font-weight: 600;
}

.novak-advanced__field-meta {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-size: 11px;
}

.novak-advanced__count {
  color: #3b5bdb;
  font-weight: 500;
  font-variant-numeric: tabular-nums;
}

.novak-advanced__clear {
  padding: 0;
  border: none;
  background: transparent;
  color: #64748b;
  font-size: 11px;
  cursor: pointer;
}

.novak-advanced__clear:hover:not(:disabled) {
  color: #0f172a;
  text-decoration: underline;
}

.novak-advanced__clear:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.novak-advanced__textarea {
  width: 100%;
  box-sizing: border-box;
  padding: 9px 12px;
  border: 1px solid #cbd5e1;
  border-radius: 8px;
  font-size: 13px;
  line-height: 1.45;
  color: #0f172a;
  background: #ffffff;
  resize: vertical;
  transition:
    border-color 0.15s ease,
    box-shadow 0.15s ease;
}

.novak-advanced__textarea:focus {
  outline: none;
  border-color: #4a72d4;
  box-shadow: 0 0 0 3px rgba(74, 114, 212, 0.12);
}

.novak-advanced__textarea:disabled {
  background: #f1f5f9;
  color: #64748b;
}

.novak-advanced__hint {
  margin: 0;
  font-size: 11.5px;
  line-height: 1.45;
  color: #64748b;
}

.novak-advanced__terms {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 2px;
}

.novak-advanced__term-chip {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  max-width: 100%;
  padding: 2px 6px 2px 8px;
  border: 1px solid #c7d6f5;
  border-radius: 999px;
  background: #eef3ff;
  color: #2c4799;
  font-size: 11.5px;
  font-weight: 500;
}

.novak-advanced__term-text {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  max-width: 180px;
}

.novak-advanced__term-remove {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 16px;
  height: 16px;
  padding: 0;
  border: none;
  border-radius: 999px;
  background: transparent;
  color: #4a63a8;
  cursor: pointer;
}

.novak-advanced__term-remove:hover:not(:disabled) {
  background: rgba(59, 91, 219, 0.15);
  color: #1e3a8a;
}

.novak-advanced__term-remove:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

.novak-advanced__switches {
  display: flex;
  flex-direction: column;
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  background: #ffffff;
}

.novak-advanced__switch-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 9px 11px;
}

.novak-advanced__switch-row + .novak-advanced__switch-row {
  border-top: 1px solid #e2e8f0;
}

.novak-advanced__switch-info {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.novak-advanced__desc {
  font-size: 11.5px;
  line-height: 1.4;
  color: #64748b;
}

.novak-modal__progress {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 12px 14px;
  border-radius: 10px;
  border: 1px solid #dbeafe;
  background: #f8fafc;
}

.novak-modal__progress-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  font-size: 13px;
  color: #3b5bdb;
  font-weight: 500;
}

.novak-modal__progress-text {
  display: inline-flex;
  align-items: center;
  gap: 8px;
}

.novak-modal__progress-step {
  font-size: 12px;
  color: #475569;
  font-variant-numeric: tabular-nums;
}

.novak-modal__progress-track {
  height: 6px;
  width: 100%;
  border-radius: 999px;
  background: #e2e8f0;
  overflow: hidden;
}

.novak-modal__progress-bar {
  height: 100%;
  border-radius: 999px;
  background: linear-gradient(90deg, #3b5bdb 0%, #4a72d4 100%);
  transition: width 0.3s ease;
}

.novak-modal__error {
  margin: 0;
  padding: 8px 12px;
  border-radius: 8px;
  background: #fef2f2;
  color: #b91c1c;
  font-size: 13px;
}

.novak-modal__footer {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 10px;
  padding-top: 4px;
}

.novak-modal__btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  padding: 8px 16px;
  border-radius: 8px;
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  border: 1px solid transparent;
  transition:
    background 0.15s ease,
    opacity 0.15s ease;
}

.novak-modal__btn--secondary {
  background: #f1f5f9;
  color: #334155;
  border-color: #e2e8f0;
}

.novak-modal__btn--secondary:hover {
  background: #e2e8f0;
}

.novak-modal__btn--primary {
  background: linear-gradient(180deg, #4a72d4 0%, #3b5bdb 100%);
  color: #fff;
}

.novak-modal__btn--primary:hover:not(:disabled) {
  background: linear-gradient(180deg, #3b5bdb 0%, #2f4cc0 100%);
}

.novak-modal__btn--primary:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}
</style>
