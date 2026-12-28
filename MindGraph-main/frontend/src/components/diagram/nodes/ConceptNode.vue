<script setup lang="ts">
/**
 * ConceptNode - Concept map node with CmapTools-style link icon on selection
 * Used for both topic and concept nodes in concept_map diagrams
 * Supports inline text editing on double-click
 */
import { computed, onUnmounted, ref } from 'vue'

import { Handle, Position } from '@vue-flow/core'

import { ElIcon } from 'element-plus'

import { Menu } from '@element-plus/icons-vue'

import { eventBus } from '@/composables/core/useEventBus'
import { useTheme } from '@/composables/core/useTheme'
import { useDiagramNodeTextReadonly } from '@/composables/diagram/useDiagramNodeTextReadonly'
import { useDiagramSession } from '@/composables/diagram/useDiagramSession'
import { useNodeDimensions } from '@/composables/editor/useNodeDimensions'
import { useLearningSheetBlankFrame } from '@/composables/mindMap/useLearningSheetBlankFrame'
import { useConceptMapAssessment } from '@/composables/novakConceptMap/useConceptMapAssessment'
import { useNovakConceptMapStreamReveal } from '@/composables/novakConceptMap/useNovakConceptMapStreamReveal'
import { diagramPaintFontFamily } from '@/fonts/diagramCanvasFonts'
import { getConceptMapFocusQuestionEditableSplit } from '@/stores/diagram/diagramDefaultLabels'
import { useUIStore } from '@/stores/ui'
import type { MindGraphNodeProps } from '@/types'
import { getBorderStyleProps } from '@/utils/borderStyleUtils'
import { getTopicRootConceptTargetId } from '@/utils/conceptMapTopicRootEdge'
import { DIAGRAM_NODE_FONT_STACK } from '@/utils/diagramNodeFontStack'
import { applyNodeShapeToStyle, nodeShapeBorderRadius } from '@/utils/nodeShapeStyle'
import { solidThemeNodePaint } from '@/utils/thinkingMapNodePaint'

import InlineEditableText from './InlineEditableText.vue'

const props = defineProps<MindGraphNodeProps>()

const conceptNodeRef = ref<HTMLElement | null>(null)
useNodeDimensions(conceptNodeRef, props.id)

const diagramStore = useDiagramSession()
const blankFrame = useLearningSheetBlankFrame(
  () => props.id,
  () => props.data
)
const uiStore = useUIStore()
const streamReveal = useNovakConceptMapStreamReveal()
const conceptMapAssessment = useConceptMapAssessment()
const isTextReadonly = useDiagramNodeTextReadonly(() => props.data.hidden === true)

const { getNodeStyle } = useTheme({
  diagramType: computed(() => props.data.diagramType),
})

const novakRole = computed(() => {
  const role = (props.data as { novakRole?: unknown }).novakRole
  return typeof role === 'string' ? role : undefined
})

const isTopic = computed(() => props.data.nodeType === 'topic')
const isConceptMapFocusTopic = computed(
  () =>
    props.data.diagramType === 'concept_map' &&
    (novakRole.value === 'focus_question' || (isTopic.value && novakRole.value !== 'root'))
)

const isCoCreatedUserTerm = computed(() => {
  if (props.data.diagramType !== 'concept_map' || isConceptMapFocusTopic.value) return false
  if (props.data.hidden === true) return false
  return Boolean((props.data as { coCreatedUserTerm?: unknown }).coCreatedUserTerm)
})

const assessmentSeverity = computed(() => {
  if (
    props.data.diagramType !== 'concept_map' ||
    isConceptMapFocusTopic.value ||
    props.data.hidden === true
  ) {
    return null
  }
  return conceptMapAssessment.getNodeAssessmentSeverity(props.id)
})

const assessmentSpotlight = computed(
  () =>
    assessmentSeverity.value !== null && conceptMapAssessment.isNodeActivelySpotlighted(props.id)
)

