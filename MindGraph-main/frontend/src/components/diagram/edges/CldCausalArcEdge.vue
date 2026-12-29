<script setup lang="ts">
/**
 * CldCausalArcEdge - Dedicated outward-bowed quadratic Bézier arc for Causal Loop Diagrams.
 *
 * Features:
 * - Boundary-clipped endpoints (0px clean kiss against variable boxes, never pierces text)
 * - Outward-bowed curve controlled by `data.curveOffset`, with Vensim-style draggable midpoint knob
 * - Polarity badge (`+` / `-` or Chinese `同` / `反`) positioned neatly near the arrowhead; click to flip
 * - Time delay orthogonal double-slash (`||`) at arc midpoint (t = 0.5)
 * - Hover/selected floating quick toolbar (flip +/-, toggle || delay, pick 4 delay types, delete)
 * - Kumu-style single-loop spotlight dimming/highlighting
 */
import { computed, ref } from 'vue'

import { EdgeLabelRenderer, type EdgeProps, useVueFlow } from '@vue-flow/core'

import {
  CLD_NEGATIVE_COLOR,
  CLD_POSITIVE_COLOR,
  type CldDelayType,
  DELAY_TYPE_LABELS,
  activeSpotlightLoopId,
  deleteCausalLink,
  setCausalLinkDelayType,
  toggleCausalLinkDelay,
  toggleCausalLinkPolarity,
  updateCausalLinkCurveOffset,
  useCausalLoopState,
} from '@/composables/causalLoop/useCausalLoopState'
import { useLanguage } from '@/composables/core/useLanguage'
import { useDiagramSession } from '@/composables/diagram/useDiagramSession'
import type { MindGraphEdgeData } from '@/types'

const props = defineProps<EdgeProps<MindGraphEdgeData>>()
const diagramStore = useDiagramSession()
const { currentLanguage } = useLanguage()
const { nodes: vfNodes, screenToFlowCoordinate } = useVueFlow(diagramStore.vueFlowId)
const { polarityDisplayMode } = useCausalLoopState()

const isZh = computed(() => String(currentLanguage.value || 'zh').startsWith('zh'))
const isHovered = ref(false)
const dragOffset = ref<{ x: number; y: number } | null>(null)

const polarity = computed<'+' | '-'>(() => (props.data?.polarity === '-' ? '-' : '+'))
const hasDelay = computed(() => Boolean(props.data?.hasDelay))
const delayType = computed<CldDelayType>(
  () => (props.data?.delayType as CldDelayType) || (hasDelay.value ? 'physical' : 'none')
)
const delayLabel = computed(() => String(props.data?.delayLabel || ''))
const mechanism = computed(() => String(props.data?.mechanism || ''))
const loopIds = computed<string[]>(() =>
  Array.isArray(props.data?.loopIds) ? (props.data.loopIds as string[]) : []
)

interface CldEdgeLayoutHints {
  polarityT?: number
  polaritySide?: number
  polarityDist?: number
  delayT?: number
  delaySide?: number
  delayDist?: number
  sourcePortOffset?: number
  targetPortOffset?: number
}

const cldLayout = computed<CldEdgeLayoutHints | null>(() => {
  const raw = props.data?.cldLayout
  return raw && typeof raw === 'object' ? (raw as CldEdgeLayoutHints) : null
})

const isDimmed = computed(() => {
  const active = activeSpotlightLoopId.value
  if (!active) return false
  return !loopIds.value.includes(active)
})

const isHighlighted = computed(() => {
  const active = activeSpotlightLoopId.value
  return Boolean(active && loopIds.value.includes(active))
})

const strokeColor = computed(() =>
  polarity.value === '-' ? CLD_NEGATIVE_COLOR : CLD_POSITIVE_COLOR
)

