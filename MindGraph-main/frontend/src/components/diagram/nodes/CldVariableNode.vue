<script setup lang="ts">
/**
 * CldVariableNode - Dedicated variable node for Causal Loop Diagrams.
 *
 * Supports:
 * - Dual appearance presets: Kumu-style rounded cards (default) vs Vensim academic borderless text
 * - Role styling: core hub, endogenous loop variable, exogenous policy/external lever (dashed)
 * - Double-click inline text editing
 * - Drag-from-port link creation directly onto any other variable node
 * - Kumu-style single-loop spotlight dimming/glowing
 */
import { computed, nextTick, ref } from 'vue'

import { Handle, Position, useVueFlow } from '@vue-flow/core'

import {
  type CldVariableRole,
  activeSpotlightLoopId,
  createCausalLink,
  cycleCausalVariableRole,
  useCausalLoopState,
} from '@/composables/causalLoop/useCausalLoopState'
import { useLanguage } from '@/composables/core/useLanguage'
import { useDiagramSession } from '@/composables/diagram/useDiagramSession'
import type { MindGraphNodeProps } from '@/types'

const props = defineProps<MindGraphNodeProps>()
const diagramStore = useDiagramSession()
const { currentLanguage } = useLanguage()
const { screenToFlowCoordinate, nodes: vfNodes } = useVueFlow(diagramStore.vueFlowId)
const { nodeStylePreset, dragLinkState } = useCausalLoopState()

const isZh = computed(() => String(currentLanguage.value || 'zh').startsWith('zh'))
const isEditing = ref(false)
const editValue = ref('')
const inputRef = ref<HTMLInputElement | null>(null)
const isHovered = ref(false)

const role = computed<CldVariableRole>(() => {
  const r = props.data?.cldRole
  if (r === 'core' || r === 'exogenous' || r === 'endogenous') return r
  return 'endogenous'
})

const loopIds = computed<string[]>(() =>
  Array.isArray(props.data?.loopIds) ? (props.data.loopIds as string[]) : []
)

const isUserSpecified = computed(() => Boolean(props.data?.userSpecified))
const isBorderless = computed(() => nodeStylePreset.value === 'vensim_borderless')

const isSpotlightDimmed = computed(() => {
  const active = activeSpotlightLoopId.value
  if (!active) return false
  return !loopIds.value.includes(active)
})

const isSpotlightHighlighted = computed(() => {
  const active = activeSpotlightLoopId.value
  return Boolean(active && loopIds.value.includes(active))
})

const isDropTarget = computed(() => dragLinkState.value?.targetNodeId === props.id)

const roleLabel = computed(() => {
  if (role.value === 'core') return isZh.value ? '核心' : 'Core'
  if (role.value === 'exogenous') return isZh.value ? '外生' : 'Exog'
  return isZh.value ? '环内' : 'Loop'
})

const cardStyle = computed<Record<string, string | undefined>>(() => {
  if (isBorderless.value) {
    return {
      backgroundColor: isDropTarget.value ? 'rgba(13, 148, 136, 0.12)' : 'transparent',
      borderColor: props.selected ? '#0D9488' : isDropTarget.value ? '#0D9488' : 'transparent',
      borderWidth: props.selected || isDropTarget.value ? '1.5px' : '1px',
      borderStyle: props.selected ? 'dashed' : 'solid',
      borderRadius: '6px',
      color: role.value === 'core' ? '#0f172a' : '#1e293b',
      fontSize: role.value === 'core' ? '16px' : '14.5px',
      fontWeight: role.value === 'core' ? '700' : '600',
      boxShadow: 'none',
    }
  }
  const s = props.data?.style || {}
  const bg =
    s.backgroundColor ||
    (role.value === 'core' ? '#e6f4f1' : role.value === 'exogenous' ? '#fffbeb' : '#f8fafc')
  const border =
    s.borderColor ||
    (role.value === 'core' ? '#0D9488' : role.value === 'exogenous' ? '#d97706' : '#4A72D4')
  const textColor =
    s.textColor ||
    (role.value === 'core' ? '#115e59' : role.value === 'exogenous' ? '#92400e' : '#1e293b')
  return {
    backgroundColor: bg,
    borderColor: isDropTarget.value ? '#0D9488' : border,
    borderWidth: `${s.borderWidth ?? (role.value === 'core' ? 2.4 : 1.8)}px`,
    borderStyle: s.borderStyle ?? (role.value === 'exogenous' ? 'dashed' : 'solid'),
    borderRadius: `${s.borderRadius ?? (role.value === 'core' ? 12 : 10)}px`,
    color: textColor,
    fontSize: `${s.fontSize ?? (role.value === 'core' ? 15.5 : 14)}px`,
    fontWeight: s.fontWeight ?? (role.value === 'exogenous' ? '500' : '600'),
  }
})