const isStreamRevealActive = computed(
  () => props.data.diagramType === 'concept_map' && streamReveal.isRevealing.value
)
const isStreamRevealHidden = computed(
  () => props.data.diagramType === 'concept_map' && streamReveal.isNodeHidden(props.id)
)
const isStreamFocusThinking = computed(
  () => props.data.diagramType === 'concept_map' && streamReveal.isFocusThinking(props.id)
)

const coCreatedTooltip = computed<string | undefined>(() => {
  if (!isCoCreatedUserTerm.value) return undefined
  const extra = props.data as {
    coCreatedOriginalTerm?: unknown
    coCreatedAdjusted?: unknown
    coCreatedAdjustmentReason?: unknown
  }
  const orig =
    typeof extra.coCreatedOriginalTerm === 'string' && extra.coCreatedOriginalTerm.trim()
      ? extra.coCreatedOriginalTerm.trim()
      : (props.data.label ?? '')
  const adjusted = Boolean(extra.coCreatedAdjusted)
  const reason =
    typeof extra.coCreatedAdjustmentReason === 'string'
      ? extra.coCreatedAdjustmentReason.trim()
      : ''
  const isZh = String(uiStore.language || 'zh').startsWith('zh')
  if (adjusted) {
    return isZh
      ? `人机协作必含词（由「${orig}」微调${reason ? `：${reason}` : ''}）`
      : `Co-created term (refined from "${orig}"${reason ? `: ${reason}` : ''})`
  }
  return isZh ? `人机协作必含词：${orig}` : `Co-created term: ${orig}`
})
/** Topic→根概念连线目标节点：Tab 触发生成根概念（与焦点问题 Tab 分流） */
const isConceptMapRootConceptNode = computed(() => {
  if (props.data.diagramType !== 'concept_map' || isTopic.value || novakRole.value === 'root') {
    return false
  }
  return getTopicRootConceptTargetId(diagramStore.data?.connections) === props.id
})
const conceptMapSyncBaselineOnTab = computed(
  () => isConceptMapFocusTopic.value || isConceptMapRootConceptNode.value
)
const defaultStyle = computed(() => getNodeStyle(isTopic.value ? 'topic' : 'branch'))

const resolvedBorderRadius = computed(() => {
  const shape = props.data.style?.nodeShape
  if (shape && shape !== 'rounded') {
    return nodeShapeBorderRadius(shape, false)
  }
  if (props.data.style?.borderRadius !== undefined) {
    return `${props.data.style.borderRadius}px`
  }
  return '10px'
})

const isPillShape = computed(() => resolvedBorderRadius.value === '9999px')

const focusQuestionEditableSplit = computed(() => {
  if (!isConceptMapFocusTopic.value) return null
  const label = props.data.label ?? ''
  const data = diagramStore.data as {
    languages?: { primary?: string }
    novak_meta?: { language?: string }
  } | null
  const contentLangHint = data?.novak_meta?.language ?? data?.languages?.primary ?? null
  return getConceptMapFocusQuestionEditableSplit(label, uiStore.language, contentLangHint)
})

/** Wide caps so Markdown/KaTeX can size the pill to real content (still bounded for canvas) */
const conceptMapInlineMaxWidth = computed(() =>
  isTopic.value ? 'min(590px, 94vw)' : 'min(480px, 92vw)'
)

const themeFallback = computed(() =>
  solidThemeNodePaint(diagramStore.data?._mindmap_theme, isTopic.value)
)

