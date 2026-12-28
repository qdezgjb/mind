/**
 * Causal Loop Diagram (CLD) canvas state, display presets, spotlight interaction,
 * drag-to-connect creation, and real-time client-side Johnson cycle detection +
 * mathematical R/B loop parity lock.
 */
import { computed, ref } from 'vue'

import { resolvePaintDiagramSession } from '@/composables/diagram/useDiagramSession'
import type { Connection, DiagramNode } from '@/types'

export type CldNodeStylePreset = 'kumu_card' | 'vensim_borderless'
export type CldPolarityDisplayMode = 'plus_minus' | 'same_opposite'
export type CldLoopBadgeStyle = 'rb' | 'plus_minus' | 'metaphor_icons'
export type CldDelayType = 'none' | 'physical' | 'transactional' | 'informational' | 'perceptual'
export type CldVariableRole = 'core' | 'endogenous' | 'exogenous'

export interface CldDragLinkState {
  sourceNodeId: string
  startX: number
  startY: number
  cursorX: number
  cursorY: number
  targetNodeId: string | null
}

const nodeStylePreset = ref<CldNodeStylePreset>('kumu_card')
const polarityDisplayMode = ref<CldPolarityDisplayMode>('plus_minus')
const loopBadgeStyle = ref<CldLoopBadgeStyle>('rb')
const hoveredLoopId = ref<string | null>(null)
const pinnedLoopId = ref<string | null>(null)
const dragLinkState = ref<CldDragLinkState | null>(null)

export const CLD_POSITIVE_COLOR = '#3B5BDB'
export const CLD_NEGATIVE_COLOR = '#E11D48'

export const DELAY_TYPE_LABELS: Record<CldDelayType, { zh: string; en: string }> = {
  none: { zh: '无延迟', en: 'No delay' },
  physical: { zh: '物理滞延', en: 'Physical' },
  transactional: { zh: '流程滞延', en: 'Transactional' },
  informational: { zh: '信息滞延', en: 'Informational' },
  perceptual: { zh: '感知滞延', en: 'Perceptual' },
}

export const activeSpotlightLoopId = computed(() => pinnedLoopId.value || hoveredLoopId.value)

export function syncCldDisplayPrefsFromSpec(spec: Record<string, unknown> | null | undefined): void {
  if (!spec) return
  const preset = spec.cld_node_style_preset
  if (preset === 'kumu_card' || preset === 'vensim_borderless') {
    nodeStylePreset.value = preset
  }
  const pol = spec.cld_polarity_mode
  if (pol === 'plus_minus' || pol === 'same_opposite') {
    polarityDisplayMode.value = pol
  }
  const badge = spec.cld_loop_badge_style
  if (badge === 'rb' || badge === 'plus_minus' || badge === 'metaphor_icons') {
    loopBadgeStyle.value = badge
  }
}

export function setCldNodeStylePreset(preset: CldNodeStylePreset): void {
  nodeStylePreset.value = preset
  const store = resolvePaintDiagramSession()
  if (store.data) {
    ;(store.data as unknown as Record<string, unknown>).cld_node_style_preset = preset
    store.pushHistory('Change CLD node style')
  }
}

export function setCldPolarityDisplayMode(mode: CldPolarityDisplayMode): void {
  polarityDisplayMode.value = mode
  const store = resolvePaintDiagramSession()
  if (store.data) {
    ;(store.data as unknown as Record<string, unknown>).cld_polarity_mode = mode
    store.pushHistory('Change CLD polarity notation')
  }
}

export function setCldLoopBadgeStyle(style: CldLoopBadgeStyle): void {
  loopBadgeStyle.value = style
  const store = resolvePaintDiagramSession()
  if (store.data) {
    ;(store.data as unknown as Record<string, unknown>).cld_loop_badge_style = style
    store.pushHistory('Change CLD loop badge style')
  }
}

export function setHoveredCldLoop(loopId: string | null): void {
  hoveredLoopId.value = loopId
}

