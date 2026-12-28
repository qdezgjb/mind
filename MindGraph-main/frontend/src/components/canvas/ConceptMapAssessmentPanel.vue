<script setup lang="ts">
/**
 * ConceptMapAssessmentPanel — Complete left-side split panel for 「概念图自动评分」.
 *
 * Displays overall score + delta, Kinchin/Cañas/Novak profile, 5-dimension SVG
 * radar chart + diagnostic bars, toggle for left/right canvas callouts,
 * strengths, direct priority improvement suggestions, missing concepts, and
 * clickable proposition diagnostics synced with the live canvas.
 */
import { computed, ref } from 'vue'

import { ElSwitch } from 'element-plus'

import {
  AlertTriangle,
  Award,
  CheckCircle2,
  ChevronDown,
  Compass,
  Loader2,
  RefreshCw,
  X,
} from '@lucide/vue'

import { useLanguage } from '@/composables/core/useLanguage'
import {
  type AssessmentPropositionDiagnostic,
  useConceptMapAssessment,
} from '@/composables/novakConceptMap/useConceptMapAssessment'

const emit = defineEmits<{
  (e: 'close'): void
}>()

const { currentLanguage } = useLanguage()
const {
  isLoading,
  errorMessage,
  report,
  scoreDelta,
  showCallouts,
  visibleCallouts,
  dismissedCalloutIds,
  activeCalloutId,
  restoreAllCallouts,
  focusCalloutOnCanvas,
  runAssessment,
  closePanel,
} = useConceptMapAssessment()

const activePropTab = ref<'issues' | 'accurate'>('issues')
const showPropDetails = ref(false)

