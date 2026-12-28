/**
 * Default Causal Loop Diagram template ("Fixes That Fail" — Late-night Cramming).
 * Loaded immediately when opening a new Causal Loop Diagram canvas so users see a
 * crisp Figure-8 feedback structure (B1 short-term balancing + R1 delayed reinforcing)
 * with outward-bowed arcs, +/- polarities, || delay marks, and interactive loop badges.
 */
import type { LocaleCode } from '@/i18n/locales'
import type { Connection, DiagramNode } from '@/types'

function isChineseLocale(lang: LocaleCode): boolean {
  return lang === 'zh' || lang === 'zh-tw' || lang.startsWith('zh-')
}

export function buildCausalLoopDefaultTemplate(lang: LocaleCode): Record<string, unknown> {
  const zh = isChineseLocale(lang)
  const question = zh
    ? '为什么考前熬夜刷题短期有效，长期反而成绩下滑？'
    : 'Why does late-night cramming help short-term yet hurt grades long-term?'
  const bannerText = zh ? `动态问题：${question}` : `Dynamic question: ${question}`

  const nodes: DiagramNode[] = [
    {
      id: 'dynamic-question',
      type: 'topic',
      text: bannerText,
      position: { x: 350, y: 24 },
      style: {
        backgroundColor: '#3B5BDB',
        borderColor: '#3B5BDB',
        borderWidth: 1.5,
        borderStyle: 'solid',
        borderRadius: 8,
        nodeShape: 'rounded',
        textColor: '#ffffff',
        fontSize: 15,
        fontWeight: 'bold',
        width: 580,
        height: 48,
      },
      data: {
        cldRole: 'dynamic_question',
        dynamicQuestion: question,
      },
    },
    {
      id: 'v_gap',
      type: 'cld_variable',
      text: zh ? '目标与当前成绩差距' : 'Grade Gap to Goal',
      position: { x: 545, y: 162 },
      style: {
        backgroundColor: '#e6f4f1',
        borderColor: '#0D9488',
        borderWidth: 2.4,
        borderStyle: 'solid',
        borderRadius: 12,
        nodeShape: 'rounded',
        textColor: '#115e59',
        fontSize: 16,
        fontWeight: 'bold',
        width: 190,
        height: 52,
      },
      data: {
        cldRole: 'core',
        unitHint: zh ? '分' : 'points',
        initialLevel: 0.6,
        loopIds: ['B1', 'R1'],
      },
    },
    {
      id: 'v_cram',
      type: 'cld_variable',
      text: zh ? '熬夜刷题时长' : 'Late-Night Cramming',
      position: { x: 565, y: 400 },
      style: {
        backgroundColor: '#f8fafc',
        borderColor: '#4A72D4',
        borderWidth: 1.8,
        borderStyle: 'solid',
        borderRadius: 10,
        nodeShape: 'rounded',
        textColor: '#1e293b',
        fontSize: 14,
        fontWeight: 'bold',
        width: 150,
        height: 48,
      },
      data: {
        cldRole: 'endogenous',
        unitHint: zh ? '小时/晚' : 'hrs/night',
        initialLevel: 0.45,
        loopIds: ['B1', 'R1'],
      },
    },
    {
      id: 'v_fatigue',
      type: 'cld_variable',
      text: zh ? '慢性睡眠不足与疲劳度' : 'Chronic Sleep Fatigue',
      position: { x: 895, y: 365 },
      style: {
        backgroundColor: '#f8fafc',
        borderColor: '#4A72D4',
        borderWidth: 1.8,
        borderStyle: 'solid',
        borderRadius: 10,
        nodeShape: 'rounded',
        textColor: '#1e293b',
        fontSize: 14,
        fontWeight: 'bold',
        width: 186,
        height: 48,
      },
      data: {
        cldRole: 'endogenous',
        unitHint: zh ? '程度' : 'level',
        initialLevel: 0.35,
        loopIds: ['R1'],
      },
    },
    {
      id: 'v_efficiency',
      type: 'cld_variable',
      text: zh ? '白天听课与记忆效率' : 'Daytime Learning Efficiency',
      position: { x: 895, y: 185 },
      style: {
        backgroundColor: '#f8fafc',
        borderColor: '#4A72D4',
        borderWidth: 1.8,
        borderStyle: 'solid',
        borderRadius: 10,
        nodeShape: 'rounded',
        textColor: '#1e293b',
        fontSize: 14,
        fontWeight: 'bold',
        width: 186,
        height: 48,
      },
      data: {
        cldRole: 'endogenous',
        unitHint: '%',
        initialLevel: 0.65,
        loopIds: ['R1'],
      },
    },
    {
      id: 'v_exam_pressure',
      type: 'cld_variable',
      text: zh ? '外部考试压力' : 'External Exam Pressure',
      position: { x: 180, y: 164 },
      style: {
        backgroundColor: '#fffbeb',
        borderColor: '#d97706',
        borderWidth: 1.6,
        borderStyle: 'dashed',
        borderRadius: 10,
        nodeShape: 'rounded',
        textColor: '#92400e',
        fontSize: 14,
        fontWeight: 'normal',
        width: 146,
        height: 48,
      },
      data: {
        cldRole: 'exogenous',
        unitHint: zh ? '程度' : 'level',
        initialLevel: 0.7,
        loopIds: [],
      },
    },
    {
      id: 'loop-B1',
      type: 'cld_loop_badge',
      text: zh ? '短期突击缓解' : 'Quick Cram Fix',
      position: { x: 405, y: 274 },
      style: { width: 122, height: 64 },
      data: {
        cldRole: 'loop_badge',
        loopId: 'B1',
        loopType: 'B',
        negativeLinkCount: 1,
        direction: 'clockwise',
        nodeIds: ['v_gap', 'v_cram'],
        linkIds: ['l1', 'l2'],
        botPattern: 'goal_seeking',
        story: zh
          ? '成绩差距拉大促使学生延长熬夜刷题，短期内靠突击记忆暂时缩小差距（1 条负边 → 短期治标调节环 B1）。'
          : 'A larger grade gap drives more cramming, temporarily narrowing the gap (1 negative link -> balancing loop B1).',
      },
    },
    {
      id: 'loop-R1',
      type: 'cld_loop_badge',
      text: zh ? '睡眠透支恶性循环' : 'Sleep Debt Spiral',
      position: { x: 750, y: 274 },
      style: { width: 132, height: 64 },
      data: {
        cldRole: 'loop_badge',
        loopId: 'R1',
        loopType: 'R',
        negativeLinkCount: 2,
        direction: 'counterclockwise',
        nodeIds: ['v_gap', 'v_cram', 'v_fatigue', 'v_efficiency'],
        linkIds: ['l1', 'l3', 'l4', 'l5'],
        botPattern: 'exponential_growth',
        story: zh
          ? '持续熬夜经数天累积产生慢性疲劳，导致白天听课与记忆效率暴跌，反而拉大成绩差距、倒逼继续熬夜（2 条负边 → 延迟反噬增强环 R1）。'
          : 'Sustained cramming builds fatigue after a delay, lowering daytime efficiency and widening the grade gap (2 negative links -> reinforcing loop R1).',
      },
    },
  ]

  const connections: Connection[] = [
    {
      id: 'l1',
      source: 'v_gap',
      target: 'v_cram',
      edgeType: 'cldArc',
      arrowheadDirection: 'target',
      arrowheadLocked: true,
      handlesLocked: false,
      curveOffset: { x: -58, y: 0 },
      polarity: '+',
      hasDelay: false,
      delayType: 'none',
      delayLabel: '',
      mechanism: zh
        ? '目标与当前成绩差距越大，焦虑驱使学生越容易延长熬夜刷题时长'
        : 'A wider grade gap pushes students to cram longer into the night',
      strength: 1.0,
      loopIds: ['B1', 'R1'],
      style: { strokeColor: '#3B5BDB', strokeWidth: 2.2 },
    },
    {
      id: 'l2',
      source: 'v_cram',
      target: 'v_gap',
      edgeType: 'cldArc',
      arrowheadDirection: 'target',
      arrowheadLocked: true,
      handlesLocked: false,
      curveOffset: { x: -168, y: 0 },
      polarity: '-',
      hasDelay: false,
      delayType: 'none',
      delayLabel: '',
      mechanism: zh
        ? '短期突击刷题能靠机械记忆在下次小测中暂时缩小成绩差距'
        : 'Short-term cramming briefly shrinks the gap via rote memorization',
      strength: 0.9,
      loopIds: ['B1'],
      style: { strokeColor: '#E11D48', strokeWidth: 2.2 },
    },
    {
      id: 'l3',
      source: 'v_cram',
      target: 'v_fatigue',
      edgeType: 'cldArc',
      arrowheadDirection: 'target',
      arrowheadLocked: true,
      handlesLocked: false,
      curveOffset: { x: 18, y: 54 },
      polarity: '+',
      hasDelay: true,
      delayType: 'physical',
      delayLabel: zh ? '连续数天累积' : 'Days of sleep debt',
      mechanism: zh
        ? '持续熬夜会经由数天物理累积造成严重睡眠债与慢性大脑疲劳'
        : 'Repeated late nights accumulate physical sleep debt over several days',
      strength: 1.1,
      loopIds: ['R1'],
      style: { strokeColor: '#3B5BDB', strokeWidth: 2.2 },
    },
    {
      id: 'l4',
      source: 'v_fatigue',
      target: 'v_efficiency',
      edgeType: 'cldArc',
      arrowheadDirection: 'target',
      arrowheadLocked: true,
      handlesLocked: false,
      curveOffset: { x: 52, y: 0 },
      polarity: '-',
      hasDelay: false,
      delayType: 'none',
      delayLabel: '',
      mechanism: zh
        ? '慢性疲劳度越高，白天课堂专注力与长时记忆巩固效率越低'
        : 'Higher fatigue degrades daytime focus and memory consolidation',
      strength: 1.0,
      loopIds: ['R1'],
      style: { strokeColor: '#E11D48', strokeWidth: 2.2 },
    },
    {
      id: 'l5',
      source: 'v_efficiency',
      target: 'v_gap',
      edgeType: 'cldArc',
      arrowheadDirection: 'target',
      arrowheadLocked: true,
      handlesLocked: false,
      curveOffset: { x: 12, y: -56 },
      polarity: '-',
      hasDelay: false,
      delayType: 'none',
      delayLabel: '',
      mechanism: zh
        ? '白天听课与记忆效率越高，成绩差距越小；反之效率暴跌会拉大成绩差距'
        : 'Higher learning efficiency narrows the grade gap; lower efficiency widens it',
      strength: 1.0,
      loopIds: ['R1'],
      style: { strokeColor: '#E11D48', strokeWidth: 2.2 },
    },
    {
      id: 'l6',
      source: 'v_exam_pressure',
      target: 'v_gap',
      edgeType: 'cldArc',
      arrowheadDirection: 'target',
      arrowheadLocked: true,
      handlesLocked: false,
      curveOffset: { x: 0, y: -28 },
      polarity: '+',
      hasDelay: false,
      delayType: 'none',
      delayLabel: '',
      mechanism: zh
        ? '外部升学与排名压力抬高期望标准，放大主观感受到的成绩差距'
        : 'External exam pressure raises target standards, amplifying perceived grade gap',
      strength: 0.8,
      loopIds: [],
      style: { strokeColor: '#3B5BDB', strokeWidth: 2.2 },
    },
  ]

  return {
    type: 'causal_loop_diagram',
    title: zh ? '考前熬夜刷题的「饮鸩止渴」效应' : 'Fixes That Fail: Late-Night Cramming',
    dynamic_question: question,
    archetype: 'fixes_that_fail',
    cld_polarity_mode: 'plus_minus',
    cld_loop_badge_style: 'rb',
    cld_node_style_preset: 'kumu_card',
    nodes,
    connections,
  }
}
