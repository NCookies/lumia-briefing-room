import type { CleanupCriteria, CleanupPreview, CleanupResult } from './clipCleanupApi.ts'
import { formatBytes } from './retention.ts'

export const AUTO_ARCHIVE = '자동 보관'

export type CleanupPeriod = 'all' | 'older' | 'range'

export interface CleanupForm {
  categories: string[]
  period: CleanupPeriod
  olderThanDays: number
  dateFrom: string
  dateTo: string
  gameKey: string
}

/** 처음에는 `자동 보관` 만 고른다 — 보관함·내 카테고리는 사용자가 직접 체크해야 대상이 된다. */
export const DEFAULT_FORM: CleanupForm = {
  categories: [AUTO_ARCHIVE],
  period: 'all',
  olderThanDays: 30,
  dateFrom: '',
  dateTo: '',
  gameKey: '',
}

export function criteriaFrom(form: CleanupForm): CleanupCriteria {
  const criteria: CleanupCriteria = { categories: form.categories }
  if (form.period === 'older' && Number.isInteger(form.olderThanDays) && form.olderThanDays >= 0) {
    criteria.olderThanDays = form.olderThanDays
  }
  if (form.period === 'range') {
    if (form.dateFrom) criteria.dateFrom = form.dateFrom
    if (form.dateTo) criteria.dateTo = form.dateTo
  }
  if (form.gameKey) criteria.gameKeys = [form.gameKey]
  return criteria
}

function breakdown(preview: CleanupPreview, userLabel: string): string {
  const parts: string[] = []
  if (preview.auto.count > 0) parts.push(`자동 보관 ${preview.auto.count}개`)
  if (preview.user.count > 0) parts.push(`${userLabel} ${preview.user.count}개`)
  return parts.join(', ')
}

export function previewSummary(preview: CleanupPreview): string {
  const kept = preview.protected.count > 0 ? ` · 고정한 게임의 클립 ${preview.protected.count}개는 남깁니다` : ''
  if (preview.count === 0) return `조건에 맞는 클립이 없습니다${kept}`
  return `클립 ${preview.count}개 · ${formatBytes(preview.totalBytes)} — ${breakdown(preview, '보관한 클립')}${kept}`
}

export function deleteConfirmLabel(preview: CleanupPreview): string {
  const head = `클립 ${preview.count}개(${formatBytes(preview.totalBytes)})를 삭제합니다.`
  if (preview.user.count === 0) return `${head} 모두 자동 보관 클립입니다.`
  return `${head} ${breakdown(preview, '직접 보관한 클립(보관함·내 카테고리)')}가 들어 있습니다.`
}

export function deleteResultMessage(result: CleanupResult): string {
  const notes = [`클립 ${result.deleted}개를 삭제했습니다 (${formatBytes(result.freedBytes)}).`]
  if (result.skippedProtected > 0) notes.push(`고정한 게임의 클립 ${result.skippedProtected}개는 남겼습니다.`)
  if (result.missing > 0) notes.push(`그사이 없어진 ${result.missing}개는 건너뛰었습니다.`)
  return notes.join(' ')
}

export function orphanConfirmLabel(count: number): string {
  return `영상이 없는 클립 정보 ${count}개(정보·썸네일·재생용 변환 영상)를 삭제합니다. 영상이 잠시 뺀 드라이브에 있다면 지우지 마세요.`
}

export function formatDay(iso: string | null): string {
  if (!iso) return ''
  const d = new Date(iso)
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}
