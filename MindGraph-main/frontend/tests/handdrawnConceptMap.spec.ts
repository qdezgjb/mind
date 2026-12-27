import { nextTick } from 'vue'

import { createPinia, setActivePinia } from 'pinia'

import { beforeEach, describe, expect, it, vi } from 'vitest'

import { eventBus } from '@/composables/core/useEventBus'
import {
  advanceHanddrawnGuideToCreateNode,
  advanceHanddrawnGuideToDragConnect,
  advanceHanddrawnGuideToFreeCreate,
  applyHanddrawnFocusQuestion,
  clearCanvasForHanddrawnConceptMap,
  closeHanddrawnFocusPrompt,
  computeHanddrawnClusterCardLayout,
  computeHanddrawnCreateNodeTargetRect,
  computeHanddrawnPromptLayout,
  createBranchConceptFromLinkingPhrase,
  findFirstNonFocusConceptNode,
  focusHanddrawnFocusQuestionNode,
  hasConnectedConceptMapNodes,
  hasNonFocusConceptMapNode,
  openHanddrawnFocusPrompt,
  useHanddrawnFocusPrompt,
} from '@/composables/novakConceptMap/useHanddrawnConceptMap'
import { getMindMapThemeById } from '@/config/mindMapThemes'
import { loadLocaleMessages } from '@/i18n'
import { useDiagramStore } from '@/stores/diagram'
import {
  getConceptMapFocusQuestionEditableSplit,
  getConceptMapFocusQuestionEmptyLabel,
  resolveConceptMapFocusQuestionLocale,
  stripConceptMapFocusQuestionPrefix,
} from '@/stores/diagram/diagramDefaultLabels'

