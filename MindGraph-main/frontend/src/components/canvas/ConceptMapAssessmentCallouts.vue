<script setup lang="ts">
/**
 * ConceptMapAssessmentCallouts — Non-blocking left/right blank-space callout
 * cards with high-craft curved gradient Bézier pointers anchored to exact
 * problem nodes/linking phrases on the canvas (same visual craft as
 * HanddrawnFocusQuestionPrompt).
 */
import { computed, nextTick, onUnmounted, ref, watch } from 'vue'

import { AlertTriangle, GripVertical, Sparkles, X } from '@lucide/vue'

import { useLanguage } from '@/composables/core/useLanguage'
import { useDiagramSession } from '@/composables/diagram/useDiagramSession'
import {
  type AssessmentRectMetrics,
  type ComputedCalloutLayout,
  computeAssessmentCalloutLayouts,
  useConceptMapAssessment,
} from '@/composables/novakConceptMap/useConceptMapAssessment'

const { currentLanguage } = useLanguage()
const diagramStore = useDiagramSession()
const {
  visibleCallouts,
  customCalloutOffsets,
  activeCalloutId,
  setCalloutOffset,
  dismissCallout,
  focusCalloutOnCanvas,
} = useConceptMapAssessment()

const layerRef = ref<HTMLElement | null>(null)
const cardElMap = new Map<string, HTMLElement>()
const latestAnchorRects = new Map<string, AssessmentRectMetrics>()
const layouts = ref<ComputedCalloutLayout[]>([])
const draggingCalloutId = ref<string | null>(null)
let suppressNextClickId: string | null = null
let activeDragCleanup: (() => void) | null = null

const copy = computed(() => {
  if (currentLanguage.value === 'zh') {
    return {
      errorBadge: '错误 / 迷思',
      warningBadge: '修改建议',
      suggestionPrefix: '建议：',
      dismissLabel: '收起此条批注',
    }
  }
  if (currentLanguage.value === 'zh-tw') {
    return {
      errorBadge: '錯誤 / 迷思',
      warningBadge: '修改建議',
      suggestionPrefix: '建議：',
      dismissLabel: '收起此條批註',
    }
  }
  return {
    errorBadge: 'Error',
    warningBadge: 'Suggestion',
    suggestionPrefix: 'Fix: ',
    dismissLabel: 'Dismiss annotation',
  }
})

function setCardRef(id: string, el: unknown): void {
  if (el instanceof HTMLElement) {
    cardElMap.set(id, el)
  } else {
    cardElMap.delete(id)
  }
}

let rafId = 0

function measureCallouts(): void {
  const list = visibleCallouts.value
  if (list.length === 0) {
    layouts.value = []
    return
  }
  const layerEl = layerRef.value
  const hostEl = layerEl?.parentElement
  if (!layerEl || !hostEl) return

  const hostRect = hostEl.getBoundingClientRect()
  if (hostRect.width < 1 || hostRect.height < 1) return

  const anchorRects = new Map<string, AssessmentRectMetrics>()
  let minLeft = Infinity
  let minTop = Infinity
  let maxRight = -Infinity
  let maxBottom = -Infinity

  const flowNodeEls = hostEl.querySelectorAll('.vue-flow__node[data-id]')
  for (const el of flowNodeEls) {
    const id = el.getAttribute('data-id')
    if (!id) continue
    const inner = el.querySelector('.concept-node, .linking-phrase-node') ?? el
    const r = inner.getBoundingClientRect()
    if (r.width < 1 || r.height < 1) continue
    const localRect: AssessmentRectMetrics = {
      left: r.left - hostRect.left,
      top: r.top - hostRect.top,
      width: r.width,
      height: r.height,
    }
    anchorRects.set(id, localRect)
    minLeft = Math.min(minLeft, localRect.left)
    minTop = Math.min(minTop, localRect.top)
    maxRight = Math.max(maxRight, localRect.left + localRect.width)
    maxBottom = Math.max(maxBottom, localRect.top + localRect.height)
  }

  const diagramBounds: AssessmentRectMetrics =
    Number.isFinite(minLeft) && maxRight > minLeft
      ? {
          left: minLeft,
          top: minTop,
          width: maxRight - minLeft,
          height: maxBottom - minTop,
        }
      : {
          left: hostRect.width * 0.25,
          top: hostRect.height * 0.15,
          width: hostRect.width * 0.5,
          height: hostRect.height * 0.65,
        }

  const cardSizes = new Map<string, { width: number; height: number }>()
  for (const [id, el] of cardElMap.entries()) {
    const cr = el.getBoundingClientRect()
    if (cr.width > 20 && cr.height > 20) {
      cardSizes.set(id, { width: cr.width, height: cr.height })
    }
  }

  const panelEl = hostEl.querySelector('[data-testid="concept-map-assessment-panel"]')
  let leftSafeInset: number | undefined
  if (panelEl) {
    const pr = panelEl.getBoundingClientRect()
    if (pr.width > 20) {
      leftSafeInset = Math.max(0, pr.right - hostRect.left) + 14
    }
  }

  latestAnchorRects.clear()
  for (const [id, rect] of anchorRects.entries()) {
    latestAnchorRects.set(id, rect)
  }

  layouts.value = computeAssessmentCalloutLayouts({
    callouts: list,
    anchorRects,
    diagramBounds,
    containerSize: { width: hostRect.width, height: hostRect.height },
    cardSizes,
    leftSafeInset,
    customOffsets: customCalloutOffsets.value,
  })
}

