/**
 * Isolated progressive top-down reveal engine for Novak concept maps.
 *
 * Keeps the backend 5-stage pipeline, Sugiyama layout, and non-streaming UX
 * 100% untouched. When "是否流式输出概念图" is enabled:
 * 1. Displays the Focus Question banner immediately while the backend runs.
 * 2. Loads the final zero-overlap spec once (1 clean Undo entry, zero jitter).
 * 3. Progressively reveals Focus Question -> Root -> Edge -> Linking Phrase ->
 *    Edge -> Subordinate Concept (level-by-level, left-to-right), finishing with
 *    cross-branch cross-links.
 * 4. Clears all transient reveal state on completion or skip, leaving zero
 *    residual fields in diagramStore.data.
 */
import { computed, nextTick, ref } from 'vue'

import { eventBus } from '@/composables/core/useEventBus'
import { DEFAULT_MIND_MAP_THEME_ID } from '@/config/mindMapThemes'
import {
  NOVAK_FOCUS_BANNER_STYLE,
  resolveConceptMapThemePalette,
} from '@/config/novakConceptMapStyle'
import { ANIMATION } from '@/config/uiConfig'
import type { LocaleCode } from '@/i18n/locales'
import type { DiagramSession } from '@/stores'
import { getConceptMapFocusQuestionPrefix } from '@/stores/diagram/diagramDefaultLabels'
import type { Connection, DiagramData, DiagramNode, NodeStyle } from '@/types'

export type NovakStreamRevealPhase = 'idle' | 'generating' | 'revealing'

export type NovakStreamStepKind =
  'focus' | 'root' | 'edge' | 'linking_phrase' | 'concept' | 'cross_link_edge' | 'cross_link_phrase'

export interface NovakStreamRevealStep {
  kind: NovakStreamStepKind
  nodeIds: string[]
  edgeIds: string[]
  delayMs: number
}

const TARGET_MIN_DURATION_MS = 7600
const TARGET_IDEAL_DURATION_MS = 13600
const TARGET_MAX_DURATION_MS = 16800
const EDGE_DRAW_ANIMATION_MS = 560
const STREAM_FOCUS_INITIAL_POS = { x: 420, y: 80 } as const

function isFocusQuestionNode(node: DiagramNode): boolean {
  if (node.id === 'focus-question') return true
  if (node.data?.novakRole === 'focus_question') return true
  return node.type === 'topic' && node.data?.novakRole !== 'root'
}

function isLinkingPhraseNode(node: DiagramNode): boolean {
  return node.type === 'linking_phrase' || node.data?.novakRole === 'linking_phrase'
}

function isCrossLinkPhraseNode(node: DiagramNode): boolean {
  return Boolean(node.data?.isCrossLink)
}

function nodeLevel(node: DiagramNode): number {
  const lvl = node.data?.level
  return typeof lvl === 'number' && Number.isFinite(lvl) ? lvl : 99
}

function nodeX(node: DiagramNode): number {
  return typeof node.position?.x === 'number' ? node.position.x : 0
}

function nodeY(node: DiagramNode): number {
  return typeof node.position?.y === 'number' ? node.position.y : 0
}

function compareTopDownLeftToRight(a: DiagramNode, b: DiagramNode): number {
  const lvlDiff = nodeLevel(a) - nodeLevel(b)
  if (lvlDiff !== 0) return lvlDiff
  const yBandA = Math.round(nodeY(a) / 56)
  const yBandB = Math.round(nodeY(b) / 56)
  if (yBandA !== yBandB) return yBandA - yBandB
  return nodeX(a) - nodeX(b)
}