export function togglePinnedCldLoop(loopId: string): void {
  pinnedLoopId.value = pinnedLoopId.value === loopId ? null : loopId
}

export function clearCldSpotlight(): void {
  hoveredLoopId.value = null
  pinnedLoopId.value = null
}

function canonicalCycleKey(nodeIds: string[]): string {
  if (!nodeIds.length) return ''
  let minIdx = 0
  for (let i = 1; i < nodeIds.length; i++) {
    if (nodeIds[i] < nodeIds[minIdx]) minIdx = i
  }
  return [...nodeIds.slice(minIdx), ...nodeIds.slice(0, minIdx)].join('->')
}

function findElementaryCycles(
  nodeIds: string[],
  connections: Connection[],
  maxLength = 7,
  maxCycles = 32
): string[][] {
  const valid = new Set(nodeIds)
  const adj = new Map<string, string[]>()
  for (const conn of connections) {
    if (valid.has(conn.source) && valid.has(conn.target) && conn.source !== conn.target) {
      const list = adj.get(conn.source) ?? []
      if (!list.includes(conn.target)) list.push(conn.target)
      adj.set(conn.source, list)
    }
  }

  const ordered = [...valid].sort()
  const rank = new Map<string, number>()
  ordered.forEach((id, idx) => rank.set(id, idx))

  const cycles: string[][] = []
  for (const start of ordered) {
    const startRank = rank.get(start) ?? 0
    const path = [start]
    const visited = new Set<string>([start])

    const dfs = (curr: string) => {
      if (cycles.length >= maxCycles) return
      const neighbors = (adj.get(curr) ?? []).slice().sort()
      for (const nxt of neighbors) {
        if (nxt === start && path.length >= 2) {
          cycles.push([...path])
          continue
        }
        if ((rank.get(nxt) ?? -1) <= startRank) continue
        if (visited.has(nxt) || path.length >= maxLength) continue
        visited.add(nxt)
        path.push(nxt)
        dfs(nxt)
        path.pop()
        visited.delete(nxt)
      }
    }
    dfs(start)
    if (cycles.length >= maxCycles) break
  }

  cycles.sort((a, b) => a.length - b.length || canonicalCycleKey(a).localeCompare(canonicalCycleKey(b)))
  return cycles
}

function shoelaceDirection(points: Array<{ x: number; y: number }>): 'clockwise' | 'counterclockwise' {
  if (points.length <= 2) return 'clockwise'
  let area2 = 0
  for (let i = 0; i < points.length; i++) {
    const p1 = points[i]
    const p2 = points[(i + 1) % points.length]
    area2 += p1.x * p2.y - p2.x * p1.y
  }
  return area2 >= 0 ? 'clockwise' : 'counterclockwise'
}

function buildWalkStory(
  nodeIds: string[],
  edgeList: Connection[],
  labelById: Map<string, string>,
  loopType: 'R' | 'B',
  isZh: boolean
): string {
  if (!nodeIds.length || !edgeList.length) return ''
  let dir = 1
  const parts: string[] = [`${labelById.get(nodeIds[0]) ?? nodeIds[0]}↑`]
  for (const conn of edgeList) {
    if (conn.polarity === '-') dir = -dir
    const arrow = dir > 0 ? '↑' : '↓'
    const delayTag = conn.hasDelay ? (isZh ? '(延迟)' : '(delay)') : ''
    parts.push(`${delayTag}${labelById.get(conn.target) ?? conn.target}${arrow}`)
  }
  if (isZh) {
    const kind = loopType === 'R' ? '自我放大（增强回路）' : '反向制约趋稳（调节回路）'
    return `沿回路推演：${parts.join(' → ')}，形成${kind}。`
  }
  const kind = loopType === 'R' ? 'reinforcing feedback' : 'balancing feedback'
  return `Walk the loop: ${parts.join(' -> ')}, forming ${kind}.`
}

/**
 * Recompute closed feedback loops & mathematical R/B badges on the active CLD canvas
 * after any user edit (add/delete link, flip polarity, add/delete variable).
 */