function scheduleMeasure(): void {
  if (rafId) return
  rafId = window.requestAnimationFrame(() => {
    rafId = 0
    measureCallouts()
  })
}

let resizeObserver: ResizeObserver | null = null
let mutationObserver: MutationObserver | null = null
let settleTimer: number | null = null

function attachObservers(): void {
  const hostEl = layerRef.value?.parentElement
  if (!hostEl) return
  if (typeof ResizeObserver !== 'undefined') {
    resizeObserver = new ResizeObserver(() => scheduleMeasure())
    resizeObserver.observe(hostEl)
  }
  const viewportEl = hostEl.querySelector('.vue-flow__transformationpane')
  if (viewportEl && typeof MutationObserver !== 'undefined') {
    mutationObserver = new MutationObserver(() => scheduleMeasure())
    mutationObserver.observe(viewportEl, {
      attributes: true,
      attributeFilter: ['style', 'class'],
      subtree: true,
    })
  }
  window.addEventListener('resize', scheduleMeasure)
}

function detachObservers(): void {
  if (rafId) {
    window.cancelAnimationFrame(rafId)
    rafId = 0
  }
  if (settleTimer !== null) {
    window.clearTimeout(settleTimer)
    settleTimer = null
  }
  resizeObserver?.disconnect()
  resizeObserver = null
  mutationObserver?.disconnect()
  mutationObserver = null
  window.removeEventListener('resize', scheduleMeasure)
}

watch(
  visibleCallouts,
  async (list) => {
    detachObservers()
    if (list.length === 0) {
      layouts.value = []
      return
    }
    await nextTick()
    attachObservers()
    measureCallouts()
    // Re-measure after card DOM heights and fitView transition settle (~380ms).
    settleTimer = window.setTimeout(() => {
      settleTimer = null
      measureCallouts()
      // Second pass once actual card heights are recorded in cardElMap.
      scheduleMeasure()
    }, 380)
  },
  { immediate: true }
)

watch(
  () => diagramStore.data?.nodes,
  () => {
    if (visibleCallouts.value.length > 0) {
      scheduleMeasure()
    }
  },
  { deep: true }
)

watch(customCalloutOffsets, () => {
  if (visibleCallouts.value.length > 0 && !draggingCalloutId.value) {
    scheduleMeasure()
  }
})

onUnmounted(() => {
  activeDragCleanup?.()
  activeDragCleanup = null
  detachObservers()
  cardElMap.clear()
})

function isDimmed(calloutId: string): boolean {
  return activeCalloutId.value !== null && activeCalloutId.value !== calloutId
}

function handleCalloutMouseEnter(calloutId: string): void {
  if (draggingCalloutId.value && draggingCalloutId.value !== calloutId) return
  activeCalloutId.value = calloutId
}

function handleCalloutMouseLeave(calloutId: string): void {
  if (draggingCalloutId.value === calloutId) return
  if (activeCalloutId.value === calloutId) {
    activeCalloutId.value = null
  }
}

