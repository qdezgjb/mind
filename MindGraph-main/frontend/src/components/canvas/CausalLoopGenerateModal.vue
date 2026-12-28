<script setup lang="ts">
/**
 * CausalLoopGenerateModal — Clean dynamic-question AI generation modal for
 * Causal Loop Diagrams (`causal_loop_diagram`).
 */
import { computed, nextTick, ref, watch } from 'vue'

import { ElDialog } from 'element-plus'

import { Loader2, RefreshCw, Settings2, Sparkles, X } from '@lucide/vue'

import {
  parseCldCollaborativeTerms,
  useCausalLoopGenerate,
} from '@/composables/causalLoop/useCausalLoopGenerate'
import { useLanguage } from '@/composables/core/useLanguage'

const { currentLanguage } = useLanguage()
const {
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
  closeModal,
  cancelGeneration,
  submitGeneration,
} = useCausalLoopGenerate()

const textareaRef = ref<HTMLTextAreaElement | null>(null)
const isZh = computed(() => String(currentLanguage.value || 'zh').startsWith('zh'))
const parsedTerms = computed(() => parseCldCollaborativeTerms(collaborativeTermsInput.value))

const quickExamples = computed(() =>
  isZh.value
    ? [
        '为什么考前熬夜刷题短期有效，长期反而成绩下滑？',
        '为什么全球变暖突破临界点后容易自我加速？',
        '为什么草原过度放牧最终导致草场与牧民收入双双崩溃？',
        '为什么越刷短视频越容易陷入专注力下降与焦虑循环？',
      ]
    : [
        'Why does late-night cramming help short-term yet hurt grades long-term?',
        'Why does global warming accelerate once ice-albedo tipping points are crossed?',
        'Why does overgrazing a shared pasture eventually collapse herd income?',
        'Why do short-video recommendations reinforce attention fatigue?',
      ]
)

watch(isOpen, async (open) => {
  if (!open) return
  await nextTick()
  textareaRef.value?.focus()
})

function pickExample(example: string): void {
  if (isGenerating.value) return
  dynamicQuestionInput.value = example
  errorMessage.value = ''
  textareaRef.value?.focus()
}