export function recomputeCausalLoopsOnCanvas(isZh = true): void {
  const store = resolvePaintDiagramSession()
  if (!store.data || store.type !== 'causal_loop_diagram') return

  const nodes = store.data.nodes ?? []
  const connections = store.data.connections ?? []
  const variableNodes = nodes.filter((n) => n.type === 'cld_variable' || n.type === 'branch')
  const existingBadges = nodes.filter((n) => n.type === 'cld_loop_badge')

  // Preserve custom names/positions/stories of existing badges matched by canonical cycle key
  const existingByKey = new Map<string, DiagramNode>()
  for (const badge of existingBadges) {
    const nids = Array.isArray(badge.data?.nodeIds) ? (badge.data.nodeIds as string[]) : []
    const key = canonicalCycleKey(nids)
    if (key) existingByKey.set(key, badge)
  }

  const edgeByPair = new Map<string, Connection>()
  for (const conn of connections) {
    edgeByPair.set(`${conn.source}::${conn.target}`, conn)
  }

  const allCycles = findElementaryCycles(
    variableNodes.map((n) => n.id),
    connections
  )

  // Greedy select up to 4 primary cycles covering maximum distinct edges
  const selectedCycles: string[][] = []
  const coveredEdges = new Set<string>()
  const cycleEdgeSets = allCycles.map((cyc) => {
    const s = new Set<string>()
    for (let i = 0; i < cyc.length; i++) {
      const conn = edgeByPair.get(`${cyc[i]}::${cyc[(i + 1) % cyc.length]}`)
      if (conn) s.add(conn.id)
    }
    return s
  })

  while (selectedCycles.length < 4) {
    let bestIdx = -1
    let bestScore = -1
    for (let i = 0; i < allCycles.length; i++) {
      const cyc = allCycles[i]
      if (selectedCycles.includes(cyc)) continue
      let newEdges = 0
      for (const eid of cycleEdgeSets[i]) {
        if (!coveredEdges.has(eid)) newEdges++
      }
      if (newEdges === 0 && selectedCycles.length > 0) continue
      const existingBonus = existingByKey.has(canonicalCycleKey(cyc)) ? 1.5 : 0
      const lenBonus = cyc.length <= 5 ? 0.8 : 0.2
      const score = newEdges + existingBonus + lenBonus
      if (score > bestScore) {
        bestScore = score
        bestIdx = i
      }
    }
    if (bestIdx < 0) break
    selectedCycles.push(allCycles[bestIdx])
    for (const eid of cycleEdgeSets[bestIdx]) coveredEdges.add(eid)
  }

  const varCenterById = new Map<string, { x: number; y: number }>()
  const labelById = new Map<string, string>()
  for (const vn of variableNodes) {
    const w = Number(vn.style?.width) || 156
    const h = Number(vn.style?.height) || 48
    varCenterById.set(vn.id, {
      x: (vn.position?.x ?? 0) + w / 2,
      y: (vn.position?.y ?? 0) + h / 2,
    })
    labelById.set(vn.id, vn.text)
  }

  const nodeLoopIds = new Map<string, string[]>()
  const linkLoopIds = new Map<string, string[]>()
  const newBadges: DiagramNode[] = []
  let rCount = 0
  let bCount = 0

  for (const cyc of selectedCycles) {
    const cycConns: Connection[] = []
    for (let i = 0; i < cyc.length; i++) {
      const conn = edgeByPair.get(`${cyc[i]}::${cyc[(i + 1) % cyc.length]}`)
      if (conn) cycConns.push(conn)
    }
    if (cycConns.length !== cyc.length) continue

    const negCount = cycConns.filter((c) => c.polarity === '-').length
    const loopType: 'R' | 'B' = negCount % 2 === 0 ? 'R' : 'B'
    const loopId = loopType === 'R' ? `R${++rCount}` : `B${++bCount}`

    const pts = cyc.map((id) => varCenterById.get(id) ?? { x: 400, y: 300 })
    const cx = pts.reduce((acc, p) => acc + p.x, 0) / pts.length
    const cy = pts.reduce((acc, p) => acc + p.y, 0) / pts.length
    const direction = shoelaceDirection(pts)

    const key = canonicalCycleKey(cyc)
    const prev = existingByKey.get(key)
    const sameType = prev?.data?.loopType === loopType

    const defaultName = isZh
      ? `${loopType === 'R' ? '增强回路' : '调节回路'} ${loopId}`
      : `${loopType === 'R' ? 'Reinforcing' : 'Balancing'} ${loopId}`

    const badgeNode: DiagramNode = {
      id: `loop-${loopId}`,
      type: 'cld_loop_badge',
      text: prev?.text?.trim() ? prev.text : defaultName,
      position: prev?.position
        ? { ...prev.position }
        : { x: Math.round(cx - 60), y: Math.round(cy - 32) },
      style: { width: 124, height: 64 },
      data: {
        cldRole: 'loop_badge',
        loopId,
        loopType,
        negativeLinkCount: negCount,
        direction,
        nodeIds: [...cyc],
        linkIds: cycConns.map((c) => c.id),
        story:
          sameType && typeof prev?.data?.story === 'string' && prev.data.story.trim()
            ? prev.data.story
            : buildWalkStory(cyc, cycConns, labelById, loopType, isZh),
      },
    }
    newBadges.push(badgeNode)

    for (const nid of cyc) {
      const arr = nodeLoopIds.get(nid) ?? []
      arr.push(loopId)
      nodeLoopIds.set(nid, arr)
    }
    for (const conn of cycConns) {
      const arr = linkLoopIds.get(conn.id) ?? []
      arr.push(loopId)
      linkLoopIds.set(conn.id, arr)
    }
  }

  // Update loopIds on variable nodes and connections, and replace loop badge nodes cleanly
  const nonBadgeNodes = nodes
    .filter((n) => n.type !== 'cld_loop_badge')
    .map((n) => {
      if (n.type !== 'cld_variable' && n.type !== 'branch') return n
      return {
        ...n,
        data: {
          ...(n.data || {}),
          loopIds: nodeLoopIds.get(n.id) ?? [],
        },
      }
    })

  const updatedConnections = connections.map((conn) => ({
    ...conn,
    loopIds: linkLoopIds.get(conn.id) ?? [],
  }))

  store.data.nodes = [...nonBadgeNodes, ...newBadges]
  store.data.connections = updatedConnections
  store.pushHistory('Update CLD feedback loops')
}