function handleCardPointerDown(item: ComputedCalloutLayout, event: PointerEvent): void {
  if (event.button !== 0 || !event.isPrimary) return
  const target = event.target as HTMLElement | null
  if (target?.closest('button')) return

  const anchorRect =
    latestAnchorRects.get(item.callout.anchor_node_id) ??
    item.callout.related_node_ids
      .map((id) => latestAnchorRects.get(id))
      .find((r) => r !== undefined)
  if (!anchorRect) return

  activeDragCleanup?.()

  const calloutId = item.callout.id
  const startClientX = event.clientX
  const startClientY = event.clientY
  const origCardLeft = item.cardLeft
  const origCardTop = item.cardTop
  let didDrag = false

  const onMove = (moveEvent: PointerEvent) => {
    const moveDx = moveEvent.clientX - startClientX
    const moveDy = moveEvent.clientY - startClientY
    if (!didDrag && Math.hypot(moveDx, moveDy) < 4) return
    if (!didDrag) {
      didDrag = true
      draggingCalloutId.value = calloutId
      activeCalloutId.value = calloutId
    }
    const nextLeft = origCardLeft + moveDx
    const nextTop = origCardTop + moveDy
    setCalloutOffset(calloutId, nextLeft - anchorRect.left, nextTop - anchorRect.top)
    measureCallouts()
  }

  const cleanup = () => {
    window.removeEventListener('pointermove', onMove)
    window.removeEventListener('pointerup', onEnd)
    window.removeEventListener('pointercancel', onEnd)
    if (draggingCalloutId.value === calloutId) {
      draggingCalloutId.value = null
    }
    activeDragCleanup = null
  }

  const onEnd = () => {
    if (didDrag) {
      suppressNextClickId = calloutId
      window.setTimeout(() => {
        if (suppressNextClickId === calloutId) suppressNextClickId = null
      }, 120)
    }
    cleanup()
  }

  window.addEventListener('pointermove', onMove)
  window.addEventListener('pointerup', onEnd)
  window.addEventListener('pointercancel', onEnd)
  activeDragCleanup = cleanup
}

function handleCardClick(item: ComputedCalloutLayout): void {
  if (suppressNextClickId === item.callout.id) {
    suppressNextClickId = null
    return
  }
  focusCalloutOnCanvas(item.callout.id, [
    item.callout.anchor_node_id,
    ...item.callout.related_node_ids,
  ])
}
</script>