const polarityDisplayText = computed(() => {
  if (polarityDisplayMode.value === 'same_opposite') {
    if (isZh.value) return polarity.value === '+' ? '同' : '反'
    return polarity.value === '+' ? 'S' : 'O'
  }
  return polarity.value === '+' ? '+' : '−'
})

function clipSegmentToRect(
  cx: number,
  cy: number,
  w: number,
  h: number,
  targetX: number,
  targetY: number,
  pad = 4
): { x: number; y: number } {
  const dx = targetX - cx
  const dy = targetY - cy
  const hw = w / 2 + pad
  const hh = h / 2 + pad
  if (Math.abs(dx) < 1e-4 && Math.abs(dy) < 1e-4) return { x: cx, y: cy }
  const tx = Math.abs(dx) > 1e-4 ? hw / Math.abs(dx) : Infinity
  const ty = Math.abs(dy) > 1e-4 ? hh / Math.abs(dy) : Infinity
  const t = Math.min(tx, ty, 1)
  return { x: cx + dx * t, y: cy + dy * t }
}

function evalQuad(
  p0: { x: number; y: number },
  pc: { x: number; y: number },
  p1: { x: number; y: number },
  t: number
): { x: number; y: number } {
  const u = 1 - t
  return {
    x: u * u * p0.x + 2 * u * t * pc.x + t * t * p1.x,
    y: u * u * p0.y + 2 * u * t * pc.y + t * t * p1.y,
  }
}

function evalQuadTangent(
  p0: { x: number; y: number },
  pc: { x: number; y: number },
  p1: { x: number; y: number },
  t: number
): { x: number; y: number } {
  const dx = 2 * (1 - t) * (pc.x - p0.x) + 2 * t * (p1.x - pc.x)
  const dy = 2 * (1 - t) * (pc.y - p0.y) + 2 * t * (p1.y - pc.y)
  const len = Math.hypot(dx, dy) || 1
  return { x: dx / len, y: dy / len }
}

function isInsideRoundedRect(
  pt: { x: number; y: number },
  cx: number,
  cy: number,
  w: number,
  h: number,
  pad = 3,
  radius = 10
): boolean {
  const hw = w / 2 + pad
  const hh = h / 2 + pad
  const r = Math.min(radius + pad, hw, hh)
  const dx = Math.abs(pt.x - cx)
  const dy = Math.abs(pt.y - cy)
  if (dx > hw || dy > hh) return false
  const ix = Math.max(0, dx - (hw - r))
  const iy = Math.max(0, dy - (hh - r))
  return ix * ix + iy * iy <= r * r
}

function applyPortAnchorOffset(
  center: { x: number; y: number },
  w: number,
  h: number,
  other: { x: number; y: number },
  portOffset: number
): { x: number; y: number } {
  if (Math.abs(portOffset) <= 0.1) return center
  const dx = other.x - center.x
  const dy = other.y - center.y
  if (Math.abs(dx) / Math.max(1, w) >= Math.abs(dy) / Math.max(1, h)) {
    const ny = Math.max(center.y - h / 2 + 8, Math.min(center.y + h / 2 - 8, center.y + portOffset))
    return { x: center.x, y: ny }
  }
  const nx = Math.max(center.x - w / 2 + 14, Math.min(center.x + w / 2 - 14, center.x + portOffset))
  return { x: nx, y: center.y }
}

function subdivideQuad(
  p0: { x: number; y: number },
  pc: { x: number; y: number },
  p1: { x: number; y: number },
  t0: number,
  t1: number
): { p0: { x: number; y: number }; pc: { x: number; y: number }; p1: { x: number; y: number } } {
  const q0 = evalQuad(p0, pc, p1, t0)
  const q1 = evalQuad(p0, pc, p1, t1)
  const mid = evalQuad(p0, pc, p1, (t0 + t1) / 2)
  return {
    p0: q0,
    pc: {
      x: 2 * mid.x - (q0.x + q1.x) / 2,
      y: 2 * mid.y - (q0.y + q1.y) / 2,
    },
    p1: q1,
  }
}