const nodeStyle = computed(() => {
  const painted = themeFallback.value
  const s = props.data.style
  const borderColor =
    s?.borderColor ||
    painted?.borderColor ||
    defaultStyle.value.borderColor ||
    (isTopic.value ? '#3B5BDB' : '#4A72D4')
  const borderWidth = s?.borderWidth ?? defaultStyle.value.borderWidth ?? (isTopic.value ? 1.5 : 2)
  const borderStyle = s?.borderStyle || 'solid'
  const backgroundColor =
    s?.backgroundColor ||
    painted?.backgroundColor ||
    defaultStyle.value.backgroundColor ||
    (isTopic.value ? '#3B5BDB' : '#e9eefa')
  const borderProps =
    borderWidth > 0
      ? getBorderStyleProps(borderColor, borderWidth, borderStyle, {
          backgroundColor,
        })
      : { borderWidth: '0px', borderStyle: 'none', borderColor: 'transparent' }

  const baseStyle = {
    backgroundColor,
    ...(isCoCreatedUserTerm.value
      ? {
          backgroundImage:
            'linear-gradient(135deg, rgba(254, 243, 199, 0.84) 0%, rgba(255, 251, 235, 0.62) 100%)',
        }
      : {}),
    color:
      s?.textColor ||
      painted?.textColor ||
      defaultStyle.value.textColor ||
      (isTopic.value ? '#ffffff' : '#2a3d66'),
    fontFamily: diagramPaintFontFamily(s?.fontFamily, DIAGRAM_NODE_FONT_STACK),
    fontSize: `${s?.fontSize ?? defaultStyle.value.fontSize ?? (isTopic.value ? 18 : 16)}px`,
    fontWeight:
      s?.fontWeight || defaultStyle.value.fontWeight || (isTopic.value ? 'bold' : 'normal'),
    fontStyle: s?.fontStyle || 'normal',
    textDecoration: s?.textDecoration || 'none',
    ...(s?.width != null ? { width: `${s.width}px` } : {}),
    ...(s?.minWidth != null ? { minWidth: `${s.minWidth}px` } : {}),
    ...borderProps,
    borderRadius: resolvedBorderRadius.value,
    boxShadow:
      assessmentSeverity.value === 'error'
        ? assessmentSpotlight.value
          ? '0 0 0 4px rgba(225, 29, 72, 0.36), 0 6px 18px rgba(225, 29, 72, 0.22)'
          : '0 0 0 2.5px rgba(225, 29, 72, 0.28), 0 3px 10px rgba(225, 29, 72, 0.14)'
        : assessmentSeverity.value === 'warning'
          ? assessmentSpotlight.value
            ? '0 0 0 4.5px rgba(234, 88, 12, 0.36), 0 6px 20px rgba(234, 88, 12, 0.24)'
            : '0 0 0 3px rgba(234, 88, 12, 0.3), 0 3px 12px rgba(234, 88, 12, 0.16)'
          : isCoCreatedUserTerm.value
            ? '0 0 0 2.5px rgba(245, 158, 11, 0.34), 0 2px 8px rgba(217, 119, 6, 0.14)'
            : borderWidth > 0
              ? '0 2px 6px rgba(0, 0, 0, 0.08)'
              : 'none',
  }

  if (s?.nodeShape === 'underline') {
    return applyNodeShapeToStyle(baseStyle, 'underline', borderColor, false)
  }
  return baseStyle
})

const isEditing = ref(false)

function handleTextSave(newText: string, textSecondary?: string) {
  isEditing.value = false
  eventBus.emit('node:text_updated', {
    nodeId: props.id,
    text: newText,
    ...(textSecondary !== undefined ? { textSecondary } : {}),
  })
}

function handleEditCancel() {
  isEditing.value = false
}

/**
 * Link handle: pointer-driven only (one path for mouse/touch/pen). Capture + stop so Vue Flow
 * drags the node from the body, not from the hamburger. See `concept_map:link_handle_pointer_start`.
 */
function onConceptLinkHandlePointerDown(e: PointerEvent) {
  if (e.button !== 0) {
    return
  }
  if (!e.isPrimary) {
    return
  }
  e.preventDefault()
  e.stopPropagation()
  eventBus.emit('concept_map:link_handle_pointer_start', {
    pointerId: e.pointerId,
    clientX: e.clientX,
    clientY: e.clientY,
    ctrlKey: e.ctrlKey,
    sourceId: props.id,
  })
}