const copy = computed(() => {
  if (currentLanguage.value === 'zh') {
    return {
      title: '概念图自动评分',
      rescore: '重新评分',
      closeTip: '关闭自动评分',
      loadingTitle: '正在进行神经符号多维评分…',
      loadingDesc: '正在结合图论拓扑引擎与命题语义核验逐条诊断，请稍候。',
      retry: '重试评分',
      scoreUnit: '分',
      novakLabel: '诺瓦克分',
      topoLevel: (lvl: number) => `拓扑 L${lvl}`,
      kinchinMap: {
        Net: '网络型 (Net)',
        Spoke: '辐条型 (Spoke)',
        Chain: '链状型 (Chain)',
        Fragmented: '碎片型',
      } as Record<string, string>,
      statsSummary: (c: number, p: number, d: number, x: number) =>
        `${c} 个概念 · ${p} 条命题 · ${d} 层 · ${x} 条交叉连接`,
      dimensionsTitle: '五维评分分析',
      dimNames: {
        propositional_accuracy: '命题科学准确性',
        focus_coverage: '焦点紧扣与完整度',
        hierarchical_structure: '层级与拓扑形态',
        cross_link_integration: '交叉连接贯通',
        linking_phrase_quality: '连接词与动态表达',
      },
      dimShortNames: ['准确性', '完整度', '层级结构', '交叉连接', '连接词'],
      calloutsToggle: '画布两侧标注',
      calloutsCount: (shown: number, total: number) => `已标 ${shown}/${total} 处`,
      calloutsRestore: '恢复全部',
      contentAnalysisTitle: '内容分析与亮点',
      strengthsTitle: '好在哪里',
      improvementsTitle: '待改进的地方',
      improvementsHint: '点击条目定位画布对应位置',
      missingTitle: '还可补充的概念',
      crossIdeasTitle: '可尝试的跨分支连线',
      propDiagTitle: '逐条命题详情',
      propDiagToggle: (n: number) => `查看全部 ${n} 条命题详情`,
      tabIssues: (n: number) => `待改进 (${n})`,
      tabAccurate: (n: number) => `准确 (${n})`,
      noIssues: '当前所有命题表述均较准确，可按上方待改进建议进一步优化。',
      noAccurate: '暂无高准确度命题，请优先按上方建议完善连线与连接词。',
      verdictMisconception: '有误',
      verdictImprovable: '可优化',
      verdictAccurate: '准确',
      suggestionPrefix: '建议：',
      attachPrefix: '建议挂接至：',
      fallbackNotice: '注：语义服务暂不可用，本次仅展示确定性图论结构评分。',
    }
  }
  if (currentLanguage.value === 'zh-tw') {
    return {
      title: '概念圖自動評分',
      rescore: '重新評分',
      closeTip: '關閉自動評分',
      loadingTitle: '正在進行多維自動評分…',
      loadingDesc: '正在結合圖論拓撲與命題語義核驗逐條診斷，請稍候。',
      retry: '重試評分',
      scoreUnit: '分',
      novakLabel: '諾瓦克分',
      topoLevel: (lvl: number) => `拓撲 L${lvl}`,
      kinchinMap: {
        Net: '網絡型 (Net)',
        Spoke: '輻條型 (Spoke)',
        Chain: '鏈狀型 (Chain)',
        Fragmented: '碎片型',
      } as Record<string, string>,
      statsSummary: (c: number, p: number, d: number, x: number) =>
        `${c} 個概念 · ${p} 條命題 · ${d} 層 · ${x} 條交叉連接`,
      dimensionsTitle: '五維評分分析',
      dimNames: {
        propositional_accuracy: '命題科學準確性',
        focus_coverage: '焦點緊扣與完整度',
        hierarchical_structure: '層級與拓撲形態',
        cross_link_integration: '交叉連接貫通',
        linking_phrase_quality: '連接詞與動態表達',
      },
      dimShortNames: ['準確性', '完整度', '層級結構', '交叉連接', '連接詞'],
      calloutsToggle: '畫布兩側標註',
      calloutsCount: (shown: number, total: number) => `已標 ${shown}/${total} 處`,
      calloutsRestore: '恢復全部',
      contentAnalysisTitle: '內容分析與亮點',
      strengthsTitle: '好在哪裡',
      improvementsTitle: '待改進的地方',
      improvementsHint: '點擊條目定位畫布對應位置',
      missingTitle: '還可補充的概念',
      crossIdeasTitle: '可嘗試的跨分支連線',
      propDiagTitle: '逐條命題詳情',
      propDiagToggle: (n: number) => `查看全部 ${n} 條命題詳情`,
      tabIssues: (n: number) => `待改進 (${n})`,
      tabAccurate: (n: number) => `準確 (${n})`,
      noIssues: '目前命題均較準確，可依上方建議進一步優化。',
      noAccurate: '暫無高準確度命題，請依上方建議完善連線。',
      verdictMisconception: '有誤',
      verdictImprovable: '可優化',
      verdictAccurate: '準確',
      suggestionPrefix: '建議：',
      attachPrefix: '建議掛接至：',
      fallbackNotice: '註：語義服務暫不可用，本次僅展示圖論結構評分。',
    }
  }
  return {
    title: 'Concept Map Auto-Score',
    rescore: 'Re-score',
    closeTip: 'Close Assessment',
    loadingTitle: 'Scoring concept map…',
    loadingDesc: 'Running topological analysis and proposition-level semantic verification.',
    retry: 'Retry',
    scoreUnit: 'pts',
    novakLabel: 'Novak',
    topoLevel: (lvl: number) => `Topo L${lvl}`,
    kinchinMap: {
      Net: 'Network (Net)',
      Spoke: 'Spoke',
      Chain: 'Chain',
      Fragmented: 'Fragmented',
    } as Record<string, string>,
    statsSummary: (c: number, p: number, d: number, x: number) =>
      `${c} concepts · ${p} propositions · ${d} levels · ${x} cross-links`,
    dimensionsTitle: '5-Dimension Breakdown',
    dimNames: {
      propositional_accuracy: 'Propositional Accuracy',
      focus_coverage: 'Focus & Completeness',
      hierarchical_structure: 'Hierarchy & Topology',
      cross_link_integration: 'Cross-Link Integration',
      linking_phrase_quality: 'Linking Phrase Quality',
    },
    dimShortNames: ['Accuracy', 'Coverage', 'Hierarchy', 'Cross-Links', 'Phrases'],
    calloutsToggle: 'Canvas Annotations',
    calloutsCount: (shown: number, total: number) => `${shown}/${total} shown`,
    calloutsRestore: 'Restore all',
    contentAnalysisTitle: 'Content Overview & Strengths',
    strengthsTitle: 'What Works Well',
    improvementsTitle: 'Places to Improve',
    improvementsHint: 'Click an item to spotlight it on the canvas',
    missingTitle: 'Concepts Worth Adding',
    crossIdeasTitle: 'Cross-Branch Link Ideas',
    propDiagTitle: 'Proposition Details',
    propDiagToggle: (n: number) => `View all ${n} proposition details`,
    tabIssues: (n: number) => `Needs Attention (${n})`,
    tabAccurate: (n: number) => `Accurate (${n})`,
    noIssues: 'All propositions are solid; use the improvement tips above to polish further.',
    noAccurate: 'No accurate propositions yet — follow the suggestions above.',
    verdictMisconception: 'Error',
    verdictImprovable: 'Improvable',
    verdictAccurate: 'Accurate',
    suggestionPrefix: 'Tip: ',
    attachPrefix: 'Attach under: ',
    fallbackNotice: 'Note: Semantic LLM unavailable; showing structural graph score only.',
  }
})

type DimKey =
  | 'propositional_accuracy'
  | 'focus_coverage'
  | 'hierarchical_structure'
  | 'cross_link_integration'
  | 'linking_phrase_quality'

const DIMENSION_KEYS: DimKey[] = [
  'propositional_accuracy',
  'focus_coverage',
  'hierarchical_structure',
  'cross_link_integration',
  'linking_phrase_quality',
]