const arcGeometry = computed(() => {
  const srcNode = vfNodes.value.find((n) => n.id === props.source)
  const tgtNode = vfNodes.value.find((n) => n.id === props.target)

  const sw = srcNode?.dimensions?.width || Number(srcNode?.data?.style?.width) || 148
  const sh = srcNode?.dimensions?.height || Number(srcNode?.data?.style?.height) || 48
  const tw = tgtNode?.dimensions?.width || Number(tgtNode?.data?.style?.width) || 148
  const th = tgtNode?.dimensions?.height || Number(tgtNode?.data?.style?.height) || 48
  const srcRadius =
    Number(srcNode?.data?.style?.borderRadius) || (srcNode?.data?.cldRole === 'core' ? 12 : 10)
  const tgtRadius =
    Number(tgtNode?.data?.style?.borderRadius) || (tgtNode?.data?.cldRole === 'core' ? 12 : 10)

  const sc = srcNode
    ? { x: srcNode.position.x + sw / 2, y: srcNode.position.y + sh / 2 }
    : { x: props.sourceX, y: props.sourceY }
  const tc = tgtNode
    ? { x: tgtNode.position.x + tw / 2, y: tgtNode.position.y + th / 2 }
    : { x: props.targetX, y: props.targetY }

  const hints = dragOffset.value ? null : cldLayout.value
  const srcPortOff = Number(hints?.sourcePortOffset ?? 0)
  const tgtPortOff = Number(hints?.targetPortOffset ?? 0)
  const p0Anchor = applyPortAnchorOffset(sc, sw, sh, tc, srcPortOff)
  const p1Anchor = applyPortAnchorOffset(tc, tw, th, sc, tgtPortOff)

  const chordMid = { x: (p0Anchor.x + p1Anchor.x) / 2, y: (p0Anchor.y + p1Anchor.y) / 2 }
  const offset = dragOffset.value ?? props.data?.curveOffset ?? { x: 0, y: 0 }

  // Full center-to-center quadratic Bézier passing smoothly through apex = chordMid + offset
  const apex = { x: chordMid.x + offset.x, y: chordMid.y + offset.y }
  const rawControl = {
    x: 2 * apex.x - chordMid.x,
    y: 2 * apex.y - chordMid.y,
  }

  // Exact de Casteljau clipping against source & target rounded boxes (guarantees curve never hooks back inside cards)
  const steps = 48
  let lastInSrc = 0
  for (let i = 0; i < steps; i++) {
    if (
      isInsideRoundedRect(
        evalQuad(p0Anchor, rawControl, p1Anchor, i / steps),
        sc.x,
        sc.y,
        sw,
        sh,
        3,
        srcRadius
      )
    ) {
      lastInSrc = i
    }
  }
  let lo = lastInSrc / steps
  let hi = Math.min(1, (lastInSrc + 1) / steps)
  for (let iter = 0; iter < 14; iter++) {
    const midT = (lo + hi) / 2
    if (
      isInsideRoundedRect(
        evalQuad(p0Anchor, rawControl, p1Anchor, midT),
        sc.x,
        sc.y,
        sw,
        sh,
        3,
        srcRadius
      )
    ) {
      lo = midT
    } else {
      hi = midT
    }
  }
  const tStart = hi

  let firstInTgt = steps
  const span = Math.max(1e-4, 1 - tStart)
  for (let j = 1; j <= steps; j++) {
    const tj = tStart + (j / steps) * span
    if (
      isInsideRoundedRect(
        evalQuad(p0Anchor, rawControl, p1Anchor, tj),
        tc.x,
        tc.y,
        tw,
        th,
        4,
        tgtRadius
      )
    ) {
      firstInTgt = j
      break
    }
  }
  lo = tStart + (Math.max(0, firstInTgt - 1) / steps) * span
  hi = tStart + (firstInTgt / steps) * span
  for (let iter = 0; iter < 14; iter++) {
    const midT = (lo + hi) / 2
    if (
      isInsideRoundedRect(
        evalQuad(p0Anchor, rawControl, p1Anchor, midT),
        tc.x,
        tc.y,
        tw,
        th,
        4,
        tgtRadius
      )
    ) {
      hi = midT
    } else {
      lo = midT
    }
  }
  const tEnd = lo

  let start: { x: number; y: number }
  let control: { x: number; y: number }
  let end: { x: number; y: number }
  if (tEnd <= tStart + 0.015) {
    start = clipSegmentToRect(sc.x, sc.y, sw, sh, tc.x, tc.y, 3)
    end = clipSegmentToRect(tc.x, tc.y, tw, th, sc.x, sc.y, 4)
    control = { x: (start.x + end.x) / 2, y: (start.y + end.y) / 2 }
  } else {
    const vis = subdivideQuad(p0Anchor, rawControl, p1Anchor, tStart, tEnd)
    start = vis.p0
    control = vis.pc
    end = vis.p1
  }

  const fullPathD = `M ${start.x.toFixed(1)} ${start.y.toFixed(1)} Q ${control.x.toFixed(1)} ${control.y.toFixed(1)} ${end.x.toFixed(1)} ${end.y.toFixed(1)}`

  // Exact tangent at the arrow tip (t = 1.0) so arrowhead aligns cleanly with curve trajectory
  const endTan = evalQuadTangent(start, control, end, 1)
  const arrowLen = 11.5
  const arrowHalfW = 5.0
  const arrowNotch = 2.2
  const baseX = end.x - endTan.x * arrowLen
  const baseY = end.y - endTan.y * arrowLen
  const notchX = end.x - endTan.x * (arrowLen - arrowNotch)
  const notchY = end.y - endTan.y * (arrowLen - arrowNotch)
  const perpX = -endTan.y
  const perpY = endTan.x
  const arrowPoints = `${end.x.toFixed(1)},${end.y.toFixed(1)} ${(baseX + perpX * arrowHalfW).toFixed(1)},${(baseY + perpY * arrowHalfW).toFixed(1)} ${notchX.toFixed(1)},${notchY.toFixed(1)} ${(baseX - perpX * arrowHalfW).toFixed(1)},${(baseY - perpY * arrowHalfW).toFixed(1)}`

  // Retract visible stroke cleanly inside the arrowhead body via de Casteljau so zero line pokes past the sharp tip
  let visLen = 0
  let prevPt = start
  for (let k = 1; k <= 12; k++) {
    const pt = evalQuad(start, control, end, k / 12)
    visLen += Math.hypot(pt.x - prevPt.x, pt.y - prevPt.y)
    prevPt = pt
  }
  const retractDist = Math.min(arrowLen - arrowNotch - 1.8, visLen * 0.45)
  let sLo = 0
  let sHi = 1
  for (let iter = 0; iter < 14; iter++) {
    const midU = (sLo + sHi) / 2
    const pt = evalQuad(start, control, end, midU)
    if (Math.hypot(end.x - pt.x, end.y - pt.y) > retractDist) {
      sLo = midU
    } else {
      sHi = midU
    }
  }
  const strokeCurve = subdivideQuad(start, control, end, 0, Math.max(0.05, sLo))
  const pathD = `M ${strokeCurve.p0.x.toFixed(1)} ${strokeCurve.p0.y.toFixed(1)} Q ${strokeCurve.pc.x.toFixed(1)} ${strokeCurve.pc.y.toFixed(1)} ${strokeCurve.p1.x.toFixed(1)} ${strokeCurve.p1.y.toFixed(1)}`

  // Midpoint (t = 0.5) for bend handle; delay mark uses collision-free delayT when available
  const midPt = evalQuad(start, control, end, 0.5)
  const delayT = typeof hints?.delayT === 'number' ? hints.delayT : 0.5
  const delayPt = evalQuad(start, control, end, delayT)
  const delayTan = evalQuadTangent(start, control, end, delayT)
  const delayPerp = { x: -delayTan.y, y: delayTan.x }

  // Delay double-slash lines orthogonal to curve at delayT
  const slashGap = 3.8
  const slashHalf = 8.5
  const s1c = { x: delayPt.x - delayTan.x * slashGap, y: delayPt.y - delayTan.y * slashGap }
  const s2c = { x: delayPt.x + delayTan.x * slashGap, y: delayPt.y + delayTan.y * slashGap }
  const delaySlash1 = {
    x1: s1c.x - delayPerp.x * slashHalf,
    y1: s1c.y - delayPerp.y * slashHalf,
    x2: s1c.x + delayPerp.x * slashHalf,
    y2: s1c.y + delayPerp.y * slashHalf,
  }
  const delaySlash2 = {
    x1: s2c.x - delayPerp.x * slashHalf,
    y1: s2c.y - delayPerp.y * slashHalf,
    x2: s2c.x + delayPerp.x * slashHalf,
    y2: s2c.y + delayPerp.y * slashHalf,
  }

  // Delay chip offset along curve outer normal (never hardcoded upward!)
  const delayOutDot = delayPerp.x * offset.x + delayPerp.y * offset.y
  const defaultDelaySide = Math.abs(delayOutDot) < 1e-3 ? 1 : delayOutDot >= 0 ? 1 : -1
  const delaySide = typeof hints?.delaySide === 'number' ? hints.delaySide : defaultDelaySide
  const delayDist = typeof hints?.delayDist === 'number' ? hints.delayDist : 22
  const delayChipPos = {
    x: delayPt.x + delaySide * delayPerp.x * delayDist,
    y: delayPt.y + delaySide * delayPerp.y * delayDist,
  }

  // Polarity badge centered near arc midpoint (using collision-free polarityT/Side/Dist when available)
  const polT = typeof hints?.polarityT === 'number' ? hints.polarityT : 0.5
  const polPt = evalQuad(start, control, end, polT)
  const polTan = evalQuadTangent(start, control, end, polT)
  const polPerp = { x: -polTan.y, y: polTan.x }
  const outDot = polPerp.x * offset.x + polPerp.y * offset.y
  const defaultPolSide = Math.abs(outDot) < 1e-3 ? 1 : outDot >= 0 ? 1 : -1
  const polSide = typeof hints?.polaritySide === 'number' ? hints.polaritySide : defaultPolSide
  const polDist = typeof hints?.polarityDist === 'number' ? hints.polarityDist : 17
  const polarityPos = {
    x: polPt.x + polSide * polPerp.x * polDist,
    y: polPt.y + polSide * polPerp.y * polDist,
  }

  return {
    pathD,
    fullPathD,
    arrowPoints,
    chordMid,
    midPt,
    polarityPos,
    delayChipPos,
    delaySlash1,
    delaySlash2,
  }
})