/** Menu/link handle only for ordinary concepts — topic/root use Tab for other flows. */
const showConceptLinkMenuIcon = computed(
  () =>
    Boolean(props.selected) &&
    !isEditing.value &&
    !isConceptMapFocusTopic.value &&
    !isConceptMapRootConceptNode.value
)

const unsubEditorClosed = eventBus.on('node_editor:closed', (payload: { nodeId?: string }) => {
  if (payload.nodeId !== props.id) return
  isEditing.value = false
})

const unsubInlineRecommendationApplied = eventBus.on(
  'inline_recommendation:applied',
  (payload: { nodeId?: string }) => {
    if (payload.nodeId !== props.id) return
    isEditing.value = false
  }
)

onUnmounted(() => {
  unsubEditorClosed()
  unsubInlineRecommendationApplied()
})
</script>

<template>
  <div
    class="concept-node-wrapper relative"
    :class="{
      'concept-node-wrapper--stream-active': isStreamRevealActive,
      'concept-node-wrapper--stream-hidden': isStreamRevealHidden,
      'concept-node-wrapper--stream-thinking': isStreamFocusThinking,
    }"
    :style="{ borderRadius: resolvedBorderRadius }"
  >
    <!-- Link handle: pointer only, nodrag; node body below stays draggable. -->
    <div
      v-show="showConceptLinkMenuIcon"
      class="concept-link-icon concept-link-handle absolute nodrag"
      data-mg-concept-link-handle
      @pointerdown.capture="onConceptLinkHandlePointerDown"
    >
      <ElIcon
        :size="20"
        class="text-blue-500 concept-link-icon-inner"
        :data-node-id="id"
      >
        <Menu />
      </ElIcon>
    </div>

    <div
      ref="conceptNodeRef"
      class="concept-node flex items-center justify-center px-4 py-2 cursor-grab select-none border-solid"
      :class="{
        'concept-topic': isTopic && isConceptMapFocusTopic,
        'concept-node-pill': isPillShape,
        'concept-node--co-created': isCoCreatedUserTerm,
        'concept-node--assess-error': assessmentSeverity === 'error',
        'concept-node--assess-warning': assessmentSeverity === 'warning',
        'concept-node--assess-spotlight': assessmentSpotlight,
      }"
      :title="coCreatedTooltip"
      :style="[nodeStyle, blankFrame]"
    >
      <!-- Primary handles: centered on each side -->
      <Handle
        id="source-left"
        type="source"
        :position="Position.Left"
      />
      <Handle
        id="target-left"
        type="target"
        :position="Position.Left"
      />
      <Handle
        id="source-right"
        type="source"
        :position="Position.Right"
      />
      <Handle
        id="target-right"
        type="target"
        :position="Position.Right"
      />
      <Handle
        id="source-top"
        type="source"
        :position="Position.Top"
      />
      <Handle
        id="target-top"
        type="target"
        :position="Position.Top"
      />
      <Handle
        id="source-bottom"
        type="source"
        :position="Position.Bottom"
      />
      <Handle
        id="target-bottom"
        type="target"
        :position="Position.Bottom"
      />
      <!-- Split handles: offset from center so converging arrows separate cleanly -->
      <!-- -2 handles: offset toward start (up for L/R, left for T/B) -->
      <Handle
        id="source-left-2"
        type="source"
        :position="Position.Left"
        :style="{ top: 'calc(50% - 9px)' }"
      />
      <Handle
        id="target-left-2"
        type="target"
        :position="Position.Left"
        :style="{ top: 'calc(50% - 9px)' }"
      />
      <Handle
        id="source-right-2"
        type="source"
        :position="Position.Right"
        :style="{ top: 'calc(50% - 9px)' }"
      />
      <Handle
        id="target-right-2"
        type="target"
        :position="Position.Right"
        :style="{ top: 'calc(50% - 9px)' }"
      />
      <Handle
        id="source-top-2"
        type="source"
        :position="Position.Top"
        :style="{ left: 'calc(50% - 14px)' }"
      />
      <Handle
        id="target-top-2"
        type="target"
        :position="Position.Top"
        :style="{ left: 'calc(50% - 14px)' }"
      />
      <Handle
        id="source-bottom-2"
        type="source"
        :position="Position.Bottom"
        :style="{ left: 'calc(50% - 14px)' }"
      />
      <Handle
        id="target-bottom-2"
        type="target"
        :position="Position.Bottom"
        :style="{ left: 'calc(50% - 14px)' }"
      />
      <!-- -3 handles: offset toward end (down for L/R, right for T/B) -->
      <Handle
        id="source-left-3"
        type="source"
        :position="Position.Left"
        :style="{ top: 'calc(50% + 9px)' }"
      />
      <Handle
        id="target-left-3"
        type="target"
        :position="Position.Left"
        :style="{ top: 'calc(50% + 9px)' }"
      />
      <Handle
        id="source-right-3"
        type="source"
        :position="Position.Right"
        :style="{ top: 'calc(50% + 9px)' }"
      />
      <Handle
        id="target-right-3"
        type="target"
        :position="Position.Right"
        :style="{ top: 'calc(50% + 9px)' }"
      />
      <Handle
        id="source-top-3"
        type="source"
        :position="Position.Top"
        :style="{ left: 'calc(50% + 14px)' }"
      />
      <Handle
        id="target-top-3"
        type="target"
        :position="Position.Top"
        :style="{ left: 'calc(50% + 14px)' }"
      />
      <Handle
        id="source-bottom-3"
        type="source"
        :position="Position.Bottom"
        :style="{ left: 'calc(50% + 14px)' }"
      />
      <Handle
        id="target-bottom-3"
        type="target"
        :position="Position.Bottom"
        :style="{ left: 'calc(50% + 14px)' }"
      />
      <!-- -4 / -5 outer split handles for 4+ converging edges -->
      <Handle
        id="source-left-4"
        type="source"
        :position="Position.Left"
        :style="{ top: 'calc(50% - 15px)' }"
      />
      <Handle
        id="target-left-4"
        type="target"
        :position="Position.Left"
        :style="{ top: 'calc(50% - 15px)' }"
      />
      <Handle
        id="source-right-4"
        type="source"
        :position="Position.Right"
        :style="{ top: 'calc(50% - 15px)' }"
      />
      <Handle
        id="target-right-4"
        type="target"
        :position="Position.Right"
        :style="{ top: 'calc(50% - 15px)' }"
      />
      <Handle
        id="source-top-4"
        type="source"
        :position="Position.Top"
        :style="{ left: 'calc(50% - 26px)' }"
      />
      <Handle
        id="target-top-4"
        type="target"
        :position="Position.Top"
        :style="{ left: 'calc(50% - 26px)' }"
      />
      <Handle
        id="source-bottom-4"
        type="source"
        :position="Position.Bottom"
        :style="{ left: 'calc(50% - 26px)' }"
      />
      <Handle
        id="target-bottom-4"
        type="target"
        :position="Position.Bottom"
        :style="{ left: 'calc(50% - 26px)' }"
      />
      <Handle
        id="source-left-5"
        type="source"
        :position="Position.Left"
        :style="{ top: 'calc(50% + 15px)' }"
      />
      <Handle
        id="target-left-5"
        type="target"
        :position="Position.Left"
        :style="{ top: 'calc(50% + 15px)' }"
      />
      <Handle
        id="source-right-5"
        type="source"
        :position="Position.Right"
        :style="{ top: 'calc(50% + 15px)' }"
      />
      <Handle
        id="target-right-5"
        type="target"
        :position="Position.Right"
        :style="{ top: 'calc(50% + 15px)' }"
      />
      <Handle
        id="source-top-5"
        type="source"
        :position="Position.Top"
        :style="{ left: 'calc(50% + 26px)' }"
      />
      <Handle
        id="target-top-5"
        type="target"
        :position="Position.Top"
        :style="{ left: 'calc(50% + 26px)' }"
      />
      <Handle
        id="source-bottom-5"
        type="source"
        :position="Position.Bottom"
        :style="{ left: 'calc(50% + 26px)' }"
      />
      <Handle
        id="target-bottom-5"
        type="target"
        :position="Position.Bottom"
        :style="{ left: 'calc(50% + 26px)' }"
      />
      <InlineEditableText
        :text="data.label || ''"
        :readonly="isTextReadonly"
        :node-id="id"
        :is-editing="isEditing"
        :max-width="conceptMapInlineMaxWidth"
        :text-align="data.style?.textAlign || 'center'"
        :text-decoration="data.style?.textDecoration || 'none'"
        :focus-question-editable-split="focusQuestionEditableSplit"
        :sync-baseline-on-tab="conceptMapSyncBaselineOnTab"
        render-markdown
        @save="handleTextSave"
        @cancel="handleEditCancel"
        @close="handleEditCancel"
        @edit-start="isEditing = true"
      />
    </div>
  </div>