<template>
  <div
    v-if="visibleCallouts.length > 0"
    ref="layerRef"
    class="cm-callouts-layer"
    data-testid="concept-map-assessment-callouts"
  >
    <!-- Curved gradient Bézier connectors (matching HanddrawnFocusQuestionPrompt craft) -->
    <svg
      class="cm-callouts-svg"
      aria-hidden="true"
    >
      <defs>
        <linearGradient
          v-for="item in layouts"
          :id="`cm-callout-grad-${item.callout.id}`"
          :key="`grad-${item.callout.id}`"
          :x1="item.anchorPoint.x"
          :y1="item.anchorPoint.y"
          :x2="item.tipPoint.x"
          :y2="item.tipPoint.y"
          gradientUnits="userSpaceOnUse"
        >
          <stop
            offset="0%"
            :stop-color="item.callout.severity === 'error' ? '#fb7185' : '#fb923c'"
            stop-opacity="0.72"
          />
          <stop
            offset="55%"
            :stop-color="item.callout.severity === 'error' ? '#f43f5e' : '#f97316'"
            stop-opacity="0.94"
          />
          <stop
            offset="100%"
            :stop-color="item.callout.severity === 'error' ? '#e11d48' : '#ea580c'"
            stop-opacity="1"
          />
        </linearGradient>
      </defs>

      <g
        v-for="item in layouts"
        :key="`conn-${item.callout.id}`"
        class="cm-callouts-connector"
        :class="{
          'is-active': activeCalloutId === item.callout.id,
          'is-dimmed': isDimmed(item.callout.id),
        }"
      >
        <template v-if="item.showArrow">
          <!-- Soft ambient halo along the curved sweep -->
          <path
            :d="item.arrowPath"
            fill="none"
            :stroke="item.callout.severity === 'error' ? '#e11d48' : '#ea580c'"
            stroke-width="7.5"
            stroke-linecap="round"
            stroke-opacity="0.14"
          />
          <!-- Primary vivid solid gradient curve -->
          <path
            :d="item.arrowPath"
            fill="none"
            :stroke="`url(#cm-callout-grad-${item.callout.id})`"
            stroke-width="2.6"
            stroke-linecap="round"
          />
          <!-- Subtle luminous shimmer flowing toward the target node -->
          <path
            :d="item.arrowPath"
            fill="none"
            stroke="#ffffff"
            stroke-opacity="0.65"
            stroke-width="1.2"
            stroke-linecap="round"
            stroke-dasharray="12 72"
            class="cm-callouts-connector__shimmer"
          />
          <!-- Layered connector pin flush on the card border -->
          <circle
            :cx="item.anchorPoint.x"
            :cy="item.anchorPoint.y"
            r="7.5"
            :fill="item.callout.severity === 'error' ? '#e11d48' : '#ea580c'"
            fill-opacity="0.14"
            class="cm-callouts-connector__pulse"
          />
          <circle
            :cx="item.anchorPoint.x"
            :cy="item.anchorPoint.y"
            r="4.5"
            fill="#ffffff"
            :stroke="item.callout.severity === 'error' ? '#fda4af' : '#fdba74'"
            stroke-width="1.2"
          />
          <circle
            :cx="item.anchorPoint.x"
            :cy="item.anchorPoint.y"
            r="2.5"
            :fill="item.callout.severity === 'error' ? '#e11d48' : '#ea580c'"
          />
          <!-- Sculpted stealth dart arrowhead aligned to the curve tangent -->
          <g
            :transform="`translate(${item.tipPoint.x.toFixed(1)} ${item.tipPoint.y.toFixed(1)}) rotate(${item.tipAngleDeg.toFixed(1)})`"
          >
            <path
              d="M -10.5 -5 Q -7 0 -10.5 5 L 1.8 0 Z"
              :fill="item.callout.severity === 'error' ? '#e11d48' : '#ea580c'"
            />
          </g>
        </template>
      </g>
    </svg>

    <!-- Exterior blank-space callout cards (draggable) -->
    <div
      v-for="item in layouts"
      :key="item.callout.id"
      :ref="(el) => setCardRef(item.callout.id, el)"
      class="cm-callout-card"
      :class="[
        `is-${item.callout.severity}`,
        {
          'is-active': activeCalloutId === item.callout.id,
          'is-dragging': draggingCalloutId === item.callout.id,
          'is-dimmed': isDimmed(item.callout.id),
        },
      ]"
      :style="{
        left: `${item.cardLeft}px`,
        top: `${item.cardTop}px`,
        width: `${item.cardWidth}px`,
      }"
      @pointerdown="handleCardPointerDown(item, $event)"
      @mouseenter="handleCalloutMouseEnter(item.callout.id)"
      @mouseleave="handleCalloutMouseLeave(item.callout.id)"
      @click="handleCardClick(item)"
    >
      <div class="cm-callout-card__head">
        <GripVertical
          class="cm-callout-card__grip h-4 w-4 shrink-0"
          aria-hidden="true"
        />
        <span class="cm-callout-card__badge">
          <AlertTriangle
            v-if="item.callout.severity === 'error'"
            class="h-3.5 w-3.5 shrink-0"
          />
          <Sparkles
            v-else
            class="h-3.5 w-3.5 shrink-0"
          />
          <span>
            {{ item.callout.severity === 'error' ? copy.errorBadge : copy.warningBadge }}
          </span>
        </span>
        <span class="cm-callout-card__title">{{ item.callout.short_title }}</span>
        <button
          type="button"
          class="cm-callout-card__close"
          :aria-label="copy.dismissLabel"
          :title="copy.dismissLabel"
          @click.stop="dismissCallout(item.callout.id)"
        >
          <X class="h-4 w-4" />
        </button>
      </div>

      <p
        v-if="item.callout.problem"
        class="cm-callout-card__problem"
      >
        {{ item.callout.problem }}
      </p>

      <div class="cm-callout-card__suggestion">
        <strong>{{ copy.suggestionPrefix }}</strong>{{ item.callout.suggestion }}
      </div>
    </div>
  </div>
</template>

<style scoped>
.cm-callouts-layer {
  position: absolute;
  inset: 0;
  z-index: 38;
  pointer-events: none;
  overflow: hidden;
}

.cm-callouts-svg {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  pointer-events: none;
  overflow: visible;
}

.cm-callouts-connector {
  transition: opacity 0.18s ease;
}

.cm-callouts-connector.is-dimmed {
  opacity: 0.25;
}

.cm-callouts-connector__shimmer {
  animation: cm-callout-flow 2.8s linear infinite;
}

.cm-callouts-connector__pulse {
  animation: cm-callout-pin-breathe 2.4s ease-in-out infinite;
}

@keyframes cm-callout-flow {
  from {
    stroke-dashoffset: 84;
  }
  to {
    stroke-dashoffset: 0;
  }
}

@keyframes cm-callout-pin-breathe {
  0%,
  100% {
    opacity: 0.14;
  }
  50% {
    opacity: 0.3;
  }
}

@media (prefers-reduced-motion: reduce) {
  .cm-callouts-connector__shimmer,
  .cm-callouts-connector__pulse {
    animation: none;
  }
}

