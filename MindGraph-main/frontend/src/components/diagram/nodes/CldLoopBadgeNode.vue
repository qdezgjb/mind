<script setup lang="ts">
/**
 * CldLoopBadgeNode - Centered feedback loop identifier badge inside each closed cycle.
 *
 * Supports 3 international notation styles switchable in one click:
 * - 'rb': Standard modern Sterman/Kumu R1 / B1 inside clockwise/counterclockwise circular arrow
 * - 'plus_minus': Academic Vensim 3/4 circular arrow with bold + or - center bar
 * - 'metaphor_icons': Peter Senge Fifth Discipline snowball (R) / balance scale (B) icons
 *
 * Hover or click triggers Kumu-style single-loop spotlight across the entire canvas.
 */
import { computed, nextTick, ref } from 'vue'

import {
  activeSpotlightLoopId,
  setHoveredCldLoop,
  togglePinnedCldLoop,
  useCausalLoopState,
} from '@/composables/causalLoop/useCausalLoopState'
import { useLanguage } from '@/composables/core/useLanguage'
import { useDiagramSession } from '@/composables/diagram/useDiagramSession'
import type { MindGraphNodeProps } from '@/types'

const props = defineProps<MindGraphNodeProps>()
const diagramStore = useDiagramSession()
const { currentLanguage } = useLanguage()
const { loopBadgeStyle, pinnedLoopId } = useCausalLoopState()

const isZh = computed(() => String(currentLanguage.value || 'zh').startsWith('zh'))
const isEditing = ref(false)
const editName = ref('')
const inputRef = ref<HTMLInputElement | null>(null)

const loopId = computed(() => String(props.data?.loopId || 'R1'))
const loopType = computed<'R' | 'B'>(() => (props.data?.loopType === 'B' ? 'B' : 'R'))
const direction = computed<'clockwise' | 'counterclockwise'>(() =>
  props.data?.direction === 'counterclockwise' ? 'counterclockwise' : 'clockwise'
)
const negCount = computed(() => Number(props.data?.negativeLinkCount ?? 0))

const isPinned = computed(() => pinnedLoopId.value === loopId.value)
const isActive = computed(() => activeSpotlightLoopId.value === loopId.value)
const isDimmed = computed(
  () => Boolean(activeSpotlightLoopId.value) && activeSpotlightLoopId.value !== loopId.value
)

const accentColor = computed(() => (loopType.value === 'R' ? '#EA580C' : '#0D9488'))
const softFill = computed(() =>
  loopType.value === 'R' ? 'rgba(255, 247, 237, 0.92)' : 'rgba(240, 253, 250, 0.92)'
)

const tooltipText = computed(() => {
  const parity = isZh.value
    ? `${negCount.value} 条负边（${negCount.value % 2 === 0 ? '偶数 → 增强 R' : '奇数 → 调节 B'}）`
    : `${negCount.value} negative link(s) -> ${loopType.value === 'R' ? 'Reinforcing R' : 'Balancing B'}`
  return `${loopId.value} · ${props.data?.label || ''} — ${parity}`
})

function handleEnter(): void {
  setHoveredCldLoop(loopId.value)
}

function handleLeave(): void {
  setHoveredCldLoop(null)
}

function handleClick(event: MouseEvent): void {
  event.stopPropagation()
  togglePinnedCldLoop(loopId.value)
}

async function handleDoubleClick(event: MouseEvent): Promise<void> {
  event.stopPropagation()
  editName.value = props.data?.label || ''
  isEditing.value = true
  await nextTick()
  inputRef.value?.focus()
  inputRef.value?.select()
}

function commitName(): void {
  if (!isEditing.value) return
  isEditing.value = false
  const trimmed = editName.value.trim()
  if (trimmed && trimmed !== props.data?.label) {
    diagramStore.updateNode(props.id, { text: trimmed })
  }
}
</script>