export function addCausalVariableNode(
  position?: { x: number; y: number },
  label = '新变量',
  role: CldVariableRole = 'endogenous'
): string | null {
  const store = resolvePaintDiagramSession()
  if (!store.data || store.type !== 'causal_loop_diagram') return null

  const existingVars = (store.data.nodes ?? []).filter(
    (n) => n.type === 'cld_variable' || n.type === 'branch'
  )
  let pos = position
  if (!pos) {
    const cx = existingVars.length
      ? existingVars.reduce((acc, n) => acc + (n.position?.x ?? 400), 0) / existingVars.length
      : 560
    const maxY = existingVars.length
      ? Math.max(...existingVars.map((n) => n.position?.y ?? 200))
      : 220
    pos = { x: Math.round(cx + ((existingVars.length % 3) - 1) * 140), y: Math.round(maxY + 110) }
  }

  const id = `v_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 6)}`
  const styleByRole =
    role === 'core'
      ? {
          backgroundColor: '#e6f4f1',
          borderColor: '#0D9488',
          borderWidth: 2.4,
          borderStyle: 'solid' as const,
          borderRadius: 12,
          textColor: '#115e59',
          fontSize: 16,
          fontWeight: 'bold' as const,
          width: 156,
          height: 50,
        }
      : role === 'exogenous'
        ? {
            backgroundColor: '#fffbeb',
            borderColor: '#d97706',
            borderWidth: 1.6,
            borderStyle: 'dashed' as const,
            borderRadius: 10,
            textColor: '#92400e',
            fontSize: 14,
            fontWeight: 'normal' as const,
            width: 148,
            height: 48,
          }
        : {
            backgroundColor: '#f8fafc',
            borderColor: '#4A72D4',
            borderWidth: 1.8,
            borderStyle: 'solid' as const,
            borderRadius: 10,
            textColor: '#1e293b',
            fontSize: 14,
            fontWeight: 'bold' as const,
            width: 148,
            height: 48,
          }

  store.data.nodes = [
    ...(store.data.nodes ?? []),
    {
      id,
      type: 'cld_variable',
      text: label,
      position: pos,
      style: { ...styleByRole, nodeShape: 'rounded' },
      data: {
        cldRole: role,
        unitHint: '',
        initialLevel: 0.5,
        loopIds: [],
      },
    },
  ]
  store.selectedNodes = [id]
  store.pushHistory('Add CLD variable')
  return id
}

