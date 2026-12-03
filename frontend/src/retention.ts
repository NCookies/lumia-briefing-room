export interface RetentionSettings {
  autoCleanEnabled: boolean
  deleteMode: 'recycle' | 'permanent'
  maxAgeDays: number | null
  maxCount: number | null
  maxTotalGb: number | null
  protectPinned: boolean
  protectTags: string[]
  keepGameRecords: boolean
  preserveBeforeDelete: boolean
  budgetVersion?: number
}

export interface CleanupResult {
  toDelete: number
  autoClips?: number
  bytesToFree: number
  applied: boolean
  preserveClips?: number
  heldBack?: number
}

export function parseLimit(text: string): number | null {
  const value = Number(text.trim())
  return text.trim() !== '' && Number.isFinite(value) && value > 0 ? value : null
}

export function formatBytes(bytes: number): string {
  if (bytes >= 1024 ** 3) return `${(bytes / 1024 ** 3).toFixed(2)} GB`
  if (bytes >= 1024 ** 2) return `${(bytes / 1024 ** 2).toFixed(1)} MB`
  if (bytes >= 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${bytes} B`
}

export function describeCleanup(result: CleanupResult): string {
  const notes: string[] = []
  const parts: string[] = []
  if (result.toDelete > 0) parts.push(`풀영상 ${result.toDelete}개`)
  if (result.autoClips) parts.push(`자동 보관 클립 ${result.autoClips}개`)
  if (parts.length > 0) notes.push(`${parts.join(' · ')} 삭제 · ${formatBytes(result.bytesToFree)}`)
  if (result.preserveClips) notes.push(`지우기 전에 클립 ${result.preserveClips}개를 남깁니다`)
  if (result.heldBack) notes.push(`클립을 남기지 못한 ${result.heldBack}개는 지우지 않았습니다`)
  return notes.length > 0 ? notes.join(' · ') : '정리할 항목이 없습니다'
}

interface RuleSummary {
  preview: CleanupResult | null
  usage: { autoClipBytes: number; limitGb: number | null } | null
}

/** 새 자동 정리 규칙(자동 보관 클립도 한도에 셈)을 아직 확인하지 않은 사용자에게 보이는 안내. */
export function ruleNoticeText(rule: RuleSummary): string {
  const clips = rule.usage ? formatBytes(rule.usage.autoClipBytes) : '0 B'
  const limit = rule.usage?.limitGb != null ? `${rule.usage.limitGb}GB` : '용량'
  const what = rule.preview ? describeCleanup(rule.preview) : '정리할 항목이 없습니다'
  return `이제 자동 정리의 ${limit} 한도에 자동 보관 클립(${clips})도 셉니다. 새 규칙을 적용하면 다음 정리 때: ${what}. 적용하기 전까지는 전처럼 풀영상만 정리합니다.`
}