function handleSelectEdge(event: MouseEvent): void {
  event.stopPropagation()
  diagramStore.selectedConnectionId = props.id
  diagramStore.selectedNodes = []
}

function handleFlipPolarity(event: MouseEvent): void {
  event.stopPropagation()
  toggleCausalLinkPolarity(props.id, isZh.value)
}

function handleToggleDelay(event: MouseEvent): void {
  event.stopPropagation()
  toggleCausalLinkDelay(props.id)
}

function handleDelayTypeChange(event: Event): void {
  const val = (event.target as HTMLSelectElement).value as CldDelayType
  setCausalLinkDelayType(props.id, val)
}

function handleDelete(event: MouseEvent): void {
  event.stopPropagation()
  deleteCausalLink(props.id, isZh.value)
}

function startBendDrag(event: PointerEvent): void {
  event.stopPropagation()
  event.preventDefault()
  const chordMid = arcGeometry.value.chordMid

  const onMove = (ev: PointerEvent) => {
    const pt = screenToFlowCoordinate({ x: ev.clientX, y: ev.clientY })
    dragOffset.value = {
      x: Math.round(pt.x - chordMid.x),
      y: Math.round(pt.y - chordMid.y),
    }
  }

  const onUp = () => {
    window.removeEventListener('pointermove', onMove)
    window.removeEventListener('pointerup', onUp)
    if (dragOffset.value) {
      updateCausalLinkCurveOffset(props.id, dragOffset.value)
      dragOffset.value = null
    }
  }

  window.addEventListener('pointermove', onMove)
  window.addEventListener('pointerup', onUp)
}
</script>

