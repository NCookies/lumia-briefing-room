import type { DeleteMode } from './deleteConfirm.ts'

const BASE = '/api/clip-cleanup'

export interface CleanupCriteria {
  categories?: string[]
  olderThanDays?: number
  dateFrom?: string
  dateTo?: string
  gameKeys?: string[]
}

export interface Tally {
  count: number
  bytes: number
}

export interface CleanupItem {
  relPath: string
  id: string | null
  title: string
  category: string
  gameKey: string | null
  when: string | null
  sizeBytes: number
  userArchived: boolean
}

export interface CleanupGame {
  key: string
  label: string
  when: string | null
  pinned: boolean
  count: number
}

export interface CleanupPreview {
  enabled: boolean
  count: number
  totalBytes: number
  auto: Tally
  user: Tally
  protected: Tally
  items: CleanupItem[]
  categories: ({ name: string } & Tally)[]
  games: CleanupGame[]
}

export interface CleanupResult {
  deleted: number
  freedBytes: number
  skippedProtected: number
  missing: number
}

export interface Orphan {
  key: string
  id: string
  source: 'steam' | 'vod'
  title: string
  when: string | null
  gameKey: string | null
  files: number
  bytes: number
}

export interface OrphanList {
  enabled: boolean
  reachable: boolean
  orphans: Orphan[]
}

async function jsonOrThrow<T>(res: Response, action: string): Promise<T> {
  if (!res.ok) {
    let detail = ''
    try {
      detail = (await res.json()).detail ?? ''
    } catch {
      // 본문이 JSON 이 아니면 상태 코드만 보여준다
    }
    throw new Error(detail || `${action}에 실패했습니다 (${res.status})`)
  }
  return res.json()
}

const post = (url: string, body: unknown) =>
  fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })

export async function previewCleanup(criteria: CleanupCriteria): Promise<CleanupPreview> {
  return jsonOrThrow(await post(`${BASE}/preview`, criteria), '정리할 클립 찾기')
}

export async function deleteCleanup(items: string[], mode: DeleteMode): Promise<CleanupResult> {
  return jsonOrThrow(await post(`${BASE}/delete`, { items, mode }), '일괄 삭제')
}

export async function getOrphans(): Promise<OrphanList> {
  return jsonOrThrow(await fetch(`${BASE}/orphans`), '남은 정보 찾기')
}

export async function deleteOrphans(keys: string[], mode: DeleteMode): Promise<{ deleted: number; skipped: number }> {
  return jsonOrThrow(await post(`${BASE}/orphans/delete`, { keys, mode }), '남은 정보 삭제')
}