function normalizeStepDelays(steps: NovakStreamRevealStep[]): NovakStreamRevealStep[] {
  if (steps.length <= 2) return steps
  const rawTotal = steps.reduce((sum, step) => sum + step.delayMs, 0)
  if (rawTotal <= 0) return steps

  let targetTotal = rawTotal
  if (rawTotal > TARGET_MAX_DURATION_MS) {
    targetTotal = TARGET_MAX_DURATION_MS
  } else if (rawTotal < TARGET_MIN_DURATION_MS && steps.length >= 8) {
    targetTotal = Math.min(TARGET_IDEAL_DURATION_MS, TARGET_MIN_DURATION_MS)
  } else if (rawTotal > TARGET_IDEAL_DURATION_MS) {
    targetTotal = TARGET_IDEAL_DURATION_MS + (rawTotal - TARGET_IDEAL_DURATION_MS) * 0.4
  }

  const scale = targetTotal / rawTotal
  return steps.map((step) => {
    const minMs =
      step.kind === 'focus' || step.kind === 'root' ? 360 : step.kind === 'concept' ? 170 : 135
    const maxMs = step.kind === 'focus' || step.kind === 'root' ? 560 : 440
    const scaled = Math.round(step.delayMs * scale)
    return {
      ...step,
      delayMs: Math.max(minMs, Math.min(maxMs, scaled)),
    }
  })
}

/**
 * Pure topological planner turning a laid-out Novak concept map into a strict
 * top-down reveal sequence:
 * Focus Question -> Root -> (Edge -> Linking Phrase -> Edge -> Concept) wave-by-wave -> Cross-Links.
 *
 * Also supports direct concept-to-concept edges (no linking phrase) seamlessly.
 */
