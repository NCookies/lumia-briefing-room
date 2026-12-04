import type { RebuildStatus } from './legacyGame'
import type { ReanalyzeMode, ReanalyzeStatus } from './reanalyze'
import type { GameEditPatch } from './gameEdit'
import type { PortraitFrame, PortraitSave } from './portraitEdit'
import type { ClipSource } from './clipViewer'
import type { Candidate, CandidateUser, GameDetail, GameSummary } from './games'

const BASE = '/api/games'

async function jsonOrThrow<T>(res: Response, action: string): Promise<T> {
  if (!res.ok) {
    let detail = ''
    try {
      detail = (await res.json()).detail ?? ''
    } catch {
      // 본문이 JSON 이 아니어도 상태 코드로 알린다
    }
    throw new Error(detail || `${action}에 실패했습니다 (${res.status})`)
  }
  return res.json()
}

export interface GameListResult {
  games: GameSummary[]
  /** 저장 폴더 드라이브가 빠져 있으면 그 폴더(목록이 비어 있는 이유). */
  storageMissing: string | null
}

/** `q` 가 있으면 서버가 맞는 게임만 돌려주고 각 게임에 어디서 찾았는지(`match`)를 붙인다. */
export async function getGameList(source: 'steam' | 'vod' | 'all' = 'steam', q = ''): Promise<GameListResult> {
  const query = q.trim() ? `&q=${encodeURIComponent(q.trim())}` : ''
  const body = await jsonOrThrow<{ games: GameSummary[]; storageMissing?: string }>(
    await fetch(`${BASE}?source=${source}${query}`),
    '게임 목록 불러오기',
  )
  return { games: body.games, storageMissing: body.storageMissing ?? null }
}

export async function getGames(source: 'steam' | 'vod' | 'all' = 'steam', q = ''): Promise<GameSummary[]> {
  return (await getGameList(source, q)).games
}

export class GameNotFoundError extends Error {}

/** 클립을 만든 게임·후보. 이어진 게임이 없으면(앱 밖 영상·게임 기록이 지워진 클립) null. */
export async function getClipSource(clipId: string): Promise<ClipSource | null> {
  const res = await fetch(`${BASE}/by-clip/${encodeURIComponent(clipId)}`)
  if (res.status === 404) return null
  return jsonOrThrow<ClipSource>(res, '클립의 게임 찾기')
}

export async function getGame(key: string): Promise<GameDetail> {
  const res = await fetch(`${BASE}/${key}`)
  if (res.status === 404) throw new GameNotFoundError('게임을 찾을 수 없습니다')
  return jsonOrThrow(res, '게임 불러오기')
}

export const gameVideoUrl = (key: string) => `${BASE}/${key}/video`
export const gameAssetUrl = (key: string, name: string) => `${BASE}/${key}/asset/${name}`

