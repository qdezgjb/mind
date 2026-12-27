import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import {
  buildMatchedFontEmbedCss,
  clearConceptMapFontEmbedCache,
  parseUnicodeRange,
  preferWoff2SourceCss,
  unicodeRangeMatchesCodePoints,
} from '@/utils/conceptMapExportFonts'
import {
  getDiagramCanvasHtmlToImageOptions,
  getDiagramCanvasPdfHtmlToImageOptions,
} from '@/utils/diagramHtmlToImage'

describe('concept-map learning sheet export optimizations', () => {
  beforeEach(() => {
    clearConceptMapFontEmbedCache()
  })

  afterEach(() => {
    vi.restoreAllMocks()
    document.head.innerHTML = ''
    document.body.innerHTML = ''
  })

  it('filters out invisible interactive handles and hit paths while keeping visible nodes and edges', () => {
    const pdfFilter = getDiagramCanvasPdfHtmlToImageOptions().filter
    const pngFilter = getDiagramCanvasHtmlToImageOptions().filter
    expect(pdfFilter).toBeTypeOf('function')
    expect(pngFilter).toBeTypeOf('function')

    const handle = document.createElement('div')
    handle.className = 'vue-flow__handle vue-flow__handle-top'
    expect(pdfFilter?.(handle)).toBe(false)
    expect(pngFilter?.(handle)).toBe(false)

    const linkHandle = document.createElement('div')
    linkHandle.setAttribute('data-mg-concept-link-handle', '')
    expect(pdfFilter?.(linkHandle)).toBe(false)

    const curveHandle = document.createElement('button')
    curveHandle.setAttribute('data-mg-concept-curve-handle', '')
    expect(pdfFilter?.(curveHandle)).toBe(false)

    const svgNS = 'http://www.w3.org/2000/svg'
    const hitPath = document.createElementNS(svgNS, 'path')
    hitPath.setAttribute('class', 'curved-edge-segment-hit')
    expect(pdfFilter?.(hitPath)).toBe(false)

    const recOverlay = document.createElementNS(svgNS, 'path')
    recOverlay.setAttribute('class', 'curved-edge-tab-rec-overlay')
    expect(pdfFilter?.(recOverlay)).toBe(false)

    // Visible concept nodes and edge paths must stay included!
    const conceptNode = document.createElement('div')
    conceptNode.className = 'vue-flow__node concept-node'
    expect(pdfFilter?.(conceptNode)).toBe(true)

    const visibleEdge = document.createElementNS(svgNS, 'path')
    visibleEdge.setAttribute('class', 'vue-flow__edge-path curved-edge')
    expect(pdfFilter?.(visibleEdge)).toBe(true)
  })

  it('parses unicode-range intervals and prunes non-woff2 fallbacks from @font-face src', () => {
    expect(parseUnicodeRange('U+4E00-4E3F, U+0020, U+30??')).toEqual([
      { start: 0x4e00, end: 0x4e3f },
      { start: 0x0020, end: 0x0020 },
      { start: 0x3000, end: 0x30ff },
    ])
    expect(unicodeRangeMatchesCodePoints('U+4E00-4E3F', new Set(['一'.codePointAt(0) ?? 0]))).toBe(
      true
    )
    expect(unicodeRangeMatchesCodePoints('U+4E00-4E3F', new Set(['A'.codePointAt(0) ?? 0]))).toBe(
      false
    )

    const pruned = preferWoff2SourceCss(
      `@font-face { font-family: 'Noto Sans SC'; src: url(/fonts/sc.woff2) format('woff2'), url(/fonts/sc.woff) format('woff'); }`
    )
    expect(pruned).toContain('sc.woff2')
    expect(pruned).not.toContain('sc.woff)')
  })

  it('skips heavy CJK & unused KaTeX fonts on local-CJK OS and caches .woff2 fetches on headless Linux', async () => {
    const styleEl = document.createElement('style')
    styleEl.textContent = `
      @font-face {
        font-family: 'Noto Sans SC';
        font-weight: 400;
        src: url(http://localhost/fonts/noto-sc.woff2) format('woff2'), url(http://localhost/fonts/noto-sc.woff) format('woff');
      }
      @font-face {
        font-family: 'Noto Sans TC';
        font-weight: 400;
        src: url(http://localhost/fonts/noto-tc.woff2) format('woff2');
      }
      @font-face {
        font-family: 'KaTeX_Main';
        font-weight: 400;
        src: url(http://localhost/fonts/katex-main.woff2) format('woff2');
      }
      @font-face {
        font-family: 'Noto Sans';
        font-weight: 400;
        src: url(http://localhost/fonts/latin.woff2) format('woff2');
        unicode-range: U+0000-00FF;
      }
    `
    document.head.appendChild(styleEl)

    const fetchSpy = vi.spyOn(globalThis, 'fetch').mockImplementation(
      async () =>
        new Response(new Uint8Array([0x77, 0x4f, 0x46, 0x32]), {
          status: 200,
          headers: { 'Content-Type': 'font/woff2' },
        })
    )

    const container = document.createElement('div')
    container.textContent = '商鞅变法与秦国富国强兵'
    document.body.appendChild(container)

    // 1. On Windows/macOS with local CJK fonts installed and no KaTeX/Latin chars: 0 fetches!
    const cssLocal = await buildMatchedFontEmbedCss(container, {
      hasLocalCjkFont: true,
      uiLanguage: 'zh',
    })
    expect(cssLocal).toBe('')
    expect(fetchSpy).toHaveBeenCalledTimes(0)

    // 2. On headless Linux (no local CJK font): fetches ONLY Noto Sans SC .woff2 (skips .woff, TC, KaTeX, Latin).
    const cssHeadless1 = await buildMatchedFontEmbedCss(container, {
      hasLocalCjkFont: false,
      uiLanguage: 'zh',
    })
    expect(cssHeadless1).toContain('url("data:')
    expect(cssHeadless1).toContain(';base64,')
    expect(cssHeadless1).not.toContain('Noto Sans TC')
    expect(cssHeadless1).not.toContain('KaTeX_Main')
    expect(fetchSpy).toHaveBeenCalledTimes(1)
    expect(fetchSpy.mock.calls[0]?.[0]).toBe('http://localhost/fonts/noto-sc.woff2')

    // 3. Second capture hits in-memory cache -> zero additional network fetches!
    const cssHeadless2 = await buildMatchedFontEmbedCss(container, {
      hasLocalCjkFont: false,
      uiLanguage: 'zh',
    })
    expect(cssHeadless2).toBe(cssHeadless1)
    expect(fetchSpy).toHaveBeenCalledTimes(1)

    // 4. Adding a .katex formula embeds KaTeX_Main automatically.
    const mathEl = document.createElement('span')
    mathEl.className = 'katex'
    mathEl.textContent = 'E=mc^2'
    container.appendChild(mathEl)
    const cssWithMath = await buildMatchedFontEmbedCss(container, {
      hasLocalCjkFont: true,
      uiLanguage: 'zh',
    })
    expect(cssWithMath).toContain('KaTeX_Main')
    expect(cssWithMath).toContain('Noto Sans')
    expect(cssWithMath).not.toContain('Noto Sans SC')
  })
})
