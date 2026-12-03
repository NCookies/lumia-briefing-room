/** 시작 화면(부팅 시퀀스)의 순서·시간 계산. 화면 그리기는 bootScreen.ts, 실제 요청 연결은 bootStartup.ts. */

export const SPEED = 1.35

export const TIMING = {
  ghost: 60 * SPEED,
  unfold: 110 * SPEED,
  typeDelay: 130 * SPEED,
  msPerChar: 21 * SPEED,
  gap: 190 * SPEED,
  blink: 480,
  exitMs: 280,
} as const

export type BootStepId = 'BRIEFING_ROOM' | 'CONFIG' | 'STEAM_RECORDING' | 'GAME_INDEX' | 'READY'
export type ReportedStepId = Exclude<BootStepId, 'READY'>

export const BOOT_STEPS: readonly { id: BootStepId; level: number }[] = [
  { id: 'BRIEFING_ROOM', level: 0 },
  { id: 'CONFIG', level: 1 },
  { id: 'STEAM_RECORDING', level: 2 },
  { id: 'GAME_INDEX', level: 2 },
  { id: 'READY', level: 1 },
]

export const FIRST_STEP_AT = 80 * SPEED

export const MIN_STEP_MS: Record<BootStepId, number> = {
  BRIEFING_ROOM: 220 * SPEED,
  CONFIG: 220 * SPEED,
  STEAM_RECORDING: 630 * SPEED,
  GAME_INDEX: 700 * SPEED,
  READY: 200 * SPEED,
}

export const HOLD_MS = 300 * SPEED + 500

export type StepOutcome = { at: number; ok: true; note: string } | { at: number; ok: false; message: string }
export type StepOutcomes = Partial<Record<ReportedStepId, StepOutcome>>

export interface StepView {
  id: BootStepId
  level: number
  state: 'run' | 'done' | 'fail'
  note?: string
  message?: string
}

export interface BootFrame {
  steps: StepView[]
  finishAt: number | null
  failed: boolean
}

export type PlayMode = 'animate' | 'static'

export function playMode(o: { reducedMotion: boolean; played: boolean }): PlayMode {
  return o.reducedMotion || o.played ? 'static' : 'animate'
}

function outcomeOf(id: BootStepId, outcomes: StepOutcomes, readyAt: number): StepOutcome | undefined {
  if (id === 'READY') return { at: readyAt, ok: true, note: '' }
  return outcomes[id]
}

function viewOf(id: BootStepId, level: number, outcome: StepOutcome | undefined, resolved: boolean): StepView {
  if (!outcome || !resolved) return { id, level, state: 'run' }
  return outcome.ok ? { id, level, state: 'done', note: outcome.note } : { id, level, state: 'fail', message: outcome.message }
}

/**
 * `now`(시작 화면을 띄운 뒤 흐른 ms)에 보여야 할 단계들. `animate` 면 단계마다 최소 시간을 채우며 차례로 나오고(실제 결과가
 * 늦으면 그 단계에서 기다린다), 아니면 실제 결과만 그대로 보인다. 모두 끝나면 `finishAt` 에 화면을 닫는다.
 */
export function bootFrame(outcomes: StepOutcomes, now: number, animate: boolean): BootFrame {
  const steps: StepView[] = []
  let start = animate ? FIRST_STEP_AT : 0
  let lastAt = 0
  for (const { id, level } of BOOT_STEPS) {
    if (now < start) break
    const outcome = outcomeOf(id, outcomes, lastAt)
    if (!outcome) {
      steps.push(viewOf(id, level, undefined, false))
      return { steps, finishAt: null, failed: false }
    }
    const end = animate ? Math.max(start + MIN_STEP_MS[id], outcome.at) : outcome.at
    const resolved = now >= end
    steps.push(viewOf(id, level, outcome, resolved))
    if (!resolved) return { steps, finishAt: null, failed: false }
    if (!outcome.ok) return { steps, finishAt: null, failed: true }
    lastAt = Math.max(lastAt, outcome.at)
    start = end
  }
  if (steps.length < BOOT_STEPS.length) return { steps, finishAt: null, failed: false }
  return { steps, finishAt: animate ? start + HOLD_MS : start, failed: false }
}