<template>
  <g
    class="cld-arc-edge"
    :class="{
      'cld-arc-edge--selected': selected,
      'cld-arc-edge--dimmed': isDimmed,
      'cld-arc-edge--highlighted': isHighlighted,
    }"
    @mouseenter="isHovered = true"
    @mouseleave="isHovered = false"
    @click="handleSelectEdge"
  >
    <!-- Wide invisible hit target for easy click/hover -->
    <path
      :d="arcGeometry.fullPathD"
      fill="none"
      stroke="transparent"
      stroke-width="18"
      class="cld-arc-hit"
    />

    <!-- Soft glow when highlighted or selected -->
    <path
      v-if="selected || isHighlighted"
      :d="arcGeometry.pathD"
      fill="none"
      :stroke="strokeColor"
      stroke-width="7"
      stroke-opacity="0.18"
      stroke-linecap="round"
    />

    <!-- Primary curved causal arc -->
    <path
      :d="arcGeometry.pathD"
      fill="none"
      :stroke="strokeColor"
      :stroke-width="selected || isHighlighted ? 2.9 : 2.2"
      stroke-linecap="round"
      class="cld-arc-path"
    />

    <!-- Crisp filled arrowhead -->
    <polygon
      :points="arcGeometry.arrowPoints"
      :fill="strokeColor"
      class="cld-arc-arrow"
    />

    <!-- Time delay double-slash || perpendicular to curve at midpoint -->
    <g
      v-if="hasDelay"
      class="cld-delay-mark"
    >
      <line
        :x1="arcGeometry.delaySlash1.x1"
        :y1="arcGeometry.delaySlash1.y1"
        :x2="arcGeometry.delaySlash1.x2"
        :y2="arcGeometry.delaySlash1.y2"
        :stroke="strokeColor"
        stroke-width="2.6"
        stroke-linecap="round"
      />
      <line
        :x1="arcGeometry.delaySlash2.x1"
        :y1="arcGeometry.delaySlash2.y1"
        :x2="arcGeometry.delaySlash2.x2"
        :y2="arcGeometry.delaySlash2.y2"
        :stroke="strokeColor"
        stroke-width="2.6"
        stroke-linecap="round"
      />
    </g>
  </g>

  <EdgeLabelRenderer>
    <!-- Clickable polarity badge near arrowhead -->
    <button
      type="button"
      class="cld-polarity-badge nodrag nopan"
      :class="{
        'cld-polarity-badge--pos': polarity === '+',
        'cld-polarity-badge--neg': polarity === '-',
        'cld-polarity-badge--dimmed': isDimmed,
      }"
      :data-flow-x="arcGeometry.polarityPos.x"
      :data-flow-y="arcGeometry.polarityPos.y"
      :style="{
        transform: `translate(-50%, -50%) translate(${arcGeometry.polarityPos.x}px, ${arcGeometry.polarityPos.y}px)`,
      }"
      :title="
        isZh
          ? `${polarity === '+' ? '同向 (+)' : '反向 (-)'} — 点击切换正负极性`
          : `${polarity === '+' ? 'Same (+)' : 'Opposite (-)'} — Click to flip polarity`
      "
      @click="handleFlipPolarity"
    >
      {{ polarityDisplayText }}
    </button>

    <!-- Delay subtle caption positioned along collision-free outer normal -->
    <div
      v-if="hasDelay && (delayLabel || delayType !== 'none') && !selected"
      class="cld-delay-chip nodrag nopan"
      :class="{ 'cld-polarity-badge--dimmed': isDimmed }"
      :data-flow-x="arcGeometry.delayChipPos.x"
      :data-flow-y="arcGeometry.delayChipPos.y"
      :style="{
        transform: `translate(-50%, -50%) translate(${arcGeometry.delayChipPos.x}px, ${arcGeometry.delayChipPos.y}px)`,
      }"
      :title="mechanism || undefined"
    >
      {{ delayLabel || (isZh ? DELAY_TYPE_LABELS[delayType].zh : DELAY_TYPE_LABELS[delayType].en) }}
    </div>

    <!-- Draggable midpoint curve knob & quick editor bar when selected -->
    <div
      v-if="selected"
      class="cld-edge-controls nodrag nopan"
      :style="{
        transform: `translate(-50%, -50%) translate(${arcGeometry.midPt.x}px, ${arcGeometry.midPt.y}px)`,
      }"
    >
      <button
        type="button"
        class="cld-bend-knob"
        :title="isZh ? '拖动调整圆弧弯度' : 'Drag to adjust arc curvature'"
        @pointerdown="startBendDrag"
      />

      <div
        class="cld-edge-toolbar"
        @click.stop
      >
        <button
          type="button"
          class="cld-tb-btn"
          :class="polarity === '+' ? 'cld-tb-btn--pos' : 'cld-tb-btn--neg'"
          @click="handleFlipPolarity"
        >
          {{ polarity === '+' ? '+ 同向' : '− 反向' }}
        </button>
        <button
          type="button"
          class="cld-tb-btn"
          :class="{ 'cld-tb-btn--active': hasDelay }"
          @click="handleToggleDelay"
        >
          || {{ isZh ? '延迟' : 'Delay' }}
        </button>
        <select
          v-if="hasDelay"
          :value="delayType"
          class="cld-tb-select"
          @change="handleDelayTypeChange"
        >
          <option value="physical">{{ isZh ? '物理滞延' : 'Physical' }}</option>
          <option value="transactional">{{ isZh ? '流程滞延' : 'Transactional' }}</option>
          <option value="informational">{{ isZh ? '信息滞延' : 'Informational' }}</option>
          <option value="perceptual">{{ isZh ? '感知滞延' : 'Perceptual' }}</option>
        </select>
        <button
          type="button"
          class="cld-tb-btn cld-tb-btn--danger"
          :title="isZh ? '删除因果链' : 'Delete causal link'"
          @click="handleDelete"
        >
          ✕
        </button>
      </div>

      <div
        v-if="mechanism"
        class="cld-edge-mechanism"
      >
        {{ mechanism }}
      </div>
    </div>

    <!-- Hover mechanism tooltip when not selected -->
    <div
      v-else-if="isHovered && mechanism && !isDimmed"
      class="cld-hover-tooltip nodrag nopan"
      :style="{
        transform: `translate(-50%, calc(-100% - 14px)) translate(${arcGeometry.midPt.x}px, ${arcGeometry.midPt.y}px)`,
      }"
    >
      <span
        class="cld-hover-pol"
        :class="polarity === '+' ? 'is-pos' : 'is-neg'"
      >
        {{ polarity === '+' ? '+' : '−' }}
      </span>
      <span>{{ mechanism }}</span>
    </div>
  </EdgeLabelRenderer>
