import { formatBytes } from './retention.ts'

export interface CopyResult {
  copied: number
  missing: number
  totalBytes: number
}

export function copyResultMessage(result: CopyResult): string {
  const paste = '클립보드에 복사했습니다 — Ctrl+V 로 붙여넣으세요'
  if (result.copied === 1 && result.missing === 0) return `${paste} (${formatBytes(result.totalBytes)})`
  const base = `클립 ${result.copied}개를 ${paste} (합계 ${formatBytes(result.totalBytes)})`
  return result.missing > 0 ? `${base}. 파일이 없는 ${result.missing}개는 뺐습니다` : base
}