</template>

<style scoped>
.concept-node-wrapper {
  transform: translate(0, 0);
  /* Match inner rounded rectangle so workshop collab ants (::before on vue-flow > *) inherit the same shape */
  border-radius: 10px;
}

.concept-node-wrapper--stream-active {
  transition:
    opacity 0.42s cubic-bezier(0.22, 1, 0.36, 1),
    transform 0.42s cubic-bezier(0.22, 1, 0.36, 1);
}

.concept-node-wrapper--stream-hidden {
  opacity: 0;
  transform: translateY(-8px) scale(0.95);
  pointer-events: none;
}

.concept-node-wrapper--stream-thinking .concept-node {
  animation: novak-focus-thinking-pulse 1.8s ease-in-out infinite;
}

@keyframes novak-focus-thinking-pulse {
  0%,
  100% {
    box-shadow:
      0 0 0 0 rgba(59, 91, 219, 0.28),
      0 4px 12px rgba(59, 91, 219, 0.18);
  }
  50% {
    box-shadow:
      0 0 0 8px rgba(59, 91, 219, 0.08),
      0 6px 18px rgba(59, 91, 219, 0.24);
  }
}

.concept-link-icon {
  bottom: 100%;
  left: 50%;
  margin-bottom: 1px;
  transform: translateX(-50%);
  z-index: 10;
  /* Let clicks pass through transparent area so overlapping nodes can be selected */
  pointer-events: none;
}

.concept-link-handle {
  touch-action: none;
}

.concept-link-icon-inner {
  pointer-events: auto;
  cursor: grab;
}

.concept-link-icon-inner:active {
  cursor: grabbing;
}

.concept-node {
  min-width: 80px;
  min-height: 36px;
  transition:
    box-shadow 0.2s ease,
    border-color 0.2s ease;
}

.concept-node.concept-topic {
  min-width: 120px;
  min-height: 48px;
  padding-left: 24px;
  padding-right: 24px;
  text-wrap: balance;
}

.concept-node.concept-node-pill {
  padding-left: 20px;
  padding-right: 20px;
}

.concept-node:active {
  cursor: grabbing;
}

.concept-node--assess-error {
  border-color: #e11d48 !important;
}

.concept-node--assess-warning {
  border-color: #ea580c !important;
}

.concept-node--assess-spotlight {
  transform: scale(1.03);
}

/* Zero-size handles sit flush on the node border so edges meet the border with 0px gap */
.concept-node-wrapper :deep(.vue-flow__handle) {
  opacity: 0;
  border: none;
  background: transparent;
  width: 0;
  height: 0;
  min-width: 0;
  min-height: 0;
  padding: 0;
}
</style>