.cm-callout-card {
  position: absolute;
  pointer-events: auto;
  padding: 13px 15px 14px;
  border-radius: 14px;
  border: 2px solid #f97316;
  background: linear-gradient(155deg, rgba(255, 255, 255, 0.98) 0%, rgba(255, 247, 237, 0.96) 100%);
  backdrop-filter: blur(10px);
  box-shadow:
    0 10px 26px rgba(234, 88, 12, 0.16),
    0 2px 6px rgba(15, 23, 42, 0.06);
  display: flex;
  flex-direction: column;
  gap: 8px;
  cursor: grab;
  user-select: none;
  touch-action: none;
  transition:
    opacity 0.18s ease,
    border-color 0.18s ease,
    box-shadow 0.18s ease,
    transform 0.18s ease;
}

.cm-callout-card.is-dragging {
  cursor: grabbing;
  z-index: 48;
  transition: none;
  box-shadow:
    0 18px 38px rgba(234, 88, 12, 0.28),
    0 0 0 3px rgba(249, 115, 22, 0.28);
}

.cm-callout-card.is-error.is-dragging {
  box-shadow:
    0 18px 38px rgba(225, 29, 72, 0.3),
    0 0 0 3px rgba(225, 29, 72, 0.28);
}

.cm-callout-card__grip {
  color: #cbd5e1;
  margin-left: -4px;
  margin-right: -2px;
  transition: color 0.15s ease;
}

.cm-callout-card:hover .cm-callout-card__grip,
.cm-callout-card.is-dragging .cm-callout-card__grip {
  color: #f97316;
}

.cm-callout-card.is-error:hover .cm-callout-card__grip,
.cm-callout-card.is-error.is-dragging .cm-callout-card__grip {
  color: #e11d48;
}

.cm-callout-card.is-error {
  border-color: #e11d48;
  background: linear-gradient(155deg, rgba(255, 255, 255, 0.98) 0%, rgba(255, 241, 242, 0.96) 100%);
  box-shadow:
    0 10px 26px rgba(225, 29, 72, 0.18),
    0 2px 6px rgba(15, 23, 42, 0.06);
}

.cm-callout-card.is-warning {
  border-color: #f97316;
}

.cm-callout-card.is-active {
  z-index: 42;
  transform: translateY(-2px);
  box-shadow:
    0 14px 32px rgba(234, 88, 12, 0.24),
    0 0 0 3px rgba(249, 115, 22, 0.24);
}

.cm-callout-card.is-error.is-active {
  box-shadow:
    0 14px 32px rgba(225, 29, 72, 0.26),
    0 0 0 3px rgba(225, 29, 72, 0.24);
}

.cm-callout-card.is-dimmed {
  opacity: 0.45;
}

.cm-callout-card__head {
  display: flex;
  align-items: center;
  gap: 7px;
  min-width: 0;
}

.cm-callout-card__badge {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 2.5px 9px;
  border-radius: 999px;
  font-size: 12.5px;
  font-weight: 700;
  white-space: nowrap;
  flex-shrink: 0;
}

.cm-callout-card.is-error .cm-callout-card__badge {
  background: #e11d48;
  color: #ffffff;
}

.cm-callout-card.is-warning .cm-callout-card__badge {
  background: #ea580c;
  color: #ffffff;
}

.cm-callout-card__title {
  font-size: 15.5px;
  font-weight: 700;
  color: #0f172a;
  line-height: 1.35;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  flex: 1;
  min-width: 0;
}

.cm-callout-card__close {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 24px;
  height: 24px;
  padding: 0;
  border: none;
  border-radius: 6px;
  background: transparent;
  color: #64748b;
  cursor: pointer;
  flex-shrink: 0;
}

.cm-callout-card__close:hover {
  background: rgba(15, 23, 42, 0.08);
  color: #0f172a;
}

.cm-callout-card__problem {
  margin: 0;
  font-size: 14px;
  line-height: 1.55;
  color: #1e293b;
}

.cm-callout-card__suggestion {
  padding: 8px 10px;
  border-radius: 9px;
  font-size: 14px;
  line-height: 1.55;
  color: #9a3412;
  background: rgba(255, 237, 213, 0.72);
  border: 1px solid #fdba74;
  border-left: 3.5px solid #ea580c;
}

.cm-callout-card.is-error .cm-callout-card__suggestion {
  background: rgba(255, 228, 230, 0.72);
  border-color: #fda4af;
  border-left-color: #e11d48;
  color: #9f1239;
}
</style>
