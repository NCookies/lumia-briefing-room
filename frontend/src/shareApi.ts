const BASE = '/api/share'

export interface ShareLink {
  shareId: string
  pageUrl: string
  clipId?: string
  lifetimeDays: number
  sizeBytes: number
  durationSec: number
  createdAt: string
  expiresAt: string
}

export type ShareStatus =
  | { available: false; reason: 'off' | 'no-endpoint' | 'server-off' | 'unreachable' }
  | { available: true; lifetimes: number[]; maxDurationSec: number; maxBytes: number }

export interface ClipShareInfo {
  eligible: boolean
  reason: string | null
  durationSec: number
  link: ShareLink | null
}

export interface ShareJob {
  jobId: string
  clipId: string
  state: 'running' | 'done' | 'failed'
  stage: 'encode' | 'upload' | 'done'
  progress: number
  message: string
  link: ShareLink | null
}

export interface ShareLinks {
  links: ShareLink[]
  source: 'server' | 'local'
  message?: string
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

let statusCache: Promise<ShareStatus> | null = null

/** 공유 가능 여부는 앱을 연 동안 한 번만 묻는다(서버 쪽도 캐시한다). 실패하면 다음에 다시 묻는다. */
export function getShareStatus(): Promise<ShareStatus> {
  if (!statusCache) {
    statusCache = fetch(`${BASE}/status`)
      .then((res) => jsonOrThrow<ShareStatus>(res, '공유 상태 확인'))
      .catch((e: Error) => {
        statusCache = null
        throw e
      })
  }
  return statusCache
}

export async function getClipShare(clipId: string): Promise<ClipShareInfo> {
  return jsonOrThrow(await fetch(`${BASE}/clips/${encodeURIComponent(clipId)}`), '공유 정보 확인')
}

export async function startShare(clipId: string, lifetimeDays: number): Promise<string> {
  const res = await fetch(`${BASE}/clips/${encodeURIComponent(clipId)}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ lifetimeDays }),
  })
  return (await jsonOrThrow<{ jobId: string }>(res, '공유 시작')).jobId
}

export async function getShareJob(jobId: string): Promise<ShareJob> {
  return jsonOrThrow(await fetch(`${BASE}/jobs/${encodeURIComponent(jobId)}`), '공유 진행 확인')
}

export async function getShareLinks(): Promise<ShareLinks> {
  return jsonOrThrow(await fetch(`${BASE}/links`), '공유한 링크 불러오기')
}

export async function deleteShareLink(shareId: string): Promise<boolean> {
  const res = await fetch(`${BASE}/links/${encodeURIComponent(shareId)}`, { method: 'DELETE' })
  return (await jsonOrThrow<{ deleted: boolean }>(res, '공유 링크 삭제')).deleted
}