const send = (method: string, url: string, body?: unknown) =>
  fetch(url, {
    method,
    headers: { 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  })

export async function setGamePinned(key: string, pinned: boolean): Promise<GameSummary> {
  return jsonOrThrow(await send('PATCH', `${BASE}/${key}`, { pinned }), '고정')
}

/** 게임 정보 수정하기 저장: 바뀐 순위·TK/K/A(고치면 잠기고 서버가 그 게임의 클립에도 같은 값을 쓴다)와 제목(`null` 은 제목 없음). */
export async function saveGameInfo(key: string, body: { matchResult?: GameEditPatch; title?: string | null }): Promise<GameSummary> {
  return jsonOrThrow(await send('PATCH', `${BASE}/${key}`, body), '게임 정보 저장')
}

export type CandidatePatch = Partial<Pick<CandidateUser, 'start' | 'end' | 'dismissed' | 'title'>> & { label?: 'combat' | 'hunt' | null }

export async function patchCandidate(key: string, id: string, patch: CandidatePatch): Promise<Candidate> {
  return jsonOrThrow(await send('PATCH', `${BASE}/${key}/candidates/${id}`, patch), '후보 수정')
}

export async function addCandidate(key: string, start: number, end: number, title?: string): Promise<Candidate> {
  return jsonOrThrow(await send('POST', `${BASE}/${key}/candidates`, { start, end, title }), '구간 추가')
}

export async function deleteCandidate(key: string, id: string): Promise<void> {
  await jsonOrThrow(await send('DELETE', `${BASE}/${key}/candidates/${id}`), '구간 삭제')
}

export interface ArchiveResult {
  clipId: string
  category: string | null
}

/** 후보를 클립으로 만들어 카테고리에 보관한다(이미 보관했으면 고친 범위를 반영해 다시 저장). */
export async function saveCandidate(key: string, id: string, category?: string): Promise<ArchiveResult> {
  return jsonOrThrow(await send('POST', `${BASE}/${key}/candidates/${id}/save`, { category }), '보관')
}

export interface BatchResult {
  saved: { candidateId: string; clipId: string }[]
  failed: { candidateId: string; error: string }[]
}

export async function saveBatch(key: string, mode: 'all' | 'certain' | 'ids', ids?: string[], category?: string): Promise<BatchResult> {
  return jsonOrThrow(await send('POST', `${BASE}/${key}/save`, { mode, ids, category }), '일괄 보관')
}

export async function startRebuildFullVideo(key: string): Promise<RebuildStatus> {
  return jsonOrThrow(await send('POST', `${BASE}/${key}/full-video`), '풀영상 만들기')
}

export async function getRebuildStatus(key: string): Promise<RebuildStatus> {
  return jsonOrThrow(await fetch(`${BASE}/${key}/full-video/status`), '풀영상 만들기 상태 확인')
}

export interface DeleteGameResult {
  deletedFullVideo: boolean
  deletedClips: number
  keptClips?: number
  freedBytes: number
}

export async function deleteGameFiles(key: string, target: 'fullVideo' | 'clips' | 'both' | 'all'): Promise<DeleteGameResult> {
  return jsonOrThrow(await send('POST', `${BASE}/${key}/delete`, { target }), '삭제')
}

export async function unsaveCandidate(key: string, id: string): Promise<Candidate> {
  return jsonOrThrow(await send('POST', `${BASE}/${key}/candidates/${id}/unsave`), '보관 해제')
}

/** 대기 중인 풀영상 만들기·다시 분석 요청을 취소한다(실행 중인 것은 멈추지 않는다). */
export async function cancelQueuedGameJob(key: string): Promise<void> {
  await jsonOrThrow(await send('DELETE', `${BASE}/${key}/queue`), '대기 취소')
}

export async function getReanalyzePlan(key: string): Promise<ReanalyzeMode | null> {
  return (await jsonOrThrow<{ mode: ReanalyzeMode | null }>(await fetch(`${BASE}/${key}/reanalyze`), '다시 분석 방식 확인')).mode
}

export async function startReanalyze(key: string): Promise<ReanalyzeStatus> {
  return jsonOrThrow(await send('POST', `${BASE}/${key}/reanalyze`), '다시 분석')
}

export async function getReanalyzeStatus(key: string): Promise<ReanalyzeStatus> {
  return jsonOrThrow(await fetch(`${BASE}/${key}/reanalyze/status`), '다시 분석 상태 확인')
}

/** 초상화 고치기: 풀영상 앞부분에서 고를 수 있는 선택 화면 장면(풀영상을 읽으므로 몇 초 걸린다). */
export async function getPortraitFrames(key: string): Promise<PortraitFrame[]> {
  return (await jsonOrThrow<{ frames: PortraitFrame[] }>(await fetch(`${BASE}/${key}/portrait-frames`), '장면 찾기')).frames
}

/** 고친 초상화를 저장하고 잠근다(다시 분석해도 유지, 서버가 그 게임의 클립에도 같은 그림을 쓴다). */
export async function savePortraits(key: string, body: PortraitSave): Promise<GameSummary> {
  return jsonOrThrow(await send('POST', `${BASE}/${key}/portraits`, body), '초상화 저장')
}