<template>
  <div
    class="cld-loop-badge"
    :class="{
      'cld-loop-badge--active': isActive,
      'cld-loop-badge--pinned': isPinned,
      'cld-loop-badge--dimmed': isDimmed,
    }"
    :title="tooltipText"
    @mouseenter="handleEnter"
    @mouseleave="handleLeave"
    @click="handleClick"
    @dblclick="handleDoubleClick"
  >
    <!-- Rotating circular arrow + center symbol -->
    <div class="cld-loop-ring" :style="{ backgroundColor: softFill }">
      <svg viewBox="0 0 54 54" class="cld-loop-svg">
        <!-- 3/4 circular loop arrow matching exact Shoelace direction -->
        <g
          :transform="direction === 'counterclockwise' ? 'translate(54, 0) scale(-1, 1)' : undefined"
        >
          <path
            d="M 27 7 A 20 20 0 1 1 11.2 14.8"
            fill="none"
            :stroke="accentColor"
            stroke-width="2.6"
            stroke-linecap="round"
          />
          <!-- Arrowhead tangent to clockwise end at top-left -->
          <polygon points="8,11 16,13.5 11.2,19.8" :fill="accentColor" />
        </g>

        <!-- Mode 1: Standard R / B -->
        <text
          v-if="loopBadgeStyle === 'rb'"
          x="27"
          y="32"
          text-anchor="middle"
          font-size="15"
          font-weight="800"
          :fill="accentColor"
        >
          {{ loopId }}
        </text>

        <!-- Mode 2: Vensim Academic Bold + / - -->
        <g v-else-if="loopBadgeStyle === 'plus_minus'">
          <line
            x1="18"
            y1="27"
            x2="36"
            y2="27"
            :stroke="accentColor"
            stroke-width="3.4"
            stroke-linecap="round"
          />
          <line
            v-if="loopType === 'R'"
            x1="27"
            y1="18"
            x2="27"
            y2="36"
            :stroke="accentColor"
            stroke-width="3.4"
            stroke-linecap="round"
          />
        </g>

        <!-- Mode 3: Senge Fifth Discipline Snowball (R) / Balance Scale (B) -->
        <g v-else>
          <!-- Snowball rolling down slope -->
          <template v-if="loopType === 'R'">
            <line x1="16" y1="35" x2="38" y2="26" :stroke="accentColor" stroke-width="2" />
            <circle cx="28" cy="24" r="6.5" :fill="accentColor" opacity="0.22" :stroke="accentColor" stroke-width="1.8" />
            <path d="M 25 22 Q 28 20 31 23" fill="none" :stroke="accentColor" stroke-width="1.5" />
          </template>
          <!-- Balance scale -->
          <template v-else>
            <line x1="17" y1="24" x2="37" y2="24" :stroke="accentColor" stroke-width="2.2" stroke-linecap="round" />
            <polygon points="27,25 23,34 31,34" :fill="accentColor" />
            <circle cx="18" cy="28" r="2.6" :fill="accentColor" />
            <circle cx="36" cy="28" r="2.6" :fill="accentColor" />
          </template>
        </g>
      </svg>
    </div>

    <!-- Short human-readable loop story title -->
    <div v-if="!isEditing" class="cld-loop-name" :style="{ color: accentColor }">
      {{ data?.label }}
    </div>
    <input
      v-else
      ref="inputRef"
      v-model="editName"
      class="cld-loop-input nodrag nopan"
      @blur="commitName"
      @keydown.enter.prevent="commitName"
      @keydown.escape="isEditing = false"
    />
  </div>
</template>

<style scoped>
.cld-loop-badge {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 3px;
  cursor: pointer;
  user-select: none;
  padding: 4px 6px;
  border-radius: 12px;
  transition:
    opacity 0.2s ease,
    transform 0.16s ease,
    filter 0.18s ease;
}

.cld-loop-badge:hover,
.cld-loop-badge--active {
  transform: scale(1.07);
}

.cld-loop-badge--pinned .cld-loop-ring {
  box-shadow: 0 0 0 3px rgba(59, 91, 219, 0.25), 0 4px 12px rgba(15, 23, 42, 0.12);
}

.cld-loop-badge--dimmed {
  opacity: 0.22;
}

.cld-loop-ring {
  width: 48px;
  height: 48px;
  border-radius: 999px;
  display: flex;
  align-items: center;
  justify-content: center;
  box-shadow: 0 2px 8px rgba(15, 23, 42, 0.08);
  transition: box-shadow 0.2s ease;
}

.cld-loop-svg {
  width: 46px;
  height: 46px;
}

.cld-loop-name {
  max-width: 136px;
  font-size: 12px;
  font-weight: 700;
  line-height: 1.25;
  text-align: center;
  background: rgba(255, 255, 255, 0.88);
  padding: 1px 7px;
  border-radius: 999px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  box-shadow: 0 1px 3px rgba(15, 23, 42, 0.06);
}

.cld-loop-input {
  width: 118px;
  font-size: 12px;
  text-align: center;
  border: 1.5px solid #0d9488;
  border-radius: 6px;
  padding: 1px 5px;
  background: #ffffff;
  color: #0f172a;
  outline: none;
}
</style>
