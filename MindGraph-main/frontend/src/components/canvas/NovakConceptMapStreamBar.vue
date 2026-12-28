<script setup lang="ts">
/**
 * NovakConceptMapStreamBar — Lightweight floating glass pill shown at the
 * bottom-center of the concept-map canvas during streaming generation and
 * top-down progressive reveal. Completely hidden when stream mode is idle.
 */
import { computed, onUnmounted } from 'vue'

import { FastForward, Loader2, Pause, Play, Sparkles, X } from '@lucide/vue'

import { eventBus } from '@/composables/core/useEventBus'
import { useLanguage } from '@/composables/core/useLanguage'
import { useNovakConceptMapGenerate } from '@/composables/novakConceptMap/useNovakConceptMapGenerate'
import { useNovakConceptMapStreamReveal } from '@/composables/novakConceptMap/useNovakConceptMapStreamReveal'

const { currentLanguage } = useLanguage()
const {
  stageMessage,
  stageIndex,
  stageTotal,
  progressPercent: generatePercent,
  cancelGeneration,
} = useNovakConceptMapGenerate()
const {
  isActive,
  isGenerating,
  isRevealing,
  isPaused,
  currentStepIndex,
  totalSteps,
  progressPercent: revealPercent,
  togglePause,
  skipReveal,
  reset,
} = useNovakConceptMapStreamReveal()

const barPercent = computed(() =>
  isGenerating.value ? generatePercent.value : revealPercent.value
)

const copy = computed(() => {
  if (currentLanguage.value === 'zh') {
    return {
      generatingFallback: '正在构思并排版概念图...',
      revealingLabel: (cur: number, total: number) => `正在流式呈现概念图（${cur} / ${total}）`,
      pausedLabel: (cur: number, total: number) => `流式呈现已暂停（${cur} / ${total}）`,
      cancel: '取消生成',
      pause: '暂停',
      resume: '继续',
      showAll: '立即全部显示',
    }
  }
  if (currentLanguage.value === 'zh-tw') {
    return {
      generatingFallback: '正在構思並排版概念圖...',
      revealingLabel: (cur: number, total: number) => `正在串流呈現概念圖（${cur} / ${total}）`,
      pausedLabel: (cur: number, total: number) => `串流呈現已暫停（${cur} / ${total}）`,
      cancel: '取消生成',
      pause: '暫停',
      resume: '繼續',
      showAll: '立即全部顯示',
    }
  }
  return {
    generatingFallback: 'Generating and laying out concept map...',
    revealingLabel: (cur: number, total: number) => `Streaming concept map (${cur} / ${total})`,
    pausedLabel: (cur: number, total: number) => `Streaming paused (${cur} / ${total})`,
    cancel: 'Cancel',
    pause: 'Pause',
    resume: 'Resume',
    showAll: 'Show All',
  }
})

const statusText = computed(() => {
  if (isGenerating.value) {
    const msg = stageMessage.value || copy.value.generatingFallback
    if (stageTotal.value > 0 && stageIndex.value > 0) {
      return `[${stageIndex.value}/${stageTotal.value}] ${msg}`
    }
    return msg
  }
  const cur = Math.min(currentStepIndex.value, totalSteps.value)
  return isPaused.value
    ? copy.value.pausedLabel(cur, totalSteps.value)
    : copy.value.revealingLabel(cur, totalSteps.value)
})

const stopLoadedFromLibrary = eventBus.on('diagram:loaded_from_library', () => {
  if (isRevealing.value) {
    reset()
  }
})

onUnmounted(() => {
  stopLoadedFromLibrary()
  if (isRevealing.value) {
    reset()
  }
})
</script>