export function buildNovakStreamRevealPlan(
  nodes: DiagramNode[],
  connections: Connection[]
): NovakStreamRevealStep[] {
  const steps: NovakStreamRevealStep[] = []
  if (!nodes.length) return steps

  const nodeById = new Map<string, DiagramNode>()
  for (const node of nodes) {
    if (node.id) nodeById.set(node.id, node)
  }

  const focusNode = nodes.find((n) => isFocusQuestionNode(n))
  const phraseNodes = nodes.filter((n) => isLinkingPhraseNode(n))
  const conceptNodes = nodes.filter(
    (n) => !isFocusQuestionNode(n) && !isLinkingPhraseNode(n) && n.type !== 'boundary'
  )

  const rootNode =
    conceptNodes.find((n) => n.data?.novakRole === 'root') ??
    conceptNodes.find((n) => nodeLevel(n) === 0) ??
    [...conceptNodes].sort((a, b) => nodeY(a) - nodeY(b) || nodeX(a) - nodeX(b))[0]

  const revealedNodes = new Set<string>()
  const revealedEdges = new Set<string>()

  if (focusNode) {
    steps.push({ kind: 'focus', nodeIds: [focusNode.id], edgeIds: [], delayMs: 440 })
    revealedNodes.add(focusNode.id)
  }

  if (rootNode) {
    steps.push({ kind: 'root', nodeIds: [rootNode.id], edgeIds: [], delayMs: 480 })
    revealedNodes.add(rootNode.id)
  }

  // Index edges connected to each linking phrase and direct concept-to-concept edges.
  const phraseInEdges = new Map<string, Connection[]>()
  const phraseOutEdges = new Map<string, Connection[]>()
  const directOutEdges = new Map<string, Connection[]>()

  for (const conn of connections) {
    if (!conn.id) continue
    const src = nodeById.get(conn.source)
    const tgt = nodeById.get(conn.target)
    if (!src || !tgt) continue

    if (isLinkingPhraseNode(tgt)) {
      const list = phraseInEdges.get(tgt.id) ?? []
      list.push(conn)
      phraseInEdges.set(tgt.id, list)
    } else if (isLinkingPhraseNode(src)) {
      const list = phraseOutEdges.get(src.id) ?? []
      list.push(conn)
      phraseOutEdges.set(src.id, list)
    } else if (!isFocusQuestionNode(src) && !isFocusQuestionNode(tgt)) {
      const list = directOutEdges.get(src.id) ?? []
      list.push(conn)
      directOutEdges.set(src.id, list)
    }
  }

  // Sort each phrase's incoming & outgoing edges left-to-right for natural reading order.
  for (const list of phraseInEdges.values()) {
    list.sort((a, b) => {
      const na = nodeById.get(a.source)
      const nb = nodeById.get(b.source)
      return (na ? nodeX(na) : 0) - (nb ? nodeX(nb) : 0)
    })
  }
  for (const list of phraseOutEdges.values()) {
    list.sort((a, b) => {
      const na = nodeById.get(a.target)
      const nb = nodeById.get(b.target)
      return (na ? nodeX(na) : 0) - (nb ? nodeX(nb) : 0)
    })
  }
  for (const list of directOutEdges.values()) {
    list.sort((a, b) => {
      const na = nodeById.get(a.target)
      const nb = nodeById.get(b.target)
      return (na ? nodeX(na) : 0) - (nb ? nodeX(nb) : 0)
    })
  }

  const hierarchyPhrases = phraseNodes.filter((p) => !isCrossLinkPhraseNode(p))
  const crossLinkPhrases = phraseNodes
    .filter((p) => isCrossLinkPhraseNode(p))
    .sort((a, b) => nodeY(a) - nodeY(b) || nodeX(a) - nodeX(b))

  const getPhraseParentMinLevel = (phrase: DiagramNode): number => {
    const incoming = phraseInEdges.get(phrase.id) ?? []
    let minLvl = 99
    for (const edge of incoming) {
      const src = nodeById.get(edge.source)
      if (src) minLvl = Math.min(minLvl, nodeLevel(src))
    }
    return minLvl
  }

  const comparePhrasesTopDown = (a: DiagramNode, b: DiagramNode): number => {
    const lvlDiff = getPhraseParentMinLevel(a) - getPhraseParentMinLevel(b)
    if (lvlDiff !== 0) return lvlDiff
    const yBandDiff = Math.round(nodeY(a) / 56) - Math.round(nodeY(b) / 56)
    if (yBandDiff !== 0) return yBandDiff
    return nodeX(a) - nodeX(b)
  }

  // Wave-by-wave top-down hierarchy expansion.
  let progressed = true
  while (progressed) {
    progressed = false

    // 1. Find ready non-cross-link linking phrases whose parents are all revealed.
    const unrevealedPhrases = hierarchyPhrases.filter((p) => !revealedNodes.has(p.id))
    let readyPhrases = unrevealedPhrases.filter((p) => {
      const incoming = phraseInEdges.get(p.id) ?? []
      return incoming.length > 0 && incoming.every((e) => revealedNodes.has(e.source))
    })
    if (readyPhrases.length === 0) {
      // Relaxed check if a converging phrase has at least one revealed parent.
      readyPhrases = unrevealedPhrases.filter((p) => {
        const incoming = phraseInEdges.get(p.id) ?? []
        return incoming.some((e) => revealedNodes.has(e.source))
      })
    }

    if (readyPhrases.length > 0) {
      readyPhrases.sort(comparePhrasesTopDown)
      // Process only the shallowest available wave first so upper levels complete before lower ones.
      const waveLevel = getPhraseParentMinLevel(readyPhrases[0])
      const wavePhrases = readyPhrases.filter((p) => getPhraseParentMinLevel(p) === waveLevel)

      for (const phrase of wavePhrases) {
        if (revealedNodes.has(phrase.id)) continue
        const incoming = (phraseInEdges.get(phrase.id) ?? []).filter(
          (e) => !revealedEdges.has(e.id)
        )
        if (incoming.length > 0) {
          const edgeIds = incoming.map((e) => e.id)
          steps.push({ kind: 'edge', nodeIds: [], edgeIds, delayMs: 240 })
          for (const id of edgeIds) revealedEdges.add(id)
        }

        steps.push({ kind: 'linking_phrase', nodeIds: [phrase.id], edgeIds: [], delayMs: 190 })
        revealedNodes.add(phrase.id)

        const outgoing = (phraseOutEdges.get(phrase.id) ?? []).filter(
          (e) => !revealedEdges.has(e.id)
        )
        for (const outEdge of outgoing) {
          steps.push({ kind: 'edge', nodeIds: [], edgeIds: [outEdge.id], delayMs: 240 })
          revealedEdges.add(outEdge.id)
          if (!revealedNodes.has(outEdge.target) && nodeById.has(outEdge.target)) {
            steps.push({ kind: 'concept', nodeIds: [outEdge.target], edgeIds: [], delayMs: 230 })
            revealedNodes.add(outEdge.target)
          }
        }
        progressed = true
      }
      continue
    }

    // 2. Direct concept-to-concept hierarchy edges (supports future no-linking-phrase mode).
    const revealedConceptList = conceptNodes
      .filter((c) => revealedNodes.has(c.id))
      .sort(compareTopDownLeftToRight)
    const directCandidates: Array<{ edge: Connection; srcLevel: number; tgtNode: DiagramNode }> = []
    for (const src of revealedConceptList) {
      const outs = directOutEdges.get(src.id) ?? []
      for (const edge of outs) {
        if (revealedEdges.has(edge.id)) continue
        const tgt = nodeById.get(edge.target)
        if (!tgt) continue
        // Treat downward/same-level edges to unrevealed targets as hierarchy steps; save cross-links for last.
        if (!revealedNodes.has(tgt.id) && nodeLevel(tgt) >= nodeLevel(src)) {
          directCandidates.push({ edge, srcLevel: nodeLevel(src), tgtNode: tgt })
        }
      }
    }
    if (directCandidates.length > 0) {
      const minSrcLvl = Math.min(...directCandidates.map((c) => c.srcLevel))
      const waveDirect = directCandidates
        .filter((c) => c.srcLevel === minSrcLvl)
        .sort((a, b) => nodeX(a.tgtNode) - nodeX(b.tgtNode))
      for (const item of waveDirect) {
        if (revealedEdges.has(item.edge.id)) continue
        steps.push({ kind: 'edge', nodeIds: [], edgeIds: [item.edge.id], delayMs: 240 })
        revealedEdges.add(item.edge.id)
        if (!revealedNodes.has(item.tgtNode.id)) {
          steps.push({ kind: 'concept', nodeIds: [item.tgtNode.id], edgeIds: [], delayMs: 230 })
          revealedNodes.add(item.tgtNode.id)
        }
        progressed = true
      }
    }
  }

  // Reveal any remaining hierarchy concept nodes not reached from root (safety net).
  const remainingConcepts = conceptNodes
    .filter((c) => !revealedNodes.has(c.id))
    .sort(compareTopDownLeftToRight)
  for (const concept of remainingConcepts) {
    steps.push({ kind: 'concept', nodeIds: [concept.id], edgeIds: [], delayMs: 210 })
    revealedNodes.add(concept.id)
  }

  // Final wave: cross-branch cross-links (incoming curve -> phrase -> outgoing arrow curve).
  for (const phrase of crossLinkPhrases) {
    if (revealedNodes.has(phrase.id)) continue
    const incoming = (phraseInEdges.get(phrase.id) ?? []).filter((e) => !revealedEdges.has(e.id))
    if (incoming.length > 0) {
      const edgeIds = incoming.map((e) => e.id)
      steps.push({ kind: 'cross_link_edge', nodeIds: [], edgeIds, delayMs: 240 })
      for (const id of edgeIds) revealedEdges.add(id)
    }
    steps.push({ kind: 'cross_link_phrase', nodeIds: [phrase.id], edgeIds: [], delayMs: 190 })
    revealedNodes.add(phrase.id)
    const outgoing = (phraseOutEdges.get(phrase.id) ?? []).filter((e) => !revealedEdges.has(e.id))
    for (const outEdge of outgoing) {
      steps.push({ kind: 'cross_link_edge', nodeIds: [], edgeIds: [outEdge.id], delayMs: 250 })
      revealedEdges.add(outEdge.id)
    }
  }

  // Absolute completeness sweep: ensure 100% of nodes and edges are revealed.
  const leftoverNodes = nodes.filter((n) => n.id && !revealedNodes.has(n.id)).map((n) => n.id)
  if (leftoverNodes.length > 0) {
    steps.push({ kind: 'concept', nodeIds: leftoverNodes, edgeIds: [], delayMs: 180 })
    for (const id of leftoverNodes) revealedNodes.add(id)
  }
  const leftoverEdges = connections.filter((c) => c.id && !revealedEdges.has(c.id)).map((c) => c.id)
  if (leftoverEdges.length > 0) {
    steps.push({ kind: 'cross_link_edge', nodeIds: [], edgeIds: leftoverEdges, delayMs: 220 })
    for (const id of leftoverEdges) revealedEdges.add(id)
  }

  return normalizeStepDelays(steps)
}