</template>

<style scoped>
.cld-arc-edge {
  transition: opacity 0.2s ease;
}

.cld-arc-edge--dimmed {
  opacity: 0.16;
}

.cld-arc-hit {
  cursor: pointer;
}

.cld-polarity-badge {
  position: absolute;
  top: 0;
  left: 0;
  pointer-events: all;
  width: 22px;
  height: 22px;
  border-radius: 999px;
  border: 1.5px solid #ffffff;
  font-size: 13px;
  font-weight: 800;
  line-height: 1;
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  box-shadow: 0 2px 6px rgba(15, 23, 42, 0.16);
  transition:
    transform 0.14s ease,
    opacity 0.2s ease;
  z-index: 4;
}

.cld-polarity-badge:hover {
  transform: translate(-50%, -50%) scale(1.18);
}

.cld-polarity-badge--pos {
  background: #3b5bdb;
  color: #ffffff;
}

.cld-polarity-badge--neg {
  background: #e11d48;
  color: #ffffff;
}

.cld-polarity-badge--dimmed {
  opacity: 0.16;
}

.cld-delay-chip {
  position: absolute;
  top: 0;
  left: 0;
  pointer-events: none;
  padding: 1px 7px;
  font-size: 11px;
  font-weight: 600;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.92);
  color: #475569;
  border: 1px solid rgba(100, 116, 139, 0.24);
  white-space: nowrap;
  z-index: 3;
}

