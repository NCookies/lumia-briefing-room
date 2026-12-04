import { effectiveRange, isDismissed, type Candidate } from './games.ts'

export interface Span {
  start: number
  end: number
}

export type TourStep = { kind: 'continue' } | { kind: 'seek'; to: number } | { kind: 'stop' }

const TOLERANCE_SEC = 0.05

/** 이어 볼 구간: 삭제하지 않은 후보의 (고친) 범위를 시작 순으로, 겹치거나 맞닿은 것은 하나로 합쳐 한 번만 본다. */
export function tourSpans(cands: Candidate[], duration: number, rangeOf: (c: Candidate) => [number, number] = (c) => effectiveRange(c, duration)): Span[] {
  const sorted = cands
    .filter((c) => !isDismissed(c))
    .map((c) => rangeOf(c))
    .map(([start, end]) => ({ start, end: duration > 0 ? Math.min(end, duration) : end }))
    .filter((s) => s.end > s.start)
    .sort((a, b) => a.start - b.start)
  const merged: Span[] = []
  for (const s of sorted) {
    const last = merged[merged.length - 1]
    if (last && s.start <= last.end) last.end = Math.max(last.end, s.end)
    else merged.push({ ...s })
  }
  return merged
}

/** 재생 위치가 후보 안이면 계속, 틈이면 다음 후보 시작으로 건너뛴다. 마지막 후보 뒤면 멈추고, `wrap` 이면 처음 후보로 되돌아간다(멈춘 뒤 다시 재생). */
export function tourStep(spans: Span[], now: number, opts: { wrap?: boolean } = {}): TourStep {
  if (spans.length === 0) return { kind: 'continue' }
  if (spans.some((s) => now >= s.start - TOLERANCE_SEC && now < s.end)) return { kind: 'continue' }
  const next = spans.find((s) => s.start > now)
  if (next) return { kind: 'seek', to: next.start }
  return opts.wrap ? { kind: 'seek', to: spans[0].start } : { kind: 'stop' }
}