// ---------------------------------------------------------------------------
// Module-level reactive playback state (zero cost when phase === 'idle')
// ---------------------------------------------------------------------------

const phase = ref<NovakStreamRevealPhase>('idle')
const isPaused = ref(false)
const revealedNodeIds = ref<Set<string>>(new Set())
const revealedEdgeIds = ref<Set<string>>(new Set())
const drawingEdgeIds = ref<Set<string>>(new Set())
const currentStepIndex = ref(0)
const totalSteps = ref(0)

let activePlan: NovakStreamRevealStep[] = []
let stepTimer: number | null = null
const edgeCleanupTimers = new Map<string, number>()
let preGenerationBackup: { data: DiagramData; title?: string } | null = null

function clearAllTimers(): void {
  if (stepTimer !== null) {
    window.clearTimeout(stepTimer)
    stepTimer = null
  }
  for (const timer of edgeCleanupTimers.values()) {
    window.clearTimeout(timer)
  }
  edgeCleanupTimers.clear()
}

function resolveFocusStyle(themeId: string | null | undefined): NodeStyle {
  const palette = resolveConceptMapThemePalette(themeId)
  if (!palette) return { ...NOVAK_FOCUS_BANNER_STYLE }
  return {
    ...NOVAK_FOCUS_BANNER_STYLE,
    backgroundColor: palette.topicBackgroundColor,
    borderColor: palette.topicBorderColor,
    textColor: palette.topicTextColor,
  }
}

