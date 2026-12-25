/**
 * Shared visual tokens and active-theme resolvers for Novak concept maps.
 *
 * Defaults to unified solid #1B2A7A lines & white rectangular concept boxes,
 * and seamlessly inherits the active `_mindmap_theme` when the user picks a
 * theme color in「主题风格 → 主题颜色」.
 */
import { getMindMapThemeById, resolveMindMapThemeId } from '@/config/mindMapThemes'
import type { Connection, DiagramNode, NodeStyle } from '@/types'

export const NOVAK_CONCEPT_STROKE_COLOR = '#1B2A7A'
export const NOVAK_CONCEPT_EDGE_WIDTH = 1.8

export const NOVAK_EDGE_STYLE: NonNullable<Connection['style']> = {
  strokeColor: NOVAK_CONCEPT_STROKE_COLOR,
  strokeWidth: NOVAK_CONCEPT_EDGE_WIDTH,
}

export const NOVAK_CONCEPT_NODE_STYLE: NodeStyle = {
  backgroundColor: '#ffffff',
  borderColor: NOVAK_CONCEPT_STROKE_COLOR,
  borderWidth: 2,
  borderStyle: 'solid',
  borderRadius: 4,
  nodeShape: 'rectangle',
  textColor: '#0f172a',
  fontSize: 15,
  fontWeight: 'bold',
}

export const NOVAK_ROOT_NODE_STYLE: NodeStyle = {
  ...NOVAK_CONCEPT_NODE_STYLE,
  borderWidth: 2.4,
  fontSize: 17,
}

export const NOVAK_EXAMPLE_NODE_STYLE: NodeStyle = {
  ...NOVAK_CONCEPT_NODE_STYLE,
}

export const NOVAK_FOCUS_BANNER_STYLE: NodeStyle = {
  backgroundColor: '#f8fafc',
  borderColor: '#cbd5e1',
  borderWidth: 1,
  borderStyle: 'solid',
  borderRadius: 6,
  nodeShape: 'rounded',
  textColor: '#334155',
  fontSize: 15,
  fontWeight: 'bold',
}

export interface ConceptMapThemePalette {
  conceptBackgroundColor: string
  conceptBorderColor: string
  conceptTextColor: string
  topicBackgroundColor: string
  topicBorderColor: string
  topicTextColor: string
  edgeStrokeColor: string
}

/** Resolve active palette when the user selected a theme color on the concept map. */
export function resolveConceptMapThemePalette(
  themeId: string | null | undefined
): ConceptMapThemePalette | null {
  if (!themeId || typeof themeId !== 'string' || !themeId.trim()) return null
  const preset = getMindMapThemeById(resolveMindMapThemeId(themeId))
  return {
    conceptBackgroundColor: preset.backgroundColor,
    conceptBorderColor: preset.borderColor,
    conceptTextColor: preset.textColor,
    topicBackgroundColor: preset.topicBackgroundColor,
    topicBorderColor: preset.topicBorderColor,
    topicTextColor: preset.topicTextColor,
    edgeStrokeColor: preset.borderColor,
  }
}

/** Effective concept-node style honoring active `_mindmap_theme` when set. */
export function resolveConceptMapConceptStyle(
  themeId: string | null | undefined,
  isRoot = false
): NodeStyle {
  const base = isRoot ? NOVAK_ROOT_NODE_STYLE : NOVAK_CONCEPT_NODE_STYLE
  const palette = resolveConceptMapThemePalette(themeId)
  if (!palette) return { ...base }
  return {
    ...base,
    backgroundColor: palette.conceptBackgroundColor,
    borderColor: palette.conceptBorderColor,
    textColor: palette.conceptTextColor,
  }
}

/** Effective edge stroke color honoring active `_mindmap_theme` when set. */
export function resolveConceptMapEdgeStrokeColor(themeId: string | null | undefined): string {
  return resolveConceptMapThemePalette(themeId)?.edgeStrokeColor ?? NOVAK_CONCEPT_STROKE_COLOR
}

/** Effective edge style honoring active `_mindmap_theme` when set. */
export function resolveConceptMapEdgeStyle(
  themeId: string | null | undefined
): NonNullable<Connection['style']> {
  return {
    strokeColor: resolveConceptMapEdgeStrokeColor(themeId),
    strokeWidth: NOVAK_CONCEPT_EDGE_WIDTH,
  }
}

/**
 * Stamp an active theme onto a newly generated Novak Canvas Persist Spec so
 * AI-generated maps preserve the user's chosen theme colors without flicker.
 */
export function applyThemeToConceptMapSpec(
  spec: Record<string, unknown>,
  themeId: string | null | undefined
): Record<string, unknown> {
  const palette = resolveConceptMapThemePalette(themeId)
  if (!palette || !themeId) return spec

  const rawNodes = Array.isArray(spec.nodes) ? (spec.nodes as DiagramNode[]) : null
  const rawConnections = Array.isArray(spec.connections) ? (spec.connections as Connection[]) : null

  const themedNodes = rawNodes
    ? rawNodes.map((node) => {
        if (node.type === 'linking_phrase' || node.type === 'boundary') {
          return node
        }
        const isTopic =
          node.type === 'topic' ||
          node.type === 'center' ||
          node.data?.novakRole === 'focus_question'
        return {
          ...node,
          style: {
            ...(node.style ?? {}),
            backgroundColor: isTopic
              ? palette.topicBackgroundColor
              : palette.conceptBackgroundColor,
            borderColor: isTopic ? palette.topicBorderColor : palette.conceptBorderColor,
            textColor: isTopic ? palette.topicTextColor : palette.conceptTextColor,
          },
        }
      })
    : undefined

  const themedConnections = rawConnections
    ? rawConnections.map((conn) => ({
        ...conn,
        style: {
          ...(conn.style ?? {}),
          strokeColor: palette.edgeStrokeColor,
          strokeWidth: conn.style?.strokeWidth ?? NOVAK_CONCEPT_EDGE_WIDTH,
        },
      }))
    : undefined

  return {
    ...spec,
    _mindmap_theme: themeId,
    ...(themedNodes ? { nodes: themedNodes } : {}),
    ...(themedConnections ? { connections: themedConnections } : {}),
  }
}