const clamp = (v: number, a = 0, b = 1) => Math.max(a, Math.min(b, v))
const easeOut = (t: number) => 1 - Math.pow(1 - t, 3)

export interface BoxVisual {
  opacity: number
  widthFactor: number
  connOpacity: number
  typed: number
}

/** 단계 상자가 나온 뒤 `elapsed` ms: 흐린 상자 → 펼쳐짐 → 글자가 한 자씩 찍힌다. */
export function boxVisual(elapsed: number, labelLength: number): BoxVisual {
  if (elapsed < 0) return { opacity: 0, widthFactor: 0.4, connOpacity: 0, typed: 0 }
  let opacity: number
  let widthFactor: number
  if (elapsed < TIMING.ghost) {
    opacity = (0.35 * elapsed) / TIMING.ghost
    widthFactor = 0.4
  } else {
    const k = easeOut(clamp((elapsed - TIMING.ghost) / TIMING.unfold))
    opacity = 0.35 + 0.65 * k
    widthFactor = 0.4 + 0.6 * k
  }
  const typeStart = TIMING.ghost + TIMING.typeDelay
  const typed = clamp((elapsed - typeStart) / (labelLength * TIMING.msPerChar))
  return { opacity, widthFactor, connOpacity: clamp(elapsed / TIMING.ghost), typed }
}

/** 입력 커서: 찍는 동안 글자 앞, 다 찍으면 마지막 단계에서만 글자 뒤에서 깜박인다. */
export function cursorState(elapsed: number, labelLength: number, isLast: boolean): 'hidden' | 'start' | 'end' {
  const typeStart = TIMING.ghost + TIMING.typeDelay
  const duration = labelLength * TIMING.msPerChar
  const typed = elapsed >= typeStart + duration
  if (elapsed < typeStart - 40 || (!isLast && typed)) return 'hidden'
  if (!typed) return 'start'
  return Math.floor((elapsed - typeStart - duration) / TIMING.blink) % 2 ? 'hidden' : 'end'
}

export const TREE = { pitch: 9.0, h: 4.6, indent: [0, 11.1, 20.4, 28.4], rootW: 53.75, right: 64.7, failExtra: 3.4, diamondDx: 7.9 }

export interface TreeLayout {
  boxes: { x: number; y: number; w: number }[]
  height: number
}

/** 단계 상자들의 자리(vh). 실패한 단계 밑에는 메시지 한 줄만큼 더 띄운다. */
export function treeLayout(items: { level: number; failed: boolean }[]): TreeLayout {
  let y = 0
  const boxes = items.map(({ level, failed }) => {
    const x = TREE.indent[Math.min(level, TREE.indent.length - 1)]
    const box = { x, y, w: level === 0 ? TREE.rootW : TREE.right - x }
    y += TREE.pitch + (failed ? TREE.failExtra : 0)
    return box
  })
  if (items.length === 0) return { boxes, height: 0 }
  const lastFailed = items[items.length - 1].failed
  return { boxes, height: y - TREE.pitch + TREE.h - (lastFailed ? TREE.failExtra : 0) }
}

export function tickCount(progress: number, total: number): number {
  return Math.round(clamp(progress) * total)
}

const HANGUL = /[가-힣]/

/** 시작 화면의 실패 문구. 브라우저가 영어로만 알려 주는 연결 실패("Failed to fetch")는 한국어 문구로 바꾼다. */
export function failText(error: unknown): string {
  const message = error instanceof Error ? error.message : ''
  return HANGUL.test(message) ? message : '앱 서버에 연결하지 못했습니다'
}

interface RecordingLike {
  root: string | null
  exists: boolean
  session: { height: number } | null
}

export function recordingNote(report: RecordingLike): string {
  if (!report.root) return 'NOT SET'
  if (!report.exists) return 'MISSING'
  if (!report.session) return 'EMPTY'
  return `${report.session.height}P`
}