function formatFocusBannerText(question: string, lang: LocaleCode): string {
  const cleaned = question.trim()
  const prefix = getConceptMapFocusQuestionPrefix(lang)
  if (cleaned.startsWith(prefix)) return cleaned
  return `${prefix}${cleaned}`
}

function cloneDiagramSnapshot(data: DiagramData | null | undefined): DiagramData | null {
  if (!data) return null
  try {
    return JSON.parse(JSON.stringify(data)) as DiagramData
  } catch {
    return null
  }
}

/**
 * Show only the Focus Question banner on the canvas immediately while backend
 * generation runs, saving a snapshot so cancellation/errors restore cleanly.
 */
export function beginConceptMapStreamGenerating(
  diagramStore: DiagramSession,
  question: string,
  lang: LocaleCode
): void {
  clearAllTimers()
  activePlan = []
  isPaused.value = false
  revealedNodeIds.value = new Set()
  revealedEdgeIds.value = new Set()
  drawingEdgeIds.value = new Set()
  currentStepIndex.value = 0
  totalSteps.value = 0

  const backupData = cloneDiagramSnapshot(diagramStore.data)
  preGenerationBackup = backupData ? { data: backupData } : null

  const activeThemeId = diagramStore.data?._mindmap_theme ?? DEFAULT_MIND_MAP_THEME_ID
  const bannerLabel = formatFocusBannerText(question, lang)
  const focusNode: DiagramNode = {
    id: 'focus-question',
    type: 'topic',
    text: bannerLabel,
    position: { ...STREAM_FOCUS_INITIAL_POS },
    style: resolveFocusStyle(activeThemeId),
    data: { novakRole: 'focus_question' },
  }

  diagramStore.setLearningSheetShowAnswers(false)
  diagramStore.clearLearningSheetPreservation()
  diagramStore.updateDiagram({
    type: 'concept_map',
    data: {
      type: 'concept_map',
      nodes: [focusNode],
      connections: [],
      focus_question: question.trim(),
      _mindmap_theme: activeThemeId,
      is_learning_sheet: false,
      isLearningSheet: false,
    },
  })
  diagramStore.setLearningSheetMode(false)
  diagramStore.clearSelection()
  diagramStore.clearNodeDimensions()

  phase.value = 'generating'

  void nextTick(() => {
    eventBus.emit('view:fit_to_nodes_requested', {
      nodeIds: [focusNode.id],
      animate: true,
      duration: 280,
      maxZoom: 1.15,
      padding: 0.35,
      topRatio: 0.14,
      userInitiated: true,
    })
  })
}

