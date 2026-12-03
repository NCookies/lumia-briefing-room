import type { CleanupResult, RetentionSettings } from './retention'

const BASE = '/api'

async function jsonOrThrow<T>(res: Response, action: string): Promise<T> {
  if (!res.ok) {
    let detail = ''
    try {
      detail = (await res.json()).detail ?? ''
    } catch {
      // 본문이 JSON 이 아니면 상태 코드만 보여준다
    }
    throw new Error(`${action}에 실패했습니다 (${res.status})${detail ? `: ${detail}` : ''}`)
  }
  return res.json()
}

const postJson = (url: string, body: unknown, method = 'POST') =>
  fetch(url, { method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })

export async function pickFolder(initial: string, title?: string): Promise<string | null> {
  const { path } = await jsonOrThrow<{ path: string | null }>(
    await postJson(`${BASE}/fs/pick-folder`, { initial, title }),
    '폴더 선택',
  )
  return path
}

export async function exportClip(id: string, dir: string, filename: string): Promise<{ path: string }> {
  return jsonOrThrow(await postJson(`${BASE}/clips/${id}/export`, { dir, filename }), '저장')
}

export async function getExportDefault(): Promise<string> {
  const cfg = await jsonOrThrow<{ paths?: { exportDefault?: string | null } }>(
    await fetch(`${BASE}/config`),
    '설정 불러오기',
  )
  return cfg.paths?.exportDefault ?? ''
}

export async function getNickname(): Promise<string> {
  const cfg = await jsonOrThrow<{ player?: { nickname?: string } }>(await fetch(`${BASE}/config`), '설정 불러오기')
  return cfg.player?.nickname ?? ''
}

export async function setNickname(nickname: string): Promise<void> {
  await jsonOrThrow(await postJson(`${BASE}/config`, { player: { nickname } }, 'PUT'), '설정 저장')
}

export async function getRetention(): Promise<RetentionSettings> {
  const cfg = await jsonOrThrow<{ retention: RetentionSettings }>(await fetch(`${BASE}/config`), '설정 불러오기')
  return cfg.retention
}

export async function setRetention(retention: RetentionSettings): Promise<void> {
  await jsonOrThrow(await postJson(`${BASE}/config`, { retention }, 'PUT'), '설정 저장')
}

export async function runCleanup(dryRun: boolean, retention?: Partial<RetentionSettings>): Promise<CleanupResult> {
  return jsonOrThrow(await postJson(`${BASE}/cleanup`, retention ? { dryRun, retention } : { dryRun }), '자동 정리')
}

export interface CleanupUsage {
  steamBytes: number
  vodBytes: number
  fullVideoBytes: number
  autoClipBytes: number
  autoClipCount: number
  totalBytes: number
  limitGb: number | null
  autoCleanEnabled: boolean
  budgetVersion: number
}

export async function getCleanupUsage(): Promise<CleanupUsage> {
  return jsonOrThrow(await fetch(`${BASE}/cleanup/usage`), '용량 불러오기')
}

export interface CleanupRule {
  pending: boolean
  budgetVersion: number
  preview: CleanupResult | null
  usage: CleanupUsage | null
}

export async function getCleanupRule(): Promise<CleanupRule> {
  return jsonOrThrow(await fetch(`${BASE}/cleanup/rule`), '자동 정리 규칙')
}

export async function acceptCleanupRule(maxTotalGb?: number | null): Promise<CleanupRule> {
  return jsonOrThrow(await postJson(`${BASE}/cleanup/rule`, maxTotalGb === undefined ? {} : { maxTotalGb }), '자동 정리 규칙')
}

export type SaveMode = 'auto' | 'manual'

export async function getSaveMode(): Promise<SaveMode> {
  const cfg = await jsonOrThrow<{ clip?: { saveMode?: SaveMode } }>(await fetch(`${BASE}/config`), '설정 불러오기')
  return cfg.clip?.saveMode === 'auto' ? 'auto' : 'manual'
}

export async function setSaveMode(saveMode: SaveMode): Promise<void> {
  await jsonOrThrow(await postJson(`${BASE}/config`, { clip: { saveMode } }, 'PUT'), '설정 저장')
}

export async function getConfirmDelete(): Promise<boolean> {
  const cfg = await jsonOrThrow<{ ui?: { confirmDelete?: boolean } }>(await fetch(`${BASE}/config`), '설정 불러오기')
  return cfg.ui?.confirmDelete ?? true
}

export async function setConfirmDelete(confirmDelete: boolean): Promise<void> {
  await jsonOrThrow(await postJson(`${BASE}/config`, { ui: { confirmDelete } }, 'PUT'), '설정 저장')
}

export async function getDeleteMode(): Promise<'recycle' | 'permanent'> {
  const cfg = await jsonOrThrow<{ ui?: { deleteMode?: 'recycle' | 'permanent' } }>(
    await fetch(`${BASE}/config`), '설정 불러오기',
  )
  return cfg.ui?.deleteMode ?? 'recycle'
}

export async function setDeleteMode(deleteMode: 'recycle' | 'permanent'): Promise<void> {
  await jsonOrThrow(await postJson(`${BASE}/config`, { ui: { deleteMode } }, 'PUT'), '설정 저장')
}

export async function getProxyPrefetch(): Promise<boolean> {
  const cfg = await jsonOrThrow<{ encode?: { proxy?: { prefetch?: boolean } } }>(await fetch(`${BASE}/config`), '설정 불러오기')
  return cfg.encode?.proxy?.prefetch ?? true
}

export async function setProxyPrefetch(prefetch: boolean): Promise<void> {
  await jsonOrThrow(await postJson(`${BASE}/config`, { encode: { proxy: { prefetch } } }, 'PUT'), '설정 저장')
}

export async function getNotifyAnalysisDone(): Promise<boolean> {
  const cfg = await jsonOrThrow<{ ui?: { notifyAnalysisDone?: boolean } }>(await fetch(`${BASE}/config`), '설정 불러오기')
  return cfg.ui?.notifyAnalysisDone ?? true
}

export async function setNotifyAnalysisDone(notifyAnalysisDone: boolean): Promise<void> {
  await jsonOrThrow(await postJson(`${BASE}/config`, { ui: { notifyAnalysisDone } }, 'PUT'), '설정 저장')
}

export async function setExportDefault(dir: string): Promise<void> {
  await jsonOrThrow(await postJson(`${BASE}/config`, { paths: { exportDefault: dir } }, 'PUT'), '설정 저장')
}

export async function getAutoStart(): Promise<boolean> {
  const cfg = await jsonOrThrow<{ ui?: { autoStart?: boolean } }>(await fetch(`${BASE}/config`), '설정 불러오기')
  return cfg.ui?.autoStart ?? true
}

export async function setAutoStart(autoStart: boolean): Promise<void> {
  await jsonOrThrow(await postJson(`${BASE}/config`, { ui: { autoStart } }, 'PUT'), '설정 저장')
}
