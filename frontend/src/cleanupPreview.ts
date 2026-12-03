export type CleanupReason = 'age' | 'count' | 'size'

export interface CleanupPreviewEntry {
  reason: CleanupReason
  dueAt: string | null
  preserveCount?: number
  /** 풀영상이 지워지는가(옛 서버 응답엔 없다 = 풀영상). */
  fullVideo?: boolean
  /** 이 게임에서 지워질 `자동 보관` 클립 수. */
  autoClips?: number
}

export type CleanupPreviewMap = Record<string, CleanupPreviewEntry>

const MS_PER_DAY = 24 * 60 * 60 * 1000

/** plan-ui.md §0 "자동 정리 삭제 예정 표시" — 나이 기준은 "N일 후", 개수·용량 기준은 "한도 초과로". */
export function cleanupReasonLabel(entry: CleanupPreviewEntry, now: Date = new Date()): string {
  if (entry.reason !== 'age' || !entry.dueAt) return '한도 초과로 삭제 예정'
  const daysLeft = Math.ceil((new Date(entry.dueAt).getTime() - now.getTime()) / MS_PER_DAY)
  return daysLeft <= 0 ? '곧 삭제 예정' : `${daysLeft}일 후 삭제 예정`
}

/** 개수·용량 기준은 클립 집합이 바뀌면 대상이 달라질 수 있다는 툴팁이 붙는다(§0 (4)). */
export function cleanupReasonTooltip(entry: CleanupPreviewEntry): string | undefined {
  return entry.reason === 'age' ? undefined : '클립 구성이 바뀌면 달라질 수 있는 현재 기준 예상입니다'
}

/** 게임 행 배지는 그 게임의 클립이 전부 삭제 예정일 때만 표시한다(§0 (1)) — 가장 급한(가까운) 사유를 고른다. */
export function gameCleanupEntry(clipIds: string[], preview: CleanupPreviewMap): CleanupPreviewEntry | null {
  if (clipIds.length === 0) return null
  const entries = clipIds.map((id) => preview[id])
  if (entries.some((e) => e === undefined)) return null

  const ageEntries = entries.filter((e): e is CleanupPreviewEntry => e.reason === 'age' && e.dueAt !== null)
  if (ageEntries.length > 0) {
    return ageEntries.reduce((soonest, e) => (e.dueAt! < soonest.dueAt! ? e : soonest))
  }
  return entries[0]
}

/** 이 게임에서 다음 자동 정리 때 무엇이 지워지는지 배지 글자. 지울 것이 없으면 null. */
export function dueBadge(entry: CleanupPreviewEntry, hasFullVideo: boolean, now: Date = new Date()): string | null {
  const clips = entry.autoClips ?? 0
  if (entry.fullVideo !== false && hasFullVideo) {
    return clips > 0 ? `${cleanupReasonLabel(entry, now)} · 자동 보관 클립 ${clips}개 포함` : cleanupReasonLabel(entry, now)
  }
  return clips > 0 ? `자동 보관 클립 ${clips}개 삭제 예정` : null
}

/** 켜져 있으면 삭제 예정인(풀영상이 지워지거나 `자동 보관` 클립이 지워질) 게임만 남긴다. */
export function onlyDueGames<T extends { key: string; hasFullVideo: boolean }>(
  games: T[],
  preview: CleanupPreviewMap,
  dueOnly: boolean,
): T[] {
  return dueOnly ? games.filter((g) => preview[g.key] !== undefined && dueBadge(preview[g.key], g.hasFullVideo) !== null) : games
}

/** 지우기 전 보존이 켜져 있을 때 그 게임에서 남길 클립 수 안내. */
export function preserveLabel(entry: CleanupPreviewEntry): string | null {
  return entry.preserveCount ? `지우기 전에 클립 ${entry.preserveCount}개를 남깁니다` : null
}