/** Restore the pre-generation canvas when streaming generation is cancelled or errors. */
export function abortConceptMapStreamGenerating(diagramStore: DiagramSession): void {
  clearAllTimers()
  activePlan = []
  phase.value = 'idle'
  isPaused.value = false
  revealedNodeIds.value = new Set()
  revealedEdgeIds.value = new Set()
  drawingEdgeIds.value = new Set()
  currentStepIndex.value = 0
  totalSteps.value = 0

  if (preGenerationBackup) {
    const restoreData = preGenerationBackup.data
    preGenerationBackup = null
    diagramStore.updateDiagram({ type: 'concept_map', data: restoreData })
  }
}

function applyStep(step: NovakStreamRevealStep): void {
  if (step.nodeIds.length > 0) {
    const nextNodes = new Set(revealedNodeIds.value)
    for (const id of step.nodeIds) nextNodes.add(id)
    revealedNodeIds.value = nextNodes
  }
  if (step.edgeIds.length > 0) {
    const nextEdges = new Set(revealedEdgeIds.value)
    const nextDrawing = new Set(drawingEdgeIds.value)
    for (const id of step.edgeIds) {
      nextEdges.add(id)
      nextDrawing.add(id)
      const prevTimer = edgeCleanupTimers.get(id)
      if (prevTimer !== undefined) window.clearTimeout(prevTimer)
      const cleanupTimer = window.setTimeout(() => {
        edgeCleanupTimers.delete(id)
        if (!drawingEdgeIds.value.has(id)) return
        const pruned = new Set(drawingEdgeIds.value)
        pruned.delete(id)
        drawingEdgeIds.value = pruned
      }, EDGE_DRAW_ANIMATION_MS)
      edgeCleanupTimers.set(id, cleanupTimer)
    }
    revealedEdgeIds.value = nextEdges
    drawingEdgeIds.value = nextDrawing
  }
}

function finishStreamReveal(): void {
  clearAllTimers()
  activePlan = []
  phase.value = 'idle'
  isPaused.value = false
  revealedNodeIds.value = new Set()
  revealedEdgeIds.value = new Set()
  drawingEdgeIds.value = new Set()
  currentStepIndex.value = 0
  totalSteps.value = 0
  preGenerationBackup = null
}

function scheduleNextStep(delayMs: number): void {
  if (phase.value !== 'revealing' || isPaused.value) return
  if (currentStepIndex.value >= activePlan.length) {
    // Wait briefly for the final edge/node transition before clearing reveal mode.
    stepTimer = window.setTimeout(() => {
      stepTimer = null
      finishStreamReveal()
    }, EDGE_DRAW_ANIMATION_MS)
    return
  }

  stepTimer = window.setTimeout(() => {
    stepTimer = null
    if (phase.value !== 'revealing' || isPaused.value) return
    const step = activePlan[currentStepIndex.value]
    if (!step) {
      finishStreamReveal()
      return
    }
    applyStep(step)
    currentStepIndex.value += 1
    scheduleNextStep(step.delayMs)
  }, delayMs)
}