async function startEditing(event: MouseEvent): Promise<void> {
  event.stopPropagation()
  editValue.value = props.data?.label || ''
  isEditing.value = true
  await nextTick()
  inputRef.value?.focus()
  inputRef.value?.select()
}

function commitEdit(): void {
  if (!isEditing.value) return
  isEditing.value = false
  const trimmed = editValue.value.trim()
  if (trimmed && trimmed !== props.data?.label) {
    diagramStore.updateNode(props.id, { text: trimmed })
  }
}

function cancelEdit(): void {
  isEditing.value = false
}

function handleCycleRole(event: MouseEvent): void {
  event.stopPropagation()
  cycleCausalVariableRole(props.id)
}

function findVariableHit(flowPt: { x: number; y: number }): string | null {
  for (const node of vfNodes.value) {
    if (node.id === props.id) continue
    if (node.type !== 'cld_variable') continue
    const w = node.dimensions?.width || Number(node.data?.style?.width) || 148
    const h = node.dimensions?.height || Number(node.data?.style?.height) || 48
    const pad = 12
    if (
      flowPt.x >= node.position.x - pad &&
      flowPt.x <= node.position.x + w + pad &&
      flowPt.y >= node.position.y - pad &&
      flowPt.y <= node.position.y + h + pad
    ) {
      return node.id
    }
  }
  return null
}

function startLinkDrag(event: PointerEvent): void {
  event.stopPropagation()
  event.preventDefault()

  const selfNode = vfNodes.value.find((n) => n.id === props.id)
  const sw = selfNode?.dimensions?.width || Number(props.data?.style?.width) || 148
  const sh = selfNode?.dimensions?.height || Number(props.data?.style?.height) || 48
  const startX = (selfNode?.position.x ?? 0) + sw / 2
  const startY = (selfNode?.position.y ?? 0) + sh / 2
  const curFlow = screenToFlowCoordinate({ x: event.clientX, y: event.clientY })

  dragLinkState.value = {
    sourceNodeId: props.id,
    startX,
    startY,
    cursorX: curFlow.x,
    cursorY: curFlow.y,
    targetNodeId: null,
  }

  const onMove = (ev: PointerEvent) => {
    const pt = screenToFlowCoordinate({ x: ev.clientX, y: ev.clientY })
    const targetId = findVariableHit(pt)
    if (dragLinkState.value) {
      dragLinkState.value = {
        ...dragLinkState.value,
        cursorX: pt.x,
        cursorY: pt.y,
        targetNodeId: targetId,
      }
    }
  }

  const onUp = (ev: PointerEvent) => {
    window.removeEventListener('pointermove', onMove)
    window.removeEventListener('pointerup', onUp)
    const pt = screenToFlowCoordinate({ x: ev.clientX, y: ev.clientY })
    const targetId = findVariableHit(pt)
    dragLinkState.value = null
    if (targetId && targetId !== props.id) {
      const polarity: '+' | '-' = ev.altKey || ev.shiftKey ? '-' : '+'
      createCausalLink(props.id, targetId, polarity, isZh.value)
    }
  }

  window.addEventListener('pointermove', onMove)
  window.addEventListener('pointerup', onUp)
}
</script>