function removeTerm(term: string): void {
  if (isGenerating.value) return
  const sep = isZh.value ? '，' : ', '
  collaborativeTermsInput.value = parsedTerms.value.filter((t) => t !== term).join(sep)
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
    width="620px"
    align-center
    append-to-body
    class="cld-generate-dialog"
    @close="closeModal"
  >
    <div class="cld-modal-shell">
      <!-- Header -->
      <div class="cld-modal-header">
        <div class="cld-modal-title-group">
          <div class="cld-modal-icon">
            <RefreshCw :size="18" />
          </div>
          <div>
            <h3 class="cld-modal-title">
              {{ isZh ? 'AI 生成因果循环图（CLD）' : 'Generate Causal Loop Diagram' }}
            </h3>
            <p class="cld-modal-subtitle">
              {{
                isZh
                  ? '输入随时间演化的动态问题，自动提取中性变量、+/- 极性、|| 延迟并锁定 R/B 反馈回路'
                  : 'Enter a dynamic question to build neutral variables, +/- links, || delays & verified R/B loops'
              }}
            </p>
          </div>
        </div>
        <button type="button" class="cld-close-btn" @click="handleClose">
          <X :size="18" />
        </button>
      </div>

      <!-- Dynamic Question Input -->
      <div class="cld-field-block">
        <label class="cld-field-label">
          {{ isZh ? '动态问题 / 系统现象' : 'Dynamic Question / System Phenomenon' }}
        </label>
        <textarea
          ref="textareaRef"
          v-model="dynamicQuestionInput"
          rows="2"
          :disabled="isGenerating"
          class="cld-textarea"
          :placeholder="
            isZh
              ? '例如：为什么考前熬夜刷题短期有效，长期反而成绩下滑？'
              : 'e.g. Why does global warming accelerate past tipping points?'
          "
          @keydown="handleKeydown"
        />
        <div class="cld-examples-wrap">
          <button
            v-for="example in quickExamples"
            :key="example"
            type="button"
            class="cld-example-chip"
            :disabled="isGenerating"
            @click="pickExample(example)"
          >
            {{ example }}
          </button>
        </div>
      </div>

      <!-- Co-creation & Visual Presets -->
      <div class="cld-advanced-card">
        <div class="cld-advanced-header">
          <Settings2 :size="14" />
          <span>{{ isZh ? '高级设置与符号风格' : 'Co-Creation & Visual Notation' }}</span>
        </div>

        <div class="cld-sub-field">
          <div class="cld-sub-label-row">
            <span class="cld-sub-label">
              {{ isZh ? '人机协作必含变量（可选）' : 'Required Variables (Optional)' }}
            </span>
            <span v-if="parsedTerms.length" class="cld-count-badge">
              {{ isZh ? `已识别 ${parsedTerms.length} 项` : `${parsedTerms.length} items` }}
            </span>
          </div>
          <input
            v-model="collaborativeTermsInput"
            type="text"
            :disabled="isGenerating"
            class="cld-input"
            :placeholder="
              isZh
                ? '输入必须纳入系统的关键变量，用「，」隔开（例如：地表反照率，冻土甲烷，海洋热惯性）'
                : 'Comma-separated variables to include (e.g. Surface Albedo, Permafrost Methane)'
            "
          />
          <div v-if="parsedTerms.length" class="cld-term-chips">
            <span v-for="term in parsedTerms" :key="term" class="cld-term-chip">
              {{ term }}
              <button type="button" class="cld-term-remove" @click="removeTerm(term)">×</button>
            </span>
          </div>
        </div>

        <div class="cld-presets-grid">
          <div class="cld-preset-item">
            <span class="cld-preset-label">{{ isZh ? '节点外观' : 'Node Style' }}</span>
            <div class="cld-segmented">
              <button
                type="button"
                :class="{ active: selectedNodeStyle === 'kumu_card' }"
                :disabled="isGenerating"
                @click="selectedNodeStyle = 'kumu_card'"
              >
                {{ isZh ? '圆角卡片' : 'Cards' }}
              </button>
              <button
                type="button"
                :class="{ active: selectedNodeStyle === 'vensim_borderless' }"
                :disabled="isGenerating"
                @click="selectedNodeStyle = 'vensim_borderless'"
              >
                {{ isZh ? 'Vensim无框' : 'Vensim' }}
              </button>
            </div>
          </div>

          <div class="cld-preset-item">
            <span class="cld-preset-label">{{ isZh ? '极性记法' : 'Polarity' }}</span>
            <div class="cld-segmented">
              <button
                type="button"
                :class="{ active: selectedPolarityMode === 'plus_minus' }"
                :disabled="isGenerating"
                @click="selectedPolarityMode = 'plus_minus'"
              >
                + / −
              </button>
              <button
                type="button"
                :class="{ active: selectedPolarityMode === 'same_opposite' }"
                :disabled="isGenerating"
                @click="selectedPolarityMode = 'same_opposite'"
              >
                {{ isZh ? '同 / 反' : 'S / O' }}
              </button>
            </div>
          </div>

          <div class="cld-preset-item">
            <span class="cld-preset-label">{{ isZh ? '回路徽标' : 'Loop Badge' }}</span>
            <div class="cld-segmented">
              <button
                type="button"
                :class="{ active: selectedBadgeStyle === 'rb' }"
                :disabled="isGenerating"
                @click="selectedBadgeStyle = 'rb'"
              >
                R / B
              </button>
              <button
                type="button"
                :class="{ active: selectedBadgeStyle === 'plus_minus' }"
                :disabled="isGenerating"
                @click="selectedBadgeStyle = 'plus_minus'"
              >
                + / −
              </button>
              <button
                type="button"
                :class="{ active: selectedBadgeStyle === 'metaphor_icons' }"
                :disabled="isGenerating"
                @click="selectedBadgeStyle = 'metaphor_icons'"
              >
                {{ isZh ? '雪球天平' : 'Icons' }}
              </button>
            </div>
          </div>
        </div>
      </div>

      <!-- Progress Bar when Generating -->
      <div v-if="isGenerating" class="cld-progress-box">
        <div class="cld-progress-row">
          <span class="cld-progress-text">
            <Loader2 :size="15" class="cld-spin" />
            {{ stageMessage || (isZh ? '正在生成因果循环图…' : 'Generating...') }}
          </span>
          <span class="cld-progress-step">{{ stageIndex }}/{{ stageTotal }}</span>
        </div>
        <div class="cld-progress-track">
          <div class="cld-progress-fill" :style="{ width: `${progressPercent}%` }" />
        </div>
      </div>

      <!-- Error Alert -->
      <div v-if="errorMessage" class="cld-error-box">
        {{ errorMessage }}
      </div>

      <!-- Footer -->
      <div class="cld-modal-footer">
        <button type="button" class="cld-btn-secondary" @click="handleClose">
          {{ isGenerating ? (isZh ? '取消生成' : 'Cancel') : isZh ? '关闭' : 'Close' }}
        </button>
        <button
          type="button"
          class="cld-btn-primary"
          :disabled="isGenerating || !dynamicQuestionInput.trim()"
          @click="submitGeneration"
        >
          <Sparkles v-if="!isGenerating" :size="15" />
          <Loader2 v-else :size="15" class="cld-spin" />
          <span>{{ isGenerating ? (isZh ? '生成中…' : 'Generating...') : isZh ? '开始生成因果循环图' : 'Generate CLD' }}</span>
        </button>
      </div>
    </div>
  </ElDialog>
</template>

<style scoped>
.cld-modal-shell {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.cld-modal-header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
}

.cld-modal-title-group {
  display: flex;
  align-items: flex-start;
  gap: 12px;
}

.cld-modal-icon {
  width: 38px;
  height: 38px;
  border-radius: 10px;
  background: linear-gradient(135deg, #0d9488 0%, #3b5bdb 100%);
  color: #ffffff;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.cld-modal-title {
  margin: 0;
  font-size: 16px;
  font-weight: 700;
  color: #0f172a;
}

.cld-modal-subtitle {
  margin: 3px 0 0;
  font-size: 12.5px;
  color: #64748b;
  line-height: 1.45;
}

.cld-close-btn {
  border: none;
  background: transparent;
  color: #94a3b8;
  cursor: pointer;
  padding: 4px;
  border-radius: 6px;
}

.cld-close-btn:hover {
  background: #f1f5f9;
  color: #334155;
}

.cld-field-block {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.cld-field-label {
  font-size: 13px;
  font-weight: 600;
  color: #1e293b;
}

.cld-textarea,
.cld-input {
  width: 100%;
  border: 1.5px solid #cbd5e1;
  border-radius: 10px;
  padding: 10px 12px;
  font-size: 14px;
  color: #0f172a;
  background: #ffffff;
  outline: none;
  transition: border-color 0.16s ease, box-shadow 0.16s ease;
  resize: vertical;
  box-sizing: border-box;
}

.cld-textarea:focus,
.cld-input:focus {
  border-color: #0d9488;
  box-shadow: 0 0 0 3px rgba(13, 148, 136, 0.14);
}

.cld-examples-wrap {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.cld-example-chip {
  padding: 4px 10px;
  border-radius: 999px;
  border: 1px solid #e2e8f0;
  background: #f8fafc;
  color: #475569;
  font-size: 12px;
  cursor: pointer;
  transition: all 0.14s ease;
  text-align: left;
}

.cld-example-chip:hover:not(:disabled) {
  border-color: #0d9488;
  background: #f0fdfa;
  color: #0f766e;
}

.cld-advanced-card {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 12px 14px;
  border-radius: 12px;
  background: #f8fafc;
  border: 1px solid #e2e8f0;
}

.cld-advanced-header {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 12.5px;
  font-weight: 700;
  color: #334155;
}

.cld-sub-field {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.cld-sub-label-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.cld-sub-label {
  font-size: 12.5px;
  font-weight: 600;
  color: #475569;
}

.cld-count-badge {
  font-size: 11px;
  font-weight: 600;
  color: #0f766e;
  background: #ccfbf1;
  padding: 1px 7px;
  border-radius: 999px;
}

.cld-term-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
}

.cld-term-chip {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 2px 8px;
  border-radius: 999px;
  background: #fef3c7;
  color: #92400e;
  font-size: 12px;
  font-weight: 600;
}

.cld-term-remove {
  border: none;
  background: transparent;
  color: #b45309;
  cursor: pointer;
  padding: 0 2px;
  font-weight: 700;
}

.cld-presets-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 10px;
}

.cld-preset-item {
  display: flex;
  flex-direction: column;
  gap: 5px;
}

.cld-preset-label {
  font-size: 12px;
  font-weight: 600;
  color: #64748b;
}

.cld-segmented {
  display: flex;
  border-radius: 8px;
  background: #e2e8f0;
  padding: 2px;
  gap: 2px;
}

.cld-segmented button {
  flex: 1;
  border: none;
  background: transparent;
  color: #475569;
  font-size: 11.5px;
  font-weight: 600;
  padding: 4px 4px;
  border-radius: 6px;
  cursor: pointer;
  white-space: nowrap;
}

.cld-segmented button.active {
  background: #ffffff;
  color: #0f766e;
  box-shadow: 0 1px 3px rgba(15, 23, 42, 0.1);
}

.cld-progress-box {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: 10px 12px;
  border-radius: 10px;
  background: #f0fdfa;
  border: 1px solid #99f6e4;
}

.cld-progress-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 12.5px;
  color: #0f766e;
  font-weight: 600;
}

.cld-progress-text {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.cld-progress-track {
  height: 6px;
  border-radius: 999px;
  background: #ccfbf1;
  overflow: hidden;
}

.cld-progress-fill {
  height: 100%;
  border-radius: 999px;
  background: linear-gradient(90deg, #0d9488, #3b5bdb);
  transition: width 0.35s ease;
}

.cld-error-box {
  padding: 9px 12px;
  border-radius: 8px;
  background: #fef2f2;
  border: 1px solid #fecaca;
  color: #b91c1c;
  font-size: 12.5px;
}

.cld-modal-footer {
  display: flex;
  justify-content: flex-end;
  gap: 10px;
  padding-top: 4px;
}

.cld-btn-secondary {
  padding: 8px 16px;
  border-radius: 9px;
  border: 1px solid #cbd5e1;
  background: #ffffff;
  color: #475569;
  font-size: 13.5px;
  font-weight: 600;
  cursor: pointer;
}

.cld-btn-primary {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 8px 18px;
  border-radius: 9px;
  border: none;
  background: linear-gradient(135deg, #0d9488 0%, #3b5bdb 100%);
  color: #ffffff;
  font-size: 13.5px;
  font-weight: 600;
  cursor: pointer;
  box-shadow: 0 4px 12px rgba(13, 148, 136, 0.28);
}

.cld-btn-primary:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}

.cld-spin {
  animation: cld-spin-anim 1s linear infinite;
}

@keyframes cld-spin-anim {
  from {
    transform: rotate(0deg);
  }
  to {
    transform: rotate(360deg);
  }
}
</style>
