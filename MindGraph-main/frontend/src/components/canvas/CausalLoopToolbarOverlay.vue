<script setup lang="ts">
/**
 * CausalLoopToolbarOverlay - Dedicated floating control bar & loop spotlight story card
 * shown exclusively on `causal_loop_diagram` canvases.
 *
 * Provides one-click switching for:
 * - Add neutral variable node & recompute feedback loops
 * - Node style preset: Kumu rounded cards <-> Vensim borderless academic text
 * - Polarity notation: + / - <-> Chinese 同 / 反 (or S / O)
 * - Loop badge notation: R/B <-> Vensim +/- <-> Senge Snowball/Scale
 * - Interactive loop chips & bottom Walk-the-Loop causal story banner
 */
import { computed, watch } from 'vue'

import { Plus, RefreshCw, Sparkles, X } from '@lucide/vue'

import { openCausalLoopGenerateModal } from '@/composables/causalLoop/useCausalLoopGenerate'
import {
  activeSpotlightLoopId,
  addCausalVariableNode,
  clearCldSpotlight,
  recomputeCausalLoopsOnCanvas,
  setCldLoopBadgeStyle,
  setCldNodeStylePreset,
  setCldPolarityDisplayMode,
  setHoveredCldLoop,
  syncCldDisplayPrefsFromSpec,
  togglePinnedCldLoop,
  useCausalLoopState,
} from '@/composables/causalLoop/useCausalLoopState'
import { useLanguage } from '@/composables/core/useLanguage'
import { useDiagramSession } from '@/composables/diagram/useDiagramSession'

const diagramStore = useDiagramSession()
const { currentLanguage } = useLanguage()
const { nodeStylePreset, polarityDisplayMode, loopBadgeStyle, pinnedLoopId } = useCausalLoopState()

const isZh = computed(() => String(currentLanguage.value || 'zh').startsWith('zh'))

watch(
  () => diagramStore.data,
  (data) => {
    if (data && diagramStore.type === 'causal_loop_diagram') {
      syncCldDisplayPrefsFromSpec(data as unknown as Record<string, unknown>)
    }
  },
  { immediate: true }
)

const loopBadges = computed(() => {
  const nodes = diagramStore.data?.nodes ?? []
  return nodes
    .filter((n) => n.type === 'cld_loop_badge')
    .map((n) => ({
      nodeId: n.id,
      loopId: String(n.data?.loopId || n.id.replace(/^loop-/, '')),
      loopType: (n.data?.loopType === 'B' ? 'B' : 'R') as 'R' | 'B',
      name: n.text || '',
      negCount: Number(n.data?.negativeLinkCount ?? 0),
      story: String(n.data?.story || ''),
    }))
})

const activeLoopInfo = computed(() => {
  const activeId = activeSpotlightLoopId.value
  if (!activeId) return null
  return loopBadges.value.find((lp) => lp.loopId === activeId) ?? null
})

function handleAddVariable(): void {
  addCausalVariableNode(undefined, isZh.value ? '新变量' : 'New Variable', 'endogenous')
}

function handleRecomputeLoops(): void {
  recomputeCausalLoopsOnCanvas(isZh.value)
}

function handleOpenAiGenerate(): void {
  openCausalLoopGenerateModal()
}
</script>