<template>
  <Transition name="novak-stream-bar-fade">
    <div
      v-if="isActive"
      class="novak-stream-bar-host"
      role="status"
      aria-live="polite"
      data-testid="novak-stream-bar"
    >
      <div class="novak-stream-bar">
        <div class="novak-stream-bar__main">
          <Loader2
            v-if="isGenerating"
            class="novak-stream-bar__icon h-4 w-4 animate-spin shrink-0"
            aria-hidden="true"
          />
          <Sparkles
            v-else
            class="novak-stream-bar__icon h-4 w-4 shrink-0"
            aria-hidden="true"
          />
          <div class="novak-stream-bar__info">
            <span class="novak-stream-bar__text">{{ statusText }}</span>
            <div class="novak-stream-bar__track">
              <div
                class="novak-stream-bar__fill"
                :style="{ width: `${barPercent}%` }"
              />
            </div>
          </div>
        </div>

        <div class="novak-stream-bar__actions">
          <button
            v-if="isGenerating"
            type="button"
            class="novak-stream-bar__btn novak-stream-bar__btn--ghost"
            data-testid="novak-stream-cancel-btn"
            @click="cancelGeneration"
          >
            <X class="h-3.5 w-3.5" />
            <span>{{ copy.cancel }}</span>
          </button>

          <template v-else>
            <button
              type="button"
              class="novak-stream-bar__btn novak-stream-bar__btn--ghost"
              data-testid="novak-stream-pause-btn"
              @click="togglePause"
            >
              <Play
                v-if="isPaused"
                class="h-3.5 w-3.5"
              />
              <Pause
                v-else
                class="h-3.5 w-3.5"
              />
              <span>{{ isPaused ? copy.resume : copy.pause }}</span>
            </button>
            <button
              type="button"
              class="novak-stream-bar__btn novak-stream-bar__btn--primary"
              data-testid="novak-stream-skip-btn"
              @click="skipReveal"
            >
              <FastForward class="h-3.5 w-3.5" />
              <span>{{ copy.showAll }}</span>
            </button>
          </template>
        </div>
      </div>
    </div>
  </Transition>
</template>

<style scoped>
.novak-stream-bar-host {
  position: absolute;
  left: 50%;
  bottom: 20px;
  transform: translateX(-50%);
  z-index: 45;
  pointer-events: none;
  max-width: calc(100% - 32px);
}

.novak-stream-bar {
  pointer-events: auto;
  display: flex;
  align-items: center;
  gap: 14px;
  padding: 10px 14px;
  border-radius: 14px;
  border: 1px solid rgba(74, 114, 212, 0.24);
  background: rgba(255, 255, 255, 0.94);
  backdrop-filter: blur(12px);
  box-shadow:
    0 10px 28px rgba(15, 23, 42, 0.12),
    0 2px 6px rgba(59, 91, 219, 0.08);
}

.novak-stream-bar__main {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}

.novak-stream-bar__icon {
  color: #3b5bdb;
}

.novak-stream-bar__info {
  display: flex;
  flex-direction: column;
  gap: 5px;
  min-width: 190px;
  max-width: 340px;
}

.novak-stream-bar__text {
  font-size: 12.5px;
  font-weight: 600;
  color: #1e293b;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  font-variant-numeric: tabular-nums;
}

.novak-stream-bar__track {
  height: 4px;
  width: 100%;
  border-radius: 999px;
  background: #e2e8f0;
  overflow: hidden;
}

.novak-stream-bar__fill {
  height: 100%;
  border-radius: 999px;
  background: linear-gradient(90deg, #3b5bdb 0%, #5c7cfa 100%);
  transition: width 0.22s ease;
}

.novak-stream-bar__actions {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  flex-shrink: 0;
}

.novak-stream-bar__btn {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 5px 10px;
  border-radius: 8px;
  border: 1px solid transparent;
  font-size: 12px;
  font-weight: 600;
  white-space: nowrap;
  cursor: pointer;
  transition:
    background-color 0.15s ease,
    border-color 0.15s ease,
    color 0.15s ease;
}

.novak-stream-bar__btn--ghost {
  background: #f1f5f9;
  border-color: #e2e8f0;
  color: #334155;
}

.novak-stream-bar__btn--ghost:hover {
  background: #e2e8f0;
  color: #0f172a;
}

.novak-stream-bar__btn--primary {
  background: linear-gradient(180deg, #4a72d4 0%, #3b5bdb 100%);
  color: #ffffff;
}

.novak-stream-bar__btn--primary:hover {
  background: linear-gradient(180deg, #3b5bdb 0%, #2f4cc0 100%);
}

.novak-stream-bar-fade-enter-active,
.novak-stream-bar-fade-leave-active {
  transition:
    opacity 0.22s ease,
    transform 0.22s ease;
}

.novak-stream-bar-fade-enter-from,
.novak-stream-bar-fade-leave-to {
  opacity: 0;
  transform: translate(-50%, 10px);
}
</style>