/**
 * Prepare hidden state BEFORE `diagramStore.loadFromSpec(...)` mounts the full spec,
 * preventing any single-frame flash of unrevealed nodes or edges.
 */
export function prepareConceptMapStreamReveal(spec: Record<string, unknown>): boolean {
  const nodes = Array.isArray(spec.nodes) ? (spec.nodes as DiagramNode[]) : []
  const connections = Array.isArray(spec.connections) ? (spec.connections as Connection[]) : []
  const plan = buildNovakStreamRevealPlan(nodes, connections)
  if (plan.length <= 1) {
    finishStreamReveal()
    return false
  }

  clearAllTimers()
  preGenerationBackup = null
  activePlan = plan
  totalSteps.value = plan.length
  isPaused.value = false
  revealedEdgeIds.value = new Set()
  drawingEdgeIds.value = new Set()

  // Keep Focus Question visible immediately so there's zero blink from the generating state.
  const firstStep = plan[0]
  if (firstStep && firstStep.kind === 'focus') {
    revealedNodeIds.value = new Set(firstStep.nodeIds)
    currentStepIndex.value = 1
  } else {
    revealedNodeIds.value = new Set()
    currentStepIndex.value = 0
  }

  phase.value = 'revealing'
  return true
}

/** Kick off the timed top-down reveal once `loadFromSpec` has mounted and fitted the canvas. */
export function startConceptMapStreamRevealPlayback(): void {
  if (phase.value !== 'revealing' || activePlan.length === 0) return
  // Give Vue Flow + applyNovakMeasuredOverlapGuard + fitView (350ms) time to settle smoothly.
  scheduleNextStep(ANIMATION.FIT_VIEWPORT_DELAY + 90)
}

export function togglePauseConceptMapStreamReveal(): void {
  if (phase.value !== 'revealing') return
  isPaused.value = !isPaused.value
  if (isPaused.value) {
    if (stepTimer !== null) {
      window.clearTimeout(stepTimer)
      stepTimer = null
    }
  } else {
    scheduleNextStep(80)
  }
}

export function skipConceptMapStreamReveal(): void {
  if (phase.value !== 'revealing') return
  finishStreamReveal()
}

export function resetConceptMapStreamReveal(): void {
  finishStreamReveal()
}

export function useNovakConceptMapStreamReveal() {
  const isActive = computed(() => phase.value !== 'idle')
  const isGenerating = computed(() => phase.value === 'generating')
  const isRevealing = computed(() => phase.value === 'revealing')
  const progressPercent = computed(() => {
    if (phase.value !== 'revealing' || totalSteps.value <= 0) return 0
    return Math.min(100, Math.round((currentStepIndex.value / totalSteps.value) * 100))
  })

  function isNodeHidden(nodeId: string): boolean {
    return phase.value === 'revealing' && !revealedNodeIds.value.has(nodeId)
  }

  function isNodeRevealing(nodeId: string): boolean {
    return phase.value === 'revealing' && revealedNodeIds.value.has(nodeId)
  }

  function isFocusThinking(nodeId: string): boolean {
    return phase.value === 'generating' && nodeId === 'focus-question'
  }

  function isEdgeHidden(edgeId: string): boolean {
    return phase.value === 'revealing' && !revealedEdgeIds.value.has(edgeId)
  }

  function isEdgeDrawing(edgeId: string): boolean {
    return phase.value === 'revealing' && drawingEdgeIds.value.has(edgeId)
  }

  return {
    phase,
    isActive,
    isGenerating,
    isRevealing,
    isPaused,
    currentStepIndex,
    totalSteps,
    progressPercent,
    isNodeHidden,
    isNodeRevealing,
    isFocusThinking,
    isEdgeHidden,
    isEdgeDrawing,
    togglePause: togglePauseConceptMapStreamReveal,
    skipReveal: skipConceptMapStreamReveal,
    reset: resetConceptMapStreamReveal,
  }
}