<template>
  <!-- Top floating CLD control pill (clears MindGraph top ribbon) -->
  <div class="cld-overlay-bar" @click.stop>
    <button
      type="button"
      class="cld-bar-btn cld-bar-btn--ai"
      @click="handleOpenAiGenerate"
    >
      <Sparkles :size="14" />
      <span>{{ isZh ? 'AI 生成因果图' : 'AI Generate' }}</span>
    </button>

    <div class="cld-divider" />

    <button
      type="button"
      class="cld-bar-btn"
      :title="isZh ? '添加中性变量节点（选中节点可拖拽右下角 ↗ 连线）' : 'Add neutral variable node'"
      @click="handleAddVariable"
    >
      <Plus :size="14" />
      <span>{{ isZh ? '变量' : 'Variable' }}</span>
    </button>

    <button
      type="button"
      class="cld-bar-btn"
      :title="isZh ? '自动重新检测全部闭环并按负边奇偶锁定 R/B' : 'Recompute all R/B feedback loops'"
      @click="handleRecomputeLoops"
    >
      <RefreshCw :size="13" />
      <span>{{ isZh ? '重算环路' : 'Recalc' }}</span>
    </button>

    <div class="cld-divider" />

    <!-- Appearance Preset Toggle -->
    <div class="cld-seg-group" :title="isZh ? '切换节点视觉样式' : 'Switch node appearance'">
      <button
        type="button"
        :class="{ active: nodeStylePreset === 'kumu_card' }"
        @click="setCldNodeStylePreset('kumu_card')"
      >
        {{ isZh ? '圆角卡片' : 'Cards' }}
      </button>
      <button
        type="button"
        :class="{ active: nodeStylePreset === 'vensim_borderless' }"
        @click="setCldNodeStylePreset('vensim_borderless')"
      >
        {{ isZh ? 'Vensim无框' : 'Vensim' }}
      </button>
    </div>

    <!-- Polarity Mode Toggle -->
    <div class="cld-seg-group" :title="isZh ? '切换连线极性符号' : 'Switch link polarity notation'">
      <button
        type="button"
        :class="{ active: polarityDisplayMode === 'plus_minus' }"
        @click="setCldPolarityDisplayMode('plus_minus')"
      >
        +/−
      </button>
      <button
        type="button"
        :class="{ active: polarityDisplayMode === 'same_opposite' }"
        @click="setCldPolarityDisplayMode('same_opposite')"
      >
        {{ isZh ? '同/反' : 'S/O' }}
      </button>
    </div>

    <!-- Loop Badge Style Toggle -->
    <div class="cld-seg-group" :title="isZh ? '切换回路徽标流派' : 'Switch loop badge notation'">
      <button
        type="button"
        :class="{ active: loopBadgeStyle === 'rb' }"
        @click="setCldLoopBadgeStyle('rb')"
      >
        R/B
      </button>
      <button
        type="button"
        :class="{ active: loopBadgeStyle === 'plus_minus' }"
        @click="setCldLoopBadgeStyle('plus_minus')"
      >
        +/−
      </button>
      <button
        type="button"
        :class="{ active: loopBadgeStyle === 'metaphor_icons' }"
        @click="setCldLoopBadgeStyle('metaphor_icons')"
      >
        {{ isZh ? '雪球天平' : 'Icons' }}
      </button>
    </div>
  </div>

  <!-- Interactive Loop Spotlight Chips (top-left under ribbon) -->
  <div v-if="loopBadges.length > 0" class="cld-loop-chips-bar" @click.stop>
    <span class="cld-chips-label">
      {{ isZh ? `反馈回路 (${loopBadges.length})` : `Loops (${loopBadges.length})` }}
    </span>
    <button
      v-for="lp in loopBadges"
      :key="lp.loopId"
      type="button"
      class="cld-loop-chip"
      :class="[
        lp.loopType === 'R' ? 'cld-loop-chip--r' : 'cld-loop-chip--b',
        { 'cld-loop-chip--pinned': pinnedLoopId === lp.loopId },
      ]"
      @mouseenter="setHoveredCldLoop(lp.loopId)"
      @mouseleave="setHoveredCldLoop(null)"
      @click="togglePinnedCldLoop(lp.loopId)"
    >
      <strong>{{ lp.loopId }}</strong>
      <span>{{ lp.name }}</span>
    </button>
  </div>

  <!-- Bottom Walk-the-Loop Spotlight Story Card -->
  <Transition name="cld-story-fade">
    <div v-if="activeLoopInfo" class="cld-story-banner" @click.stop>
      <div class="cld-story-header">
        <span
          class="cld-story-tag"
          :class="activeLoopInfo.loopType === 'R' ? 'is-r' : 'is-b'"
        >
          {{ activeLoopInfo.loopId }} ·
          {{
            activeLoopInfo.loopType === 'R'
              ? isZh
                ? '增强回路'
                : 'Reinforcing'
              : isZh
                ? '调节回路'
                : 'Balancing'
          }}
        </span>
        <strong class="cld-story-title">{{ activeLoopInfo.name }}</strong>
        <span class="cld-story-parity">
          {{
            isZh
              ? `${activeLoopInfo.negCount} 条负边（${activeLoopInfo.negCount % 2 === 0 ? '偶负 → 自我强化' : '奇负 → 趋向平衡'}）`
              : `${activeLoopInfo.negCount} negative link(s)`
          }}
        </span>
        <button
          v-if="pinnedLoopId"
          type="button"
          class="cld-story-close"
          :title="isZh ? '取消聚焦' : 'Clear spotlight'"
          @click="clearCldSpotlight"
        >
          <X :size="14" />
        </button>
      </div>
      <p v-if="activeLoopInfo.story" class="cld-story-body">
        {{ activeLoopInfo.story }}
      </p>
    </div>
  </Transition>
</template>