const dimensionRows = computed(() => {
  const current = report.value
  if (!current) return []
  return DIMENSION_KEYS.map((key, idx) => {
    const item = current.dimension_scores[key]
    const ratio = item.max > 0 ? Math.max(0, Math.min(1, item.score / item.max)) : 0
    return {
      key,
      label: copy.value.dimNames[key],
      shortLabel: copy.value.dimShortNames[idx],
      score: item.score,
      max: item.max,
      percent: Math.round(ratio * 100),
      ratio,
      summary: item.summary,
    }
  })
})

/** Crisp 5-axis inline SVG radar chart geometry (viewBox 0 0 220 192). */
const radarGeometry = computed(() => {
  const cx = 110
  const cy = 98
  const maxR = 64
  const count = 5
  const angleFor = (idx: number) => (-90 + (360 / count) * idx) * (Math.PI / 180)
  const pt = (idx: number, radius: number) => {
    const a = angleFor(idx)
    return { x: cx + radius * Math.cos(a), y: cy + radius * Math.sin(a) }
  }

  const rings = [0.33, 0.66, 1.0].map((frac) =>
    Array.from({ length: count }, (_, i) => pt(i, maxR * frac))
      .map((p) => `${p.x.toFixed(1)},${p.y.toFixed(1)}`)
      .join(' ')
  )
  const axes = Array.from({ length: count }, (_, i) => {
    const outer = pt(i, maxR)
    const labelPt = pt(i, maxR + 18)
    return {
      x2: outer.x.toFixed(1),
      y2: outer.y.toFixed(1),
      lx: labelPt.x.toFixed(1),
      ly: labelPt.y.toFixed(1),
      label: copy.value.dimShortNames[i],
    }
  })
  const rows = dimensionRows.value
  const dataPoints = rows.map((r, i) => pt(i, Math.max(0.08, r.ratio) * maxR))
  const polygon = dataPoints.map((p) => `${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(' ')
  return { cx, cy, rings, axes, dataPoints, polygon }
})

const issueDiagnostics = computed<AssessmentPropositionDiagnostic[]>(() => {
  if (!report.value) return []
  return report.value.proposition_diagnostics
    .filter((d) => d.verdict !== 'accurate')
    .sort((a, b) => a.accuracy_score - b.accuracy_score)
})

const accurateDiagnostics = computed<AssessmentPropositionDiagnostic[]>(() => {
  if (!report.value) return []
  return report.value.proposition_diagnostics.filter((d) => d.verdict === 'accurate')
})

const scoreToneClass = computed(() => {
  const s = report.value?.overall_score ?? 0
  if (s >= 85) return 'is-excellent'
  if (s >= 70) return 'is-good'
  if (s >= 60) return 'is-pass'
  return 'is-low'
})

function handleSelectDiagnostic(diag: AssessmentPropositionDiagnostic): void {
  const matchingCallout = report.value?.canvas_callouts.find(
    (c) => c.id === `callout_${diag.id}` || c.anchor_node_id === diag.anchor_node_id
  )
  const focusIds = [diag.source_node_id, diag.phrase_node_id ?? '', diag.target_node_id].filter(
    Boolean
  )
  focusCalloutOnCanvas(matchingCallout?.id ?? diag.id, focusIds)
}

function handleClose(): void {
  closePanel()
  emit('close')
}
</script>

<template>
  <div
    class="cm-assess-panel flex flex-col h-full bg-transparent text-slate-800"
    data-testid="concept-map-assessment-panel"
  >
    <!-- Header -->
    <div class="cm-assess-panel__header">
      <div class="cm-assess-panel__title-wrap">
        <Award class="h-5 w-5 text-indigo-600 shrink-0" />
        <h3 class="cm-assess-panel__title">{{ copy.title }}</h3>
      </div>
      <div class="cm-assess-panel__header-actions">
        <button
          type="button"
          class="cm-assess-panel__icon-btn cm-assess-panel__rescore-btn"
          :disabled="isLoading"
          data-testid="concept-map-assess-rescore-btn"
          @click="void runAssessment()"
        >
          <RefreshCw
            class="h-4 w-4"
            :class="{ 'animate-spin': isLoading }"
          />
          <span>{{ copy.rescore }}</span>
        </button>
        <button
          type="button"
          class="cm-assess-panel__icon-btn"
          :title="copy.closeTip"
          :aria-label="copy.closeTip"
          data-testid="concept-map-assess-close-btn"
          @click="handleClose"
        >
          <X class="h-4 w-4" />
        </button>
      </div>
    </div>

    <!-- Body -->
    <div class="cm-assess-panel__body">
      <!-- Loading -->
      <div
        v-if="isLoading"
        class="cm-assess-panel__state"
      >
        <Loader2 class="h-7 w-7 animate-spin text-indigo-600" />
        <p class="cm-assess-panel__state-title">{{ copy.loadingTitle }}</p>
        <p class="cm-assess-panel__state-desc">{{ copy.loadingDesc }}</p>
      </div>

      <!-- Error -->
      <div
        v-else-if="errorMessage"
        class="cm-assess-panel__state"
      >
        <AlertTriangle class="h-7 w-7 text-rose-500" />
        <p class="cm-assess-panel__state-title text-rose-700">{{ errorMessage }}</p>
        <button
          type="button"
          class="cm-assess-panel__retry-btn"
          @click="void runAssessment()"
        >
          {{ copy.retry }}
        </button>
      </div>

      <!-- Full Assessment Report -->
      <template v-else-if="report">
        <!-- Hero Score Card -->
        <div
          class="cm-assess-hero"
          :class="scoreToneClass"
        >
          <div class="cm-assess-hero__top">
            <div class="cm-assess-hero__score-group">
              <span class="cm-assess-hero__score">{{ report.overall_score.toFixed(1) }}</span>
              <span class="cm-assess-hero__max">/ 100 {{ copy.scoreUnit }}</span>
              <span
                v-if="scoreDelta !== null && scoreDelta !== 0"
                class="cm-assess-hero__delta"
                :class="scoreDelta > 0 ? 'is-up' : 'is-down'"
              >
                {{ scoreDelta > 0 ? `+${scoreDelta}` : scoreDelta }}
              </span>
            </div>
            <span class="cm-assess-hero__grade">
              {{ report.grade.label }} · {{ report.grade.code }}
            </span>
          </div>

          <div class="cm-assess-hero__badges">
            <span class="cm-assess-pill">
              {{
                copy.kinchinMap[report.topology_profile.kinchin_class] ||
                report.topology_profile.kinchin_class
              }}
            </span>
            <span class="cm-assess-pill">
              {{ copy.topoLevel(report.topology_profile.canas_topological_level) }}
            </span>
            <span class="cm-assess-pill">
              {{ copy.novakLabel }} {{ report.novak_classic_score }}
            </span>
            <span
              v-if="report.domain"
              class="cm-assess-pill"
            >
              {{ report.domain }}
            </span>
          </div>

          <p class="cm-assess-hero__stats">
            {{
              copy.statsSummary(
                report.topology_profile.concept_count,
                report.topology_profile.proposition_count,
                report.topology_profile.hierarchy_depth,
                report.topology_profile.cross_link_count
              )
            }}
          </p>

          <div
            v-if="report.canvas_callouts.length > 0"
            class="cm-assess-hero__callout-ctrl"
          >
            <span class="cm-assess-hero__callout-label">
              <Compass class="h-3.5 w-3.5 text-indigo-600 shrink-0" />
              <span>{{ copy.calloutsToggle }}</span>
              <span class="cm-assess-callout-bar__count">
                {{ copy.calloutsCount(visibleCallouts.length, report.canvas_callouts.length) }}
              </span>
            </span>
            <span class="cm-assess-callout-bar__right">
              <button
                v-if="dismissedCalloutIds.size > 0"
                type="button"
                class="cm-assess-link-btn"
                @click="restoreAllCallouts"
              >
                {{ copy.calloutsRestore }}
              </button>
              <ElSwitch
                v-model="showCallouts"
                size="small"
                :title="copy.calloutsToggle"
                data-testid="concept-map-assess-callouts-switch"
              />
            </span>
          </div>
        </div>

        <p
          v-if="!report.llm_used && report.topology_profile.proposition_count > 0"
          class="cm-assess-fallback-note"
        >
          {{ copy.fallbackNotice }}
        </p>

        <!-- 5-Dimension Radar + Progress Bars -->
        <section class="cm-assess-section">
          <h4 class="cm-assess-section__title">{{ copy.dimensionsTitle }}</h4>

          <div class="cm-assess-radar-wrap">
            <svg
              class="cm-assess-radar"
              viewBox="0 0 220 192"
              aria-hidden="true"
            >
              <polygon
                v-for="(pts, idx) in radarGeometry.rings"
                :key="`ring-${idx}`"
                :points="pts"
                fill="none"
                stroke="#e2e8f0"
                stroke-width="1"
              />
              <line
                v-for="(axis, idx) in radarGeometry.axes"
                :key="`axis-${idx}`"
                :x1="radarGeometry.cx"
                :y1="radarGeometry.cy"
                :x2="axis.x2"
                :y2="axis.y2"
                stroke="#e2e8f0"
                stroke-width="1"
              />
              <polygon
                :points="radarGeometry.polygon"
                fill="rgba(59, 91, 219, 0.16)"
                stroke="#3b5bdb"
                stroke-width="2"
                stroke-linejoin="round"
              />
              <circle
                v-for="(dp, idx) in radarGeometry.dataPoints"
                :key="`dot-${idx}`"
                :cx="dp.x"
                :cy="dp.y"
                r="3.2"
                fill="#3b5bdb"
                stroke="#ffffff"
                stroke-width="1.2"
              />
              <text
                v-for="(axis, idx) in radarGeometry.axes"
                :key="`lbl-${idx}`"
                :x="axis.lx"
                :y="axis.ly"
                text-anchor="middle"
                dominant-baseline="middle"
                class="cm-assess-radar__label"
              >
                {{ axis.label }}
              </text>
            </svg>
          </div>

          <div class="cm-assess-dims">
            <div
              v-for="row in dimensionRows"
              :key="row.key"
              class="cm-assess-dim"
            >
              <div class="cm-assess-dim__head">
                <span class="cm-assess-dim__name">{{ row.label }}</span>
                <span class="cm-assess-dim__score">
                  <strong>{{ row.score.toFixed(1) }}</strong> / {{ row.max }}
                </span>
              </div>
              <div class="cm-assess-dim__track">
                <div
                  class="cm-assess-dim__fill"
                  :style="{ width: `${row.percent}%` }"
                />
              </div>
              <p class="cm-assess-dim__summary">{{ row.summary }}</p>
            </div>
          </div>
        </section>

        <!-- Content Analysis & What Works Well -->
        <section
          v-if="report.content_summary || report.strengths.length > 0"
          class="cm-assess-section"
        >
          <h4 class="cm-assess-section__title">
            <CheckCircle2 class="h-3.5 w-3.5 text-emerald-600 shrink-0" />
            <span>{{ copy.contentAnalysisTitle }}</span>
          </h4>
          <p
            v-if="report.content_summary"
            class="cm-assess-overview-card"
          >
            {{ report.content_summary }}
          </p>
          <ul
            v-if="report.strengths.length > 0"
            class="cm-assess-list cm-assess-list--strength"
          >
            <li
              v-for="(item, idx) in report.strengths"
              :key="`str-${idx}`"
            >
              {{ item }}
            </li>
          </ul>
        </section>

        <!-- Missing Key Concepts -->
        <section
          v-if="report.missing_key_concepts.length > 0"
          class="cm-assess-section"
        >
          <h4 class="cm-assess-section__title">{{ copy.missingTitle }}</h4>
          <div class="cm-assess-missing-list">
            <div
              v-for="(mc, idx) in report.missing_key_concepts"
              :key="`mc-${idx}`"
              class="cm-assess-missing-item"
            >
              <div class="cm-assess-missing-item__head">
                <span class="cm-assess-missing-item__concept">{{ mc.concept }}</span>
                <span
                  v-if="mc.attach_to"
                  class="cm-assess-missing-item__attach"
                >
                  {{ copy.attachPrefix }}{{ mc.attach_to }}
                </span>
              </div>
              <p
                v-if="mc.reason"
                class="cm-assess-missing-item__reason"
              >
                {{ mc.reason }}
              </p>
            </div>
          </div>
        </section>

        <!-- Cross-Link Suggestions -->
        <section
          v-if="report.suggested_cross_links.length > 0"
          class="cm-assess-section"
        >
          <h4 class="cm-assess-section__title">{{ copy.crossIdeasTitle }}</h4>
          <ul class="cm-assess-cross-list">
            <li
              v-for="(cl, idx) in report.suggested_cross_links"
              :key="`cl-${idx}`"
            >
              <strong v-if="cl.from_concept && cl.to_concept">
                {{ cl.from_concept }} ↔ {{ cl.to_concept }}：
              </strong>
              <span>{{ cl.suggestion }}</span>
            </li>
          </ul>
        </section>

        <!-- Collapsible Proposition-Level Details (avoids empty space at bottom) -->
        <section
          v-if="report.proposition_diagnostics.length > 0"
          class="cm-assess-section"
        >
          <button
            type="button"
            class="cm-assess-collapse-trigger"
            @click="showPropDetails = !showPropDetails"
          >
            <span>{{ copy.propDiagToggle(report.proposition_diagnostics.length) }}</span>
            <ChevronDown
              class="h-3.5 w-3.5 transition-transform"
              :class="{ 'rotate-180': showPropDetails }"
            />
          </button>

          <template v-if="showPropDetails">
            <div class="cm-assess-diag-header">
              <span class="cm-assess-diag-subtitle">{{ copy.propDiagTitle }}</span>
              <div class="cm-assess-tabs">
                <button
                  type="button"
                  class="cm-assess-tab"
                  :class="{ 'is-active': activePropTab === 'issues' }"
                  @click="activePropTab = 'issues'"
                >
                  {{ copy.tabIssues(issueDiagnostics.length) }}
                </button>
                <button
                  type="button"
                  class="cm-assess-tab"
                  :class="{ 'is-active': activePropTab === 'accurate' }"
                  @click="activePropTab = 'accurate'"
                >
                  {{ copy.tabAccurate(accurateDiagnostics.length) }}
                </button>
              </div>
            </div>

            <div
              v-if="activePropTab === 'issues'"
              class="cm-assess-diag-list"
            >
              <p
                v-if="issueDiagnostics.length === 0"
                class="cm-assess-empty"
              >
                {{ copy.noIssues }}
              </p>
              <button
                v-for="diag in issueDiagnostics"
                :key="diag.id"
                type="button"
                class="cm-assess-diag-card"
                :class="[
                  `is-${diag.verdict}`,
                  {
                    'is-spotlight':
                      activeCalloutId === `callout_${diag.id}` || activeCalloutId === diag.id,
                  },
                ]"
                @click="handleSelectDiagnostic(diag)"
              >
                <div class="cm-assess-diag-card__top">
                  <span class="cm-assess-diag-card__badge">
                    {{
                      diag.verdict === 'misconception'
                        ? copy.verdictMisconception
                        : copy.verdictImprovable
                    }}
                  </span>
                  <span class="cm-assess-diag-card__score">{{ diag.accuracy_score }} / 3</span>
                </div>
                <div class="cm-assess-diag-card__stmt">{{ diag.statement }}</div>
                <p
                  v-if="diag.problem"
                  class="cm-assess-diag-card__problem"
                >
                  {{ diag.problem }}
                </p>
                <p
                  v-if="diag.suggestion"
                  class="cm-assess-diag-card__sugg"
                >
                  <strong>{{ copy.suggestionPrefix }}</strong>{{ diag.suggestion }}
                </p>
              </button>
            </div>

            <div
              v-else
              class="cm-assess-diag-list"
            >
              <p
                v-if="accurateDiagnostics.length === 0"
                class="cm-assess-empty"
              >
                {{ copy.noAccurate }}
              </p>
              <button
                v-for="diag in accurateDiagnostics"
                :key="diag.id"
                type="button"
                class="cm-assess-diag-card is-accurate"
                @click="handleSelectDiagnostic(diag)"
              >
                <div class="cm-assess-diag-card__top">
                  <span class="cm-assess-diag-card__badge">{{ copy.verdictAccurate }}</span>
                  <span class="cm-assess-diag-card__score">{{ diag.accuracy_score }} / 3</span>
                </div>
                <div class="cm-assess-diag-card__stmt">{{ diag.statement }}</div>
              </button>
            </div>
          </template>
        </section>
      </template>
    </div>
  </div>
</template>

<style scoped>
.cm-assess-panel {
  font-size: 15px;
  background: transparent;
}

.cm-assess-panel__header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 15px 18px;
  border-bottom: 1px solid rgba(148, 163, 184, 0.34);
  background: transparent;
  flex-shrink: 0;
}

.cm-assess-panel__title-wrap {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.cm-assess-panel__title {
  margin: 0;
  font-size: 17px;
  font-weight: 700;
  color: #0f172a;
}

.cm-assess-panel__header-actions {
  display: inline-flex;
  align-items: center;
  gap: 8px;
}

.cm-assess-panel__icon-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 5px;
  padding: 5px 10px;
  border: 1px solid rgba(148, 163, 184, 0.45);
  border-radius: 8px;
  background: transparent;
  color: #334155;
  font-size: 13.5px;
  font-weight: 600;
  cursor: pointer;
  transition:
    background-color 0.15s ease,
    border-color 0.15s ease,
    color 0.15s ease;
}

.cm-assess-panel__icon-btn:hover:not(:disabled) {
  background: rgba(59, 91, 219, 0.08);
  border-color: rgba(59, 91, 219, 0.45);
  color: #3b5bdb;
}

.cm-assess-panel__icon-btn:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}

.cm-assess-panel__body {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 16px 18px 20px;
  display: flex;
  flex-direction: column;
  gap: 18px;
  background: transparent;
}

.cm-assess-panel__state {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  text-align: center;
  gap: 12px;
  padding: 40px 18px;
}

.cm-assess-panel__state-title {
  margin: 0;
  font-size: 16px;
  font-weight: 600;
  color: #1e293b;
}

.cm-assess-panel__state-desc {
  margin: 0;
  font-size: 14px;
  line-height: 1.55;
  color: #475569;
}

.cm-assess-panel__retry-btn {
  padding: 7px 16px;
  border: none;
  border-radius: 8px;
  background: #3b5bdb;
  color: #ffffff;
  font-size: 14px;
  font-weight: 600;
  cursor: pointer;
}

.cm-assess-hero {
  padding: 15px 16px;
  border-radius: 13px;
  border: 1px solid rgba(59, 91, 219, 0.34);
  background: transparent;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.cm-assess-hero.is-excellent {
  border-color: rgba(16, 185, 129, 0.45);
  background: transparent;
}

.cm-assess-hero.is-low {
  border-color: rgba(225, 29, 72, 0.42);
  background: transparent;
}

.cm-assess-hero__top {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 10px;
}

.cm-assess-hero__score-group {
  display: inline-flex;
  align-items: baseline;
  gap: 6px;
}

.cm-assess-hero__score {
  font-size: 38px;
  font-weight: 800;
  line-height: 1;
  color: #1e3a8a;
  font-variant-numeric: tabular-nums;
}

.cm-assess-hero.is-excellent .cm-assess-hero__score {
  color: #047857;
}

.cm-assess-hero.is-low .cm-assess-hero__score {
  color: #be123c;
}

.cm-assess-hero__max {
  font-size: 14.5px;
  color: #475569;
  font-weight: 500;
}

.cm-assess-hero__delta {
  padding: 2px 8px;
  border-radius: 999px;
  font-size: 12.5px;
  font-weight: 700;
}

.cm-assess-hero__delta.is-up {
  border: 1px solid rgba(21, 128, 61, 0.35);
  background: transparent;
  color: #15803d;
}

.cm-assess-hero__delta.is-down {
  border: 1px solid rgba(190, 18, 60, 0.35);
  background: transparent;
  color: #be123c;
}

.cm-assess-hero__grade {
  padding: 4px 11px;
  border-radius: 999px;
  border: 1px solid rgba(59, 91, 219, 0.35);
  background: transparent;
  color: #3b5bdb;
  font-size: 13.5px;
  font-weight: 700;
}

.cm-assess-hero__badges {
  display: flex;
  flex-wrap: wrap;
  gap: 7px;
}

.cm-assess-pill {
  padding: 3px 10px;
  border-radius: 999px;
  background: transparent;
  border: 1px solid rgba(148, 163, 184, 0.45);
  color: #1e293b;
  font-size: 12.5px;
  font-weight: 600;
}

.cm-assess-hero__stats {
  margin: 0;
  font-size: 13.5px;
  color: #475569;
}

.cm-assess-fallback-note {
  margin: 0;
  padding: 8px 11px;
  border-radius: 8px;
  background: transparent;
  border: 1px solid rgba(217, 119, 6, 0.45);
  color: #92400e;
  font-size: 13px;
}

.cm-assess-callout-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 8px 11px;
  border-radius: 9px;
  border: 1px solid rgba(148, 163, 184, 0.38);
  background: transparent;
}

.cm-assess-callout-bar__left,
.cm-assess-callout-bar__right {
  display: inline-flex;
  align-items: center;
  gap: 7px;
}

.cm-assess-callout-bar__label {
  font-size: 14px;
  font-weight: 600;
  color: #1e293b;
}

.cm-assess-callout-bar__count {
  font-size: 12.5px;
  color: #475569;
}

.cm-assess-link-btn {
  padding: 0;
  border: none;
  background: transparent;
  color: #3b5bdb;
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
}

.cm-assess-link-btn:hover {
  text-decoration: underline;
}

.cm-assess-section {
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding-top: 2px;
}

.cm-assess-section__title {
  margin: 0;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 15.5px;
  font-weight: 700;
  color: #0f172a;
}

.cm-assess-radar-wrap {
  display: flex;
  justify-content: center;
  padding: 6px 0 4px;
}

.cm-assess-radar {
  width: 248px;
  height: 214px;
  overflow: visible;
}

.cm-assess-radar__label {
  font-size: 12px;
  font-weight: 600;
  fill: #1e293b;
}

.cm-assess-dims {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.cm-assess-dim {
  display: flex;
  flex-direction: column;
  gap: 5px;
}

.cm-assess-dim__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 14px;
}

.cm-assess-dim__name {
  font-weight: 600;
  color: #0f172a;
}

.cm-assess-dim__score {
  color: #475569;
  font-variant-numeric: tabular-nums;
}

.cm-assess-dim__score strong {
  color: #1e3a8a;
}

.cm-assess-dim__track {
  height: 7px;
  border-radius: 999px;
  background: rgba(148, 163, 184, 0.28);
  overflow: hidden;
}

.cm-assess-dim__fill {
  height: 100%;
  border-radius: 999px;
  background: linear-gradient(90deg, #4a72d4 0%, #3b5bdb 100%);
  transition: width 0.35s ease;
}

.cm-assess-dim__summary {
  margin: 0;
  font-size: 13.5px;
  line-height: 1.5;
  color: #334155;
}

.cm-assess-list {
  margin: 0;
  padding: 0;
  list-style: none;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.cm-assess-list--improve li {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  padding: 8px 11px;
  border-radius: 9px;
  background: transparent;
  border: 1px solid rgba(217, 119, 6, 0.4);
  color: #78350f;
  font-size: 14px;
  line-height: 1.55;
}

.cm-assess-list__num {
  flex-shrink: 0;
  width: 20px;
  height: 20px;
  border-radius: 999px;
  background: #f59e0b;
  color: #ffffff;
  font-size: 12px;
  font-weight: 700;
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

.cm-assess-list--strength li {
  padding: 8px 12px;
  border-radius: 9px;
  background: transparent;
  border: 1px solid rgba(16, 185, 129, 0.42);
  border-left: 3px solid #10b981;
  color: #065f46;
  font-size: 14px;
  line-height: 1.55;
}

.cm-assess-missing-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.cm-assess-missing-item {
  padding: 9px 12px;
  border-radius: 9px;
  background: transparent;
  border: 1px solid rgba(148, 163, 184, 0.42);
}

.cm-assess-missing-item__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  flex-wrap: wrap;
}

.cm-assess-missing-item__concept {
  font-size: 14px;
  font-weight: 700;
  color: #1e3a8a;
}

.cm-assess-missing-item__attach {
  font-size: 12.5px;
  color: #334155;
  background: transparent;
  border: 1px solid rgba(148, 163, 184, 0.45);
  padding: 2px 8px;
  border-radius: 999px;
}

.cm-assess-missing-item__reason {
  margin: 5px 0 0;
  font-size: 13.5px;
  line-height: 1.5;
  color: #334155;
}

.cm-assess-cross-list {
  margin: 0;
  padding: 0;
  list-style: none;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.cm-assess-cross-list li {
  padding: 9px 12px;
  border-radius: 9px;
  background: transparent;
  border: 1px solid rgba(59, 91, 219, 0.36);
  color: #1e3a8a;
  font-size: 14px;
  line-height: 1.55;
}

.cm-assess-diag-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.cm-assess-tabs {
  display: inline-flex;
  padding: 2px;
  border-radius: 8px;
  border: 1px solid rgba(148, 163, 184, 0.4);
  background: transparent;
}

.cm-assess-tab {
  padding: 4px 10px;
  border: none;
  border-radius: 6px;
  background: transparent;
  color: #475569;
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
}

.cm-assess-tab.is-active {
  background: rgba(59, 91, 219, 0.12);
  color: #1e3a8a;
}

.cm-assess-diag-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.cm-assess-empty {
  margin: 0;
  padding: 12px;
  border-radius: 8px;
  background: transparent;
  border: 1px dashed rgba(148, 163, 184, 0.45);
  color: #475569;
  font-size: 13.5px;
  text-align: center;
}

.cm-assess-diag-card {
  width: 100%;
  text-align: left;
  padding: 10px 12px;
  border-radius: 10px;
  border: 1px solid rgba(148, 163, 184, 0.4);
  background: transparent;
  cursor: pointer;
  display: flex;
  flex-direction: column;
  gap: 5px;
  transition:
    border-color 0.15s ease,
    box-shadow 0.15s ease,
    background-color 0.15s ease;
}

.cm-assess-diag-card:hover {
  border-color: #60a5fa;
  background: rgba(59, 91, 219, 0.04);
}

.cm-assess-diag-card.is-misconception {
  border-left: 3px solid #e11d48;
}

.cm-assess-diag-card.is-improvable {
  border-left: 3px solid #d97706;
}

.cm-assess-diag-card.is-accurate {
  border-left: 3px solid #10b981;
}

.cm-assess-diag-card.is-spotlight {
  border-color: #3b5bdb;
  box-shadow: 0 0 0 2px rgba(59, 91, 219, 0.18);
}

.cm-assess-diag-card__top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 12.5px;
}

.cm-assess-diag-card__badge {
  font-weight: 700;
  padding: 2px 8px;
  border-radius: 999px;
}

.cm-assess-diag-card.is-misconception .cm-assess-diag-card__badge {
  border: 1px solid rgba(190, 18, 60, 0.35);
  color: #be123c;
}

.cm-assess-diag-card.is-improvable .cm-assess-diag-card__badge {
  border: 1px solid rgba(180, 83, 9, 0.35);
  color: #b45309;
}

.cm-assess-diag-card.is-accurate .cm-assess-diag-card__badge {
  border: 1px solid rgba(21, 128, 61, 0.35);
  color: #15803d;
}

.cm-assess-diag-card__score {
  color: #475569;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
}

.cm-assess-diag-card__stmt {
  font-size: 14px;
  font-weight: 600;
  color: #0f172a;
  line-height: 1.45;
}

.cm-assess-diag-card__problem {
  margin: 0;
  font-size: 13.5px;
  color: #334155;
  line-height: 1.5;
}

.cm-assess-diag-card__sugg {
  margin: 0;
  font-size: 13.5px;
  color: #1e3a8a;
  line-height: 1.5;
}

.cm-assess-overview-card {
  margin: 0;
  padding: 11px 13px;
  border-radius: 10px;
  background: transparent;
  border: 1px solid rgba(59, 91, 219, 0.32);
  border-left: 3px solid #3b5bdb;
  color: #0f172a;
  font-size: 14.5px;
  line-height: 1.65;
}

.cm-assess-hero__callout-ctrl {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-top: 8px;
  padding-top: 10px;
  border-top: 1px dashed rgba(148, 163, 184, 0.42);
}

.cm-assess-hero__callout-label {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 13.5px;
  font-weight: 600;
  color: #1e293b;
}

.cm-assess-collapse-trigger {
  width: 100%;
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 10px 12px;
  border-radius: 9px;
  border: 1px solid rgba(148, 163, 184, 0.42);
  background: transparent;
  color: #334155;
  font-size: 13.5px;
  font-weight: 600;
  cursor: pointer;
  transition: background-color 0.15s ease;
}

.cm-assess-collapse-trigger:hover {
  background: rgba(59, 91, 219, 0.06);
  color: #0f172a;
}

.cm-assess-diag-subtitle {
  font-size: 13px;
  font-weight: 600;
  color: #475569;
}
</style>
