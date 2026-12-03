/** 앱 안 불러오기·진행 패널(시작 화면과 같은 모양의 작은 판)의 계산. 그리기는 components/LoadPanel.tsx. */
import { TIMING } from './bootTimeline.ts'

export const PANEL_TICKS = 40
const TYPE_DELAY_MS = 60

const clamp = (v: number) => (Number.isFinite(v) ? Math.max(0, Math.min(1, v)) : 0)

export function panelPercent(fraction: number): number {
  return Math.round(clamp(fraction) * 100)
}

export function panelTicks(fraction: number): number {
  return Math.round(clamp(fraction) * PANEL_TICKS)
}

export function panelTyped(elapsed: number, labelLength: number, reduced: boolean): number {
  if (reduced) return 1
  return clamp((elapsed - TYPE_DELAY_MS) / (Math.max(1, labelLength) * TIMING.msPerChar))
}

export function panelCursor(typed: number, now: number, state: 'run' | 'done' | 'fail'): 'start' | 'end' | 'hidden' {
  if (state !== 'run') return 'hidden'
  if (typed < 1) return 'start'
  return Math.floor(now / TIMING.blink) % 2 ? 'hidden' : 'end'
}