describe('hand-drawn concept map canvas reset and direct focus-question editing', () => {
  beforeEach(async () => {
    if (typeof window !== 'undefined' && typeof window.matchMedia !== 'function') {
      Object.defineProperty(window, 'matchMedia', {
        writable: true,
        value: vi.fn().mockImplementation((query: string) => ({
          matches: false,
          media: query,
          onchange: null,
          addListener: vi.fn(),
          removeListener: vi.fn(),
          addEventListener: vi.fn(),
          removeEventListener: vi.fn(),
          dispatchEvent: vi.fn(),
        })),
      })
    }
    setActivePinia(createPinia())
    closeHanddrawnFocusPrompt()
    await loadLocaleMessages('zh')
    await loadLocaleMessages('en')
  })

  it('parses bare empty focus-question labels without duplicating the prefix', () => {
    expect(getConceptMapFocusQuestionEmptyLabel('zh')).toBe('焦点问题')
    expect(getConceptMapFocusQuestionEmptyLabel('en')).toBe('Focus question')

    expect(stripConceptMapFocusQuestionPrefix('焦点问题')).toBe('')
    expect(stripConceptMapFocusQuestionPrefix('焦点问题：')).toBe('')
    expect(stripConceptMapFocusQuestionPrefix('焦点问题:')).toBe('')
    expect(stripConceptMapFocusQuestionPrefix('焦點問題')).toBe('')
    expect(stripConceptMapFocusQuestionPrefix('Focus question')).toBe('')
    expect(stripConceptMapFocusQuestionPrefix('Focus question: Seasons?')).toBe('Seasons?')
    expect(stripConceptMapFocusQuestionPrefix('焦点问题：为什么会有四季变化？')).toBe(
      '为什么会有四季变化？'
    )
    expect(stripConceptMapFocusQuestionPrefix('焦点问题在教学中的作用')).toBe(
      '焦点问题在教学中的作用'
    )

    const splitZh = getConceptMapFocusQuestionEditableSplit('焦点问题', 'zh')
    expect(splitZh.prefix).toBe('焦点问题：')
    expect(splitZh.body).toBe('')

    const splitEn = getConceptMapFocusQuestionEditableSplit('Focus question', 'en')
    expect(splitEn.prefix).toBe('Focus question: ')
    expect(splitEn.body).toBe('')

    // Under Chinese UI, English focus questions still render with English 'Focus question: ' prefix.
    const splitEnUnderZhUi = getConceptMapFocusQuestionEditableSplit(
      'Focus question: What is the historical significance of the Xinhai Revolution?',
      'zh',
      'en'
    )
    expect(splitEnUnderZhUi.prefix).toBe('Focus question: ')
    expect(splitEnUnderZhUi.body).toBe(
      'What is the historical significance of the Xinhai Revolution?'
    )

    // Mixed Chinese + English keeps Chinese prefix; pure English switches to 'en'.
    expect(resolveConceptMapFocusQuestionLocale('Transformer 架构是如何工作的？', 'zh')).toBe('zh')
    expect(resolveConceptMapFocusQuestionLocale('How does photosynthesis work?', 'zh')).toBe('en')
    expect(resolveConceptMapFocusQuestionLocale('Focus question', 'zh')).toBe('en')
    expect(resolveConceptMapFocusQuestionLocale('焦点问题', 'zh', 'en')).toBe('en')
  })

  it('clears the canvas keeping only an empty focus-question box, preserves theme, and supports undo', async () => {
    const store = useDiagramStore()
    store.loadDefaultTemplate('concept_map')
    expect(store.data?.nodes.length).toBeGreaterThan(2)
    expect(store.data?.connections.length).toBeGreaterThan(0)

    const originalNodeCount = store.data?.nodes.length ?? 0
    if (store.data) {
      store.data._mindmap_theme = 'vibrantGreen'
    }
    store.selectNodes('c1')
    store.setLearningSheetMode(true)

    const fitSpy = vi.fn()
    eventBus.on('view:fit_to_nodes_requested', fitSpy)

    const focusNode = clearCanvasForHanddrawnConceptMap(store, 'zh')
    await nextTick()

    eventBus.off('view:fit_to_nodes_requested', fitSpy)

    expect(store.data?.nodes).toHaveLength(1)
    expect(store.data?.connections).toHaveLength(0)
    expect(store.data?.nodes[0].id).toBe(focusNode.id)
    expect(store.data?.nodes[0].type).toBe('topic')
    expect(store.data?.nodes[0].text).toBe('焦点问题')
    expect(store.data?.nodes[0].data?.novakRole).toBe('focus_question')
    expect(store.data?.focus_question).toBe('')
    expect(store.isLearningSheet).toBe(false)
    expect(store.selectedNodes).toEqual([])
    expect(store.title).toBe('焦点问题')
    expect(fitSpy).toHaveBeenCalledTimes(1)
    expect(fitSpy).toHaveBeenCalledWith(
      expect.objectContaining({
        nodeIds: [focusNode.id],
        maxZoom: 1.15,
        topRatio: 0.14,
      })
    )

    const greenTheme = getMindMapThemeById('vibrantGreen')
    expect(store.data?._mindmap_theme).toBe('vibrantGreen')
    expect(store.data?.nodes[0].style?.backgroundColor).toBe(greenTheme.topicBackgroundColor)
    expect(store.data?.nodes[0].style?.borderColor).toBe(greenTheme.topicBorderColor)
    expect(store.data?.nodes[0].style?.textColor).toBe(greenTheme.topicTextColor)

    // Undo restores the previous canvas cleanly.
    expect(store.canUndo).toBe(true)
    store.undo()
    expect(store.data?.nodes.length).toBe(originalNodeCount)
  })

  it('opens the left prompt, focuses inline canvas editing, and syncs inline edits to focus_question', () => {
    const store = useDiagramStore()
    store.loadDefaultTemplate('concept_map')
    const focusNode = clearCanvasForHanddrawnConceptMap(store, 'zh')

    const prompt = useHanddrawnFocusPrompt()
    expect(prompt.isOpen.value).toBe(false)

    openHanddrawnFocusPrompt(focusNode.id)
    expect(prompt.isOpen.value).toBe(true)
    expect(prompt.focusNodeId.value).toBe(focusNode.id)

    const editSpy = vi.fn()
    eventBus.on('node:edit_requested', editSpy)

    const focused = focusHanddrawnFocusQuestionNode(store, focusNode.id)
    eventBus.off('node:edit_requested', editSpy)

    expect(focused).toBe(true)
    expect(store.selectedNodes).toEqual([focusNode.id])
    expect(editSpy).toHaveBeenCalledWith({ nodeId: focusNode.id })

    // Direct inline edit on the canvas focus-question box updates focus_question metadata without prefix.
    store.updateNode(focusNode.id, { text: '焦点问题：植物如何进行光合作用？' })
    expect(store.data?.nodes[0].text).toBe('焦点问题：植物如何进行光合作用？')
    expect(store.data?.focus_question).toBe('植物如何进行光合作用？')

    closeHanddrawnFocusPrompt()
    expect(prompt.isOpen.value).toBe(false)
    expect(prompt.focusNodeId.value).toBeNull()
  })

  it('applies a focus question cleanly and strips duplicate prefixes', () => {
    const store = useDiagramStore()
    store.loadDefaultTemplate('concept_map')
    clearCanvasForHanddrawnConceptMap(store, 'zh')

    expect(applyHanddrawnFocusQuestion(store, '   ', 'zh')).toBe(false)
    expect(applyHanddrawnFocusQuestion(store, '焦点问题：', 'zh')).toBe(false)
    expect(store.data?.nodes[0].text).toBe('焦点问题')

    expect(applyHanddrawnFocusQuestion(store, '光合作用如何将光能转化为化学能？', 'zh')).toBe(true)
    expect(store.data?.nodes).toHaveLength(1)
    expect(store.data?.nodes[0].text).toBe('焦点问题：光合作用如何将光能转化为化学能？')
    expect(store.data?.focus_question).toBe('光合作用如何将光能转化为化学能？')
    expect(store.title).toBe('焦点问题：光合作用如何将光能转化为化学能？')

    expect(applyHanddrawnFocusQuestion(store, '焦点问题：细胞呼吸的过程是什么？', 'zh')).toBe(true)
    expect(store.data?.nodes[0].text).toBe('焦点问题：细胞呼吸的过程是什么？')
    expect(store.data?.focus_question).toBe('细胞呼吸的过程是什么？')

    // English input under Chinese UI formats with English 'Focus question: ' prefix.
    expect(applyHanddrawnFocusQuestion(store, 'Why do we have seasons on Earth?', 'zh')).toBe(true)
    expect(store.data?.nodes[0].text).toBe('Focus question: Why do we have seasons on Earth?')
    expect(store.data?.focus_question).toBe('Why do we have seasons on Earth?')
  })

  it('anchors the prompt card directly beside the focus box with a curved arrow and flips when near left edge', () => {
    const leftLayout = computeHanddrawnPromptLayout({
      nodeRect: { left: 600, top: 120, width: 180, height: 48 },
      containerSize: { width: 1400, height: 900 },
      cardSize: { width: 246, height: 100 },
    })

    expect(leftLayout.side).toBe('left')
    expect(leftLayout.cardLeft).toBe(600 - 76 - 246)
    expect(leftLayout.showArrow).toBe(true)
    expect(leftLayout.tipAngleDeg).toBeLessThan(0)
    expect(leftLayout.tipAngleDeg).toBeGreaterThan(-30)
    expect(leftLayout.anchorPoint.x).toBe(leftLayout.cardLeft + 246)
    expect(leftLayout.tipPoint.x).toBe(600 - 11)
    expect(leftLayout.tipPoint.y).toBe(144)
    expect(leftLayout.arrowPath).toMatch(/^M [\d.-]+ [\d.-]+ C /)

    // When focus box is pushed near the left edge, flip gracefully to its right side.
    const flippedLayout = computeHanddrawnPromptLayout({
      nodeRect: { left: 80, top: 120, width: 180, height: 48 },
      containerSize: { width: 1400, height: 900 },
      cardSize: { width: 246, height: 100 },
    })

    expect(flippedLayout.side).toBe('right')
    expect(flippedLayout.cardLeft).toBe(80 + 180 + 76)
    expect(flippedLayout.showArrow).toBe(true)
    expect(Math.abs(flippedLayout.tipAngleDeg)).toBeGreaterThan(150)
    expect(flippedLayout.tipPoint.x).toBe(80 + 180 + 11)
  })

  it('transitions from Step 1 to Step 2 and computes the blank-canvas target zone below the focus box', () => {
    const store = useDiagramStore()
    store.loadDefaultTemplate('concept_map')
    const focusNode = clearCanvasForHanddrawnConceptMap(store, 'zh')

    const prompt = useHanddrawnFocusPrompt()
    openHanddrawnFocusPrompt(focusNode.id)
    expect(prompt.isOpen.value).toBe(true)
    expect(prompt.step.value).toBe('focus_question')
    expect(hasNonFocusConceptMapNode(store.data?.nodes, focusNode.id)).toBe(false)

    // Advancing after finishing focus-question input switches to Step 2.
    advanceHanddrawnGuideToCreateNode()
    expect(prompt.isOpen.value).toBe(true)
    expect(prompt.step.value).toBe('create_node')

    // Target zone sits horizontally centered below the focus box.
    const focusRect = { left: 600, top: 120, width: 220, height: 48 }
    const targetZone = computeHanddrawnCreateNodeTargetRect({
      focusNodeRect: focusRect,
      containerSize: { width: 1400, height: 900 },
    })
    expect(targetZone.left + targetZone.width / 2).toBe(focusRect.left + focusRect.width / 2)
    expect(targetZone.top).toBe(focusRect.top + focusRect.height + 92)

    // Adding a concept node via double-click satisfies Step 2 detection.
    store.addNode({
      id: '',
      text: '新概念',
      type: 'branch',
      position: { x: 400, y: 200 },
    })
    expect(hasNonFocusConceptMapNode(store.data?.nodes, focusNode.id)).toBe(true)

    closeHanddrawnFocusPrompt()
    expect(prompt.isOpen.value).toBe(false)
    expect(prompt.step.value).toBe('focus_question')
  })

  it('transitions to Step 3, aims the arrow at the drag handle, and detects bipartite or direct links', () => {
    const store = useDiagramStore()
    store.loadDefaultTemplate('concept_map')
    const focusNode = clearCanvasForHanddrawnConceptMap(store, 'zh')

    const prompt = useHanddrawnFocusPrompt()
    openHanddrawnFocusPrompt(focusNode.id)
    advanceHanddrawnGuideToCreateNode()

    store.addNode({
      id: 'c-first',
      text: '辛亥革命',
      type: 'branch',
      position: { x: 400, y: 200 },
    })
    const created = findFirstNonFocusConceptNode(store.data?.nodes, focusNode.id)
    expect(created?.id).toBe('c-first')

    advanceHanddrawnGuideToDragConnect('c-first')
    expect(prompt.step.value).toBe('drag_connect')
    expect(prompt.targetConceptNodeId.value).toBe('c-first')

    // Arrow locks onto the drag handle above the selected node while the card stays beside the node.
    const nodeRect = { left: 600, top: 260, width: 140, height: 44 }
    const handleRect = { left: 660, top: 238, width: 20, height: 20 }
    const handleLayout = computeHanddrawnPromptLayout({
      nodeRect,
      arrowTargetRect: handleRect,
      containerSize: { width: 1400, height: 900 },
      cardSize: { width: 252, height: 104 },
    })
    expect(handleLayout.side).toBe('left')
    expect(handleLayout.cardLeft).toBe(600 - 76 - 252)
    expect(handleLayout.tipPoint.x).toBe(660 - 11)
    expect(handleLayout.tipPoint.y).toBe(248)

    // Unconnected second node does NOT complete Step 3.
    store.addNode({
      id: 'c-second',
      text: '民主共和',
      type: 'branch',
      position: { x: 400, y: 340 },
    })
    expect(
      hasConnectedConceptMapNodes(store.data?.nodes, store.data?.connections, focusNode.id)
    ).toBe(false)

    // Standard bipartite drag (concept -> linking_phrase -> concept) completes Step 3.
    store.addNode({
      id: 'lp-1',
      text: '推动',
      type: 'linking_phrase',
      position: { x: 410, y: 270 },
      data: { novakRole: 'linking_phrase' },
    })
    store.addConnection('c-first', 'lp-1', '', { arrowheadDirection: 'none' })
    store.addConnection('lp-1', 'c-second', '', { arrowheadDirection: 'target' })
    expect(
      hasConnectedConceptMapNodes(store.data?.nodes, store.data?.connections, focusNode.id)
    ).toBe(true)

    // Direct Ctrl+drag link (concept -> concept) also completes Step 3.
    expect(
      hasConnectedConceptMapNodes(
        [
          focusNode,
          { id: 'c1', text: 'A', type: 'branch' },
          { id: 'c2', text: 'B', type: 'branch' },
        ],
        [{ id: 'e-direct', source: 'c1', target: 'c2', noLinkingPhrase: true }],
        focusNode.id
      )
    ).toBe(true)

    // Step 3 completion advances to Step 4 ('free_create') and anchors beside the node cluster.
    advanceHanddrawnGuideToFreeCreate()
    expect(prompt.isOpen.value).toBe(true)
    expect(prompt.step.value).toBe('free_create')
    expect(prompt.targetConceptNodeId.value).toBeNull()

    const finaleLeft = computeHanddrawnClusterCardLayout({
      clusterRect: { left: 560, top: 240, width: 220, height: 180 },
      containerSize: { width: 1400, height: 900 },
      cardSize: { width: 286, height: 178 },
    })
    expect(finaleLeft.side).toBe('left')
    expect(finaleLeft.cardLeft).toBe(560 - 36 - 286)
    expect(finaleLeft.showArrow).toBe(false)

    // Flips cleanly to the right side of the cluster when the cluster is near the left edge.
    const finaleRight = computeHanddrawnClusterCardLayout({
      clusterRect: { left: 80, top: 240, width: 220, height: 180 },
      containerSize: { width: 1400, height: 900 },
      cardSize: { width: 286, height: 178 },
    })
    expect(finaleRight.side).toBe('right')
    expect(finaleRight.cardLeft).toBe(80 + 220 + 36)

    closeHanddrawnFocusPrompt()
    expect(prompt.isOpen.value).toBe(false)
    expect(prompt.step.value).toBe('focus_question')
  })

  it('forks a new branched concept node directly from a linking phrase without overlapping siblings', async () => {
    const store = useDiagramStore()
    store.loadDefaultTemplate('concept_map')
    clearCanvasForHanddrawnConceptMap(store, 'zh')

    store.addNode({
      id: 'c-parent',
      text: '辛亥革命',
      type: 'branch',
      position: { x: 400, y: 120 },
    })
    store.addNode({
      id: 'lp-branch',
      text: '包含',
      type: 'linking_phrase',
      position: { x: 410, y: 210 },
      data: { novakRole: 'linking_phrase' },
    })
    store.addNode({
      id: 'c-child-1',
      text: '政治变革',
      type: 'branch',
      position: { x: 380, y: 310 },
    })
    store.addConnection('c-parent', 'lp-branch', '', {
      arrowheadDirection: 'none',
      arrowheadLocked: true,
    })
    store.addConnection('lp-branch', 'c-child-1', '', {
      arrowheadDirection: 'target',
      arrowheadLocked: true,
    })

    // Non-linking-phrase nodes return null cleanly.
    expect(createBranchConceptFromLinkingPhrase(store, 'c-parent', '新概念')).toBeNull()

    const editSpy = vi.fn()
    eventBus.on('node:edit_requested', editSpy)

    const branchedId = createBranchConceptFromLinkingPhrase(store, 'lp-branch', '新概念')
    await nextTick()
    eventBus.off('node:edit_requested', editSpy)

    expect(branchedId).toBeTruthy()
    const branchedNode = store.data?.nodes.find((n) => n.id === branchedId)
    expect(branchedNode?.type).toBe('branch')
    expect(branchedNode?.text).toBe('新概念')
    // Placed to the right of existing sibling c-child-1 at the same row.
    expect((branchedNode?.position?.x ?? 0) > 480).toBe(true)
    expect(branchedNode?.position?.y).toBe(310)

    const branchEdge = store.data?.connections.find(
      (c) => c.source === 'lp-branch' && c.target === branchedId
    )
    expect(branchEdge).toBeDefined()
    expect(branchEdge?.arrowheadDirection).toBe('target')
    expect(store.selectedNodes).toEqual([branchedId])
    expect(editSpy).toHaveBeenCalledWith({ nodeId: branchedId })
  })
})