.cld-edge-controls {
  position: absolute;
  top: 0;
  left: 0;
  pointer-events: all;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
  z-index: 20;
}

.cld-bend-knob {
  width: 14px;
  height: 14px;
  border-radius: 999px;
  border: 2px solid #0d9488;
  background: #ffffff;
  cursor: grab;
  box-shadow: 0 2px 6px rgba(13, 148, 136, 0.35);
}

.cld-bend-knob:active {
  cursor: grabbing;
  background: #0d9488;
}

.cld-edge-toolbar {
  display: flex;
  align-items: center;
  gap: 4px;
  padding: 4px 6px;
  border-radius: 10px;
  background: rgba(255, 255, 255, 0.96);
  border: 1px solid rgba(15, 23, 42, 0.12);
  box-shadow: 0 8px 24px rgba(15, 23, 42, 0.14);
  white-space: nowrap;
}

.cld-tb-btn {
  padding: 3px 8px;
  border-radius: 6px;
  border: 1px solid #e2e8f0;
  background: #f8fafc;
  color: #334155;
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
}

.cld-tb-btn--pos {
  background: #eef2ff;
  border-color: #c7d2fe;
  color: #3b5bdb;
}

.cld-tb-btn--neg {
  background: #fff1f2;
  border-color: #fecdd3;
  color: #e11d48;
}