export function createCausalLink(
  sourceId: string,
  targetId: string,
  polarity: '+' | '-' = '+',
  isZh = true
): string | null {
  const store = resolvePaintDiagramSession()
  if (!store.data || store.type !== 'causal_loop_diagram') return null
  if (!sourceId || !targetId || sourceId === targetId) return null

  const conns = store.data.connections ?? []
  const duplicate = conns.find((c) => c.source === sourceId && c.target === targetId)
  if (duplicate) return duplicate.id

  const nodes = store.data.nodes ?? []
  const srcNode = nodes.find((n) => n.id === sourceId)
  const tgtNode = nodes.find((n) => n.id === targetId)
  const sx = (srcNode?.position?.x ?? 0) + (Number(srcNode?.style?.width) || 148) / 2
  const sy = (srcNode?.position?.y ?? 0) + (Number(srcNode?.style?.height) || 48) / 2
  const tx = (tgtNode?.position?.x ?? 0) + (Number(tgtNode?.style?.width) || 148) / 2
  const ty = (tgtNode?.position?.y ?? 0) + (Number(tgtNode?.style?.height) || 48) / 2
  const dx = tx - sx
  const dy = ty - sy
  const chord = Math.hypot(dx, dy) || 1
  const nx = -dy / chord
  const ny = dx / chord
  const reverse = conns.find((c) => c.source === targetId && c.target === sourceId)
  const mag = reverse ? 74 : Math.max(40, Math.min(76, chord * 0.22))

  const id = `l_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 5)}`
  const newConn: Connection = {
    id,
    source: sourceId,
    target: targetId,
    edgeType: 'cldArc',
    arrowheadDirection: 'target',
    arrowheadLocked: true,
    handlesLocked: false,
    curveOffset: { x: Math.round(nx * mag), y: Math.round(ny * mag) },
    polarity,
    hasDelay: false,
    delayType: 'none',
    delayLabel: '',
    mechanism: '',
    strength: 1.0,
    loopIds: [],
    style: {
      strokeColor: polarity === '+' ? CLD_POSITIVE_COLOR : CLD_NEGATIVE_COLOR,
      strokeWidth: 2.2,
    },
  }

  // If reverse edge existed with tiny curvature, bow it symmetrically opposite too
  const nextConns = conns.map((c) => {
    if (reverse && c.id === reverse.id) {
      return {
        ...c,
        curveOffset: { x: Math.round(-nx * mag), y: Math.round(-ny * mag) },
      }
    }
    return c
  })

  store.data.connections = [...nextConns, newConn]
  recomputeCausalLoopsOnCanvas(isZh)
  store.selectedConnectionId = id
  return id
}

export function toggleCausalLinkPolarity(edgeId: string, isZh = true): void {
  const store = resolvePaintDiagramSession()
  if (!store.data?.connections) return
  let changed = false
  store.data.connections = store.data.connections.map((conn) => {
    if (conn.id !== edgeId) return conn
    changed = true
    const nextPol: '+' | '-' = conn.polarity === '-' ? '+' : '-'
    return {
      ...conn,
      polarity: nextPol,
      style: {
        ...(conn.style || {}),
        strokeColor: nextPol === '+' ? CLD_POSITIVE_COLOR : CLD_NEGATIVE_COLOR,
        strokeWidth: conn.style?.strokeWidth ?? 2.2,
      },
    }
  })
  if (changed) {
    recomputeCausalLoopsOnCanvas(isZh)
  }
}