<style scoped>
.cld-overlay-bar {
  position: absolute;
  top: 14px;
  right: 18px;
  z-index: 28;
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 5px 8px;
  border-radius: 12px;
  background: rgba(255, 255, 255, 0.94);
  backdrop-filter: blur(10px);
  border: 1px solid rgba(15, 23, 42, 0.1);
  box-shadow: 0 6px 20px rgba(15, 23, 42, 0.08);
  flex-wrap: wrap;
}

.cld-bar-btn {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 5px 9px;
  border-radius: 8px;
  border: 1px solid #e2e8f0;
  background: #ffffff;
  color: #334155;
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.14s ease;
}

.cld-bar-btn:hover {
  border-color: #0d9488;
  color: #0f766e;
  background: #f0fdfa;
}

.cld-bar-btn--ai {
  border: none;
  background: linear-gradient(135deg, #0d9488 0%, #3b5bdb 100%);
  color: #ffffff;
  box-shadow: 0 2px 8px rgba(13, 148, 136, 0.25);
}

.cld-bar-btn--ai:hover {
  filter: brightness(1.06);
  color: #ffffff;
}

.cld-divider {
  width: 1px;
  height: 18px;
  background: #e2e8f0;
}

.cld-seg-group {
  display: inline-flex;
  background: #f1f5f9;
  padding: 2px;
  border-radius: 8px;
  gap: 2px;
}

.cld-seg-group button {
  border: none;
  background: transparent;
  color: #64748b;
  font-size: 11.5px;
  font-weight: 600;
  padding: 3px 7px;
  border-radius: 6px;
  cursor: pointer;
  transition: all 0.12s ease;
}

.cld-seg-group button.active {
  background: #ffffff;
  color: #0f766e;
  box-shadow: 0 1px 3px rgba(15, 23, 42, 0.1);
}

.cld-loop-chips-bar {
  position: absolute;
  top: 14px;
  left: 18px;
  z-index: 28;
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
  max-width: min(460px, 44vw);
  padding: 5px 9px;
  border-radius: 12px;
  background: rgba(255, 255, 255, 0.9);
  backdrop-filter: blur(8px);
  border: 1px solid rgba(15, 23, 42, 0.08);
  box-shadow: 0 4px 14px rgba(15, 23, 42, 0.06);
}

.cld-chips-label {
  font-size: 11.5px;
  font-weight: 700;
  color: #64748b;
  margin-right: 2px;
}

.cld-loop-chip {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 3px 9px;
  border-radius: 999px;
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  border: 1.5px solid transparent;
  transition: transform 0.14s ease, box-shadow 0.14s ease;
}

.cld-loop-chip:hover {
  transform: translateY(-1px);
}

.cld-loop-chip--r {
  background: #fff7ed;
  color: #c2410c;
  border-color: #fed7aa;
}

.cld-loop-chip--b {
  background: #f0fdfa;
  color: #0f766e;
  border-color: #99f6e4;
}

.cld-loop-chip--pinned {
  box-shadow: 0 0 0 2px rgba(59, 91, 219, 0.28);
}

.cld-story-banner {
  position: absolute;
  left: 50%;
  bottom: 72px;
  transform: translateX(-50%);
  z-index: 30;
  max-width: min(680px, 84vw);
  padding: 11px 16px;
  border-radius: 14px;
  background: rgba(255, 255, 255, 0.96);
  backdrop-filter: blur(12px);
  border: 1px solid rgba(15, 23, 42, 0.12);
  box-shadow: 0 12px 32px rgba(15, 23, 42, 0.14);
}

.cld-story-header {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.cld-story-tag {
  padding: 2px 8px;
  border-radius: 999px;
  font-size: 11.5px;
  font-weight: 700;
}

.cld-story-tag.is-r {
  background: #ffedd5;
  color: #c2410c;
}

.cld-story-tag.is-b {
  background: #ccfbf1;
  color: #0f766e;
}

.cld-story-title {
  font-size: 13.5px;
  color: #0f172a;
}

.cld-story-parity {
  font-size: 12px;
  color: #64748b;
  margin-left: auto;
}

.cld-story-close {
  border: none;
  background: #f1f5f9;
  color: #475569;
  width: 22px;
  height: 22px;
  border-radius: 999px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
}

.cld-story-body {
  margin: 6px 0 0;
  font-size: 13px;
  line-height: 1.55;
  color: #334155;
}

.cld-story-fade-enter-active,
.cld-story-fade-leave-active {
  transition: opacity 0.18s ease, transform 0.18s ease;
}

.cld-story-fade-enter-from,
.cld-story-fade-leave-to {
  opacity: 0;
  transform: translate(-50%, 8px);
}
</style>
