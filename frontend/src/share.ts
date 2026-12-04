import { formatBytes } from './retention.ts'
import type { ClipShareInfo, ShareJob, ShareStatus } from './shareApi.ts'

const DAY_MS = 86_400_000

export const LINK_COPIED_MESSAGE = '공유 링크를 복사했습니다 — 디스코드에 붙여 넣으세요'

export function canShare(status: ShareStatus | null, info: ClipShareInfo | null): boolean {
  return status?.available === true && info?.eligible === true
}

export function clipLength(sec: number): string {
  const total = Math.max(0, Math.round(sec))
  return `${Math.floor(total / 60)}:${String(total % 60).padStart(2, '0')}`
}

export function tooLongMessage(durationSec: number, maxDurationSec: number): string | null {
  if (maxDurationSec <= 0 || durationSec <= maxDurationSec) return null
  return `${maxDurationSec}초보다 긴 클립은 공유할 수 없습니다. 자르기로 줄인 뒤 공유해 주세요`
}

export function expiryLabel(expiresAt: string, now: Date = new Date()): string {
  const end = new Date(expiresAt)
  if (Number.isNaN(end.getTime())) return ''
  const days = Math.ceil((end.getTime() - now.getTime()) / DAY_MS)
  const date = `${end.getUTCFullYear()}-${String(end.getUTCMonth() + 1).padStart(2, '0')}-${String(end.getUTCDate()).padStart(2, '0')}`
  return days > 0 ? `${days}일 남음 · ${date} 까지` : `만료됨 · ${date}`
}

export function linkSizeLabel(sizeBytes: number): string {
  return formatBytes(sizeBytes)
}

export function stageLabel(job: Pick<ShareJob, 'state' | 'stage' | 'progress'>): string {
  const percent = Math.round(Math.max(0, Math.min(1, job.progress)) * 100)
  if (job.state === 'done' || job.stage === 'done') return '완료'
  return job.stage === 'upload' ? `올리는 중… ${percent}%` : `공유용 영상 만드는 중… ${percent}%`
}
