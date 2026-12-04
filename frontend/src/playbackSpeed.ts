const KEY = 'lumia.player.speed'

export const SPEEDS = [0.25, 0.5, 1, 1.5, 2]
export const FRAME_STEP_SEC = 1 / 60

export function parseSpeed(raw: string | null): number {
  const n = Number(raw)
  return raw !== null && SPEEDS.includes(n) ? n : 1
}

export function loadSpeed(): number {
  try {
    return parseSpeed(localStorage.getItem(KEY))
  } catch {
    return 1
  }
}

export function saveSpeed(speed: number): void {
  try {
    localStorage.setItem(KEY, String(speed))
  } catch {
    // 저장 실패는 무시한다
  }
}

/** 단계 사이를 한 칸씩 오간다(양 끝에서 멈춘다). 단계에 없는 값이면 그 방향으로 가장 가까운 단계로 간다. */
export function stepSpeed(current: number, direction: 1 | -1): number {
  if (direction === 1) return SPEEDS.find((s) => s > current) ?? SPEEDS[SPEEDS.length - 1]
  return [...SPEEDS].reverse().find((s) => s < current) ?? SPEEDS[0]
}

export function frameStepTarget(time: number, duration: number, direction: 1 | -1): number {
  return Math.max(0, Math.min(duration, time + direction * FRAME_STEP_SEC))
}

export function formatSpeed(speed: number): string {
  return `${speed}×`
}