.cld-tb-btn--active {
  background: #ccfbf1;
  border-color: #5eead4;
  color: #0f766e;
}

.cld-tb-btn--danger {
  color: #dc2626;
}

.cld-tb-select {
  font-size: 12px;
  padding: 2px 6px;
  border-radius: 6px;
  border: 1px solid #cbd5e1;
  background: #ffffff;
  color: #334155;
}

.cld-edge-mechanism,
.cld-hover-tooltip {
  max-width: 260px;
  padding: 6px 10px;
  border-radius: 8px;
  background: rgba(15, 23, 42, 0.92);
  color: #f8fafc;
  font-size: 12px;
  line-height: 1.45;
  box-shadow: 0 6px 18px rgba(15, 23, 42, 0.22);
}

.cld-hover-tooltip {
  position: absolute;
  top: 0;
  left: 0;
  pointer-events: none;
  display: flex;
  align-items: flex-start;
  gap: 6px;
  z-index: 15;
}

.cld-hover-pol {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 18px;
  height: 18px;
  border-radius: 999px;
  font-weight: 800;
  font-size: 12px;
  flex-shrink: 0;
}

.cld-hover-pol.is-pos {
  background: #3b5bdb;
  color: #ffffff;
}

.cld-hover-pol.is-neg {
  background: #e11d48;
  color: #ffffff;
}
</style>