export function toggleCausalLinkDelay(edgeId: string): void {
  const store = resolvePaintDiagramSession()
  if (!store.data?.connections) return
  store.data.connections = store.data.connections.map((conn) => {
    if (conn.id !== edgeId) return conn
    const nextHasDelay = !conn.hasDelay
    return {
      ...conn,
      hasDelay: nextHasDelay,
      delayType: nextHasDelay ? (conn.delayType && conn.delayType !== 'none' ? conn.delayType : 'physical') : 'none',
    }
  })
  store.pushHistory('Toggle CLD delay')
}

export function setCausalLinkDelayType(edgeId: string, delayType: CldDelayType): void {
  const store = resolvePaintDiagramSession()
  if (!store.data?.connections) return
  store.data.connections = store.data.connections.map((conn) => {
    if (conn.id !== edgeId) return conn
    return {
      ...conn,
      hasDelay: delayType !== 'none',
      delayType,
    }
  })
  store.pushHistory('Set CLD delay type')
}

export function updateCausalLinkCurveOffset(
  edgeId: string,
  curveOffset: { x: number; y: number }
): void {
  const store = resolvePaintDiagramSession()
  if (!store.data?.connections) return
  store.data.connections = store.data.connections.map((conn) =>
    conn.id === edgeId ? { ...conn, curveOffset } : conn
  )
  store.pushHistory('Adjust CLD arc curve')
}

export function deleteCausalLink(edgeId: string, isZh = true): void {
  const store = resolvePaintDiagramSession()
  if (!store.data?.connections) return
  store.data.connections = store.data.connections.filter((c) => c.id !== edgeId)
  if (store.selectedConnectionId === edgeId) {
    store.selectedConnectionId = null
  }
  recomputeCausalLoopsOnCanvas(isZh)
}

export function cycleCausalVariableRole(nodeId: string): void {
  const store = resolvePaintDiagramSession()
  if (!store.data?.nodes) return
  const order: CldVariableRole[] = ['endogenous', 'core', 'exogenous']
  store.data.nodes = store.data.nodes.map((node) => {
    if (node.id !== nodeId) return node
    const curr = (node.data?.cldRole as CldVariableRole) || 'endogenous'
    const next = order[(order.indexOf(curr) + 1) % order.length]
    const nextStyle =
      next === 'core'
        ? {
            ...(node.style || {}),
            backgroundColor: '#e6f4f1',
            borderColor: '#0D9488',
            borderWidth: 2.4,
            borderStyle: 'solid' as const,
            textColor: '#115e59',
            fontWeight: 'bold' as const,
          }
        : next === 'exogenous'
          ? {
              ...(node.style || {}),
              backgroundColor: '#fffbeb',
              borderColor: '#d97706',
              borderWidth: 1.6,
              borderStyle: 'dashed' as const,
              textColor: '#92400e',
              fontWeight: 'normal' as const,
            }
          : {
              ...(node.style || {}),
              backgroundColor: '#f8fafc',
              borderColor: '#4A72D4',
              borderWidth: 1.8,
              borderStyle: 'solid' as const,
              textColor: '#1e293b',
              fontWeight: 'bold' as const,
            }
    return {
      ...node,
      style: nextStyle,
      data: { ...(node.data || {}), cldRole: next },
    }
  })
  store.pushHistory('Change CLD variable role')
}

export function useCausalLoopState() {
  return {
    nodeStylePreset,
    polarityDisplayMode,
    loopBadgeStyle,
    hoveredLoopId,
    pinnedLoopId,
    activeSpotlightLoopId,
    dragLinkState,
    setCldNodeStylePreset,
    setCldPolarityDisplayMode,
    setCldLoopBadgeStyle,
    setHoveredCldLoop,
    togglePinnedCldLoop,
    clearCldSpotlight,
  }
}
