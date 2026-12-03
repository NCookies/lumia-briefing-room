import { formatBytes } from './retention.ts'

export type UsageLevel = 'ok' | 'warn' | 'full'

export interface StorageUsage {
  percent: number
  level: UsageLevel
  label: string
  detail: string
}

const WARN_RATIO = 0.75
const FULL_RATIO = 0.9

interface Input {
  tabBytes: number
  totalBytes: number
  limitGb: number | null
  autoCleanEnabled: boolean
  autoClipBytes?: number
  showTabShare?: boolean
}

/** 자동 정리 용량 막대. 한도는 스팀 녹화·영상 파일 풀영상 + `자동 보관` 클립 합산 하나라 전체 합계로 비율을 잡고, 이 탭의 풀영상 몫은 글자로만 알린다. 한도가 없으면 null(숨김). */
export function storageUsage({ tabBytes, totalBytes, limitGb, autoCleanEnabled, autoClipBytes = 0, showTabShare = true }: Input): StorageUsage | null {
  if (!autoCleanEnabled || limitGb == null || !(limitGb > 0)) return null
  const ratio = totalBytes / (limitGb * 1024 ** 3)
  const level: UsageLevel = ratio >= FULL_RATIO ? 'full' : ratio >= WARN_RATIO ? 'warn' : 'ok'
  const share = showTabShare ? `이 탭 ${formatBytes(tabBytes)} · 전체 ` : ''
  return {
    percent: Math.min(100, Math.max(0, ratio * 100)),
    level,
    label: `${share}${formatBytes(totalBytes)} / ${limitGb} GB`,
    detail:
      autoClipBytes > 0
        ? `자동 정리 한도에 세는 양: 풀영상 ${formatBytes(totalBytes - autoClipBytes)} + 자동 보관 클립 ${formatBytes(autoClipBytes)} (보관함·내 카테고리 클립은 세지 않습니다)`
        : '자동 정리 한도(스팀 녹화·영상 파일 풀영상 합산)에서 지금 쓰는 양입니다',
  }
}