<template>
  <div
    class="cld-variable-node"
    :class="{
      'cld-variable-node--selected': selected,
      'cld-variable-node--borderless': isBorderless,
      'cld-variable-node--dimmed': isSpotlightDimmed,
      'cld-variable-node--highlighted': isSpotlightHighlighted,
      'cld-variable-node--drop-target': isDropTarget,
      'cld-variable-node--user-specified': isUserSpecified,
    }"
    :style="cardStyle"
    @mouseenter="isHovered = true"
    @mouseleave="isHovered = false"
    @dblclick="startEditing"
  >
    <!-- Hidden Vue Flow center handles so Vue Flow edge bounding stays valid -->
    <Handle id="top" type="target" :position="Position.Top" class="cld-hidden-handle" />
    <Handle id="bottom" type="source" :position="Position.Bottom" class="cld-hidden-handle" />
    <Handle id="left" type="target" :position="Position.Left" class="cld-hidden-handle" />
    <Handle id="right" type="source" :position="Position.Right" class="cld-hidden-handle" />

    <!-- Role pill on selected/hover (skip in borderless unless selected) -->
    <button
      v-if="(selected || isHovered) && (!isBorderless || selected) && !isEditing"
      type="button"
      class="cld-role-chip nodrag nopan"
      :title="isZh ? '点击切换角色：环内 / 核心 / 外生' : 'Click to cycle role'"
      @click="handleCycleRole"
    >
      {{ roleLabel }}
    </button>

    <!-- Label or inline input -->
    <div v-if="!isEditing" class="cld-variable-label">
      {{ data?.label }}
    </div>
    <input
      v-else
      ref="inputRef"
      v-model="editValue"
      class="cld-variable-input nodrag nopan"
      @blur="commitEdit"
      @keydown.enter.prevent="commitEdit"
      @keydown.escape.prevent="cancelEdit"
    />

    <!-- Drag-to-connect port (bottom-right) -->
    <button
      v-if="(selected || isHovered) && !isEditing"
      type="button"
      class="cld-connect-port nodrag nopan"
      :title="isZh ? '拖拽连线到另一变量（按住 Shift 创建反向 - 边）' : 'Drag to connect (hold Shift for - link)'"
      @pointerdown="startLinkDrag"
    >
      ↗
    </button>
  </div>
</template>

<style scoped>
.cld-variable-node {
  position: relative;
  min-width: 108px;
  max-width: 236px;
  min-height: 44px;
  padding: 9px 16px;
  display: flex;
  align-items: center;
  justify-content: center;
  text-align: center;
  line-height: 1.32;
  cursor: grab;
  transition:
    opacity 0.2s ease,
    box-shadow 0.2s ease,
    transform 0.16s ease,
    border-color 0.2s ease,
    background-color 0.2s ease;
  box-shadow: 0 3px 10px rgba(15, 23, 42, 0.06);
  user-select: none;
}

.cld-variable-node:active {
  cursor: grabbing;
}

.cld-variable-node--selected {
  box-shadow: 0 0 0 3px rgba(13, 148, 136, 0.24), 0 6px 16px rgba(15, 23, 42, 0.1);
}

.cld-variable-node--highlighted {
  box-shadow: 0 0 0 3px rgba(59, 91, 219, 0.22), 0 8px 20px rgba(59, 91, 219, 0.14);
  transform: scale(1.03);
}

.cld-variable-node--dimmed {
  opacity: 0.2;
}

.cld-variable-node--drop-target {
  box-shadow: 0 0 0 4px rgba(13, 148, 136, 0.35);
  transform: scale(1.05);
}

.cld-variable-node--user-specified::after {
  content: '';
  position: absolute;
  inset: -3px;
  border-radius: inherit;
  border: 1.5px solid rgba(245, 158, 11, 0.55);
  pointer-events: none;
}

.cld-variable-label {
  word-break: break-word;
  white-space: pre-wrap;
}

.cld-variable-input {
  width: 100%;
  min-width: 90px;
  border: 1.5px solid #0d9488;
  border-radius: 6px;
  padding: 2px 6px;
  font: inherit;
  color: #0f172a;
  background: #ffffff;
  text-align: center;
  outline: none;
}

.cld-hidden-handle {
  opacity: 0 !important;
  pointer-events: none !important;
  width: 6px !important;
  height: 6px !important;
}

.cld-role-chip {
  position: absolute;
  top: -11px;
  left: 8px;
  padding: 1px 6px;
  font-size: 10px;
  font-weight: 600;
  line-height: 1.4;
  border-radius: 999px;
  border: 1px solid rgba(15, 23, 42, 0.14);
  background: #ffffff;
  color: #475569;
  cursor: pointer;
  box-shadow: 0 1px 4px rgba(15, 23, 42, 0.08);
  z-index: 5;
}

.cld-role-chip:hover {
  border-color: #0d9488;
  color: #0f766e;
}

.cld-connect-port {
  position: absolute;
  right: -10px;
  bottom: -10px;
  width: 22px;
  height: 22px;
  border-radius: 999px;
  border: 1.5px solid #ffffff;
  background: #0d9488;
  color: #ffffff;
  font-size: 12px;
  font-weight: 700;
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: crosshair;
  box-shadow: 0 2px 6px rgba(13, 148, 136, 0.4);
  z-index: 6;
  transition: transform 0.14s ease, background-color 0.14s ease;
}

.cld-connect-port:hover {
  transform: scale(1.14);
  background: #0f766e;
}
</style>
