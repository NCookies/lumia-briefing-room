import type { GameSummary } from './games.ts'

export type MatchKind = 'normal' | 'rank' | 'rumble_out' | 'cobalt'

export const MATCH_KINDS: { id: MatchKind; label: string }[] = [
  { id: 'normal', label: '일반' },
  { id: 'rank', label: '랭크' },
  { id: 'rumble_out', label: '럼블 아웃' },
  { id: 'cobalt', label: '코발트' },
]

export interface GameFilter {
  /** 켠 종류(비면 모든 종류). 여럿이면 그중 하나에 드는 게임. */
  kinds: MatchKind[]
  pinnedOnly: boolean
}

export const EMPTY_GAME_FILTER: GameFilter = { kinds: [], pinnedOnly: false }

/** 코발트는 `gameMode`, 나머지는 결과 화면에서 판독한 `matchType`. 판독하지 못했으면 null(종류 필터에는 걸리지 않는다). */
export function gameKind(g: Pick<GameSummary, 'gameMode' | 'matchResult'>): MatchKind | null {
  if (g.gameMode === 'cobalt') return 'cobalt'
  const type = g.matchResult?.matchType
  return type === 'normal' || type === 'rank' || type === 'rumble_out' ? type : null
}

export function filterActive(f: GameFilter): boolean {
  return f.kinds.length > 0 || f.pinnedOnly
}

export function toggleKind(f: GameFilter, kind: MatchKind): GameFilter {
  return { ...f, kinds: f.kinds.includes(kind) ? f.kinds.filter((k) => k !== kind) : [...f.kinds, kind] }
}

export function togglePinned(f: GameFilter): GameFilter {
  return { ...f, pinnedOnly: !f.pinnedOnly }
}

export function filterGames<T extends Pick<GameSummary, 'gameMode' | 'matchResult' | 'pinned'>>(games: T[], f: GameFilter): T[] {
  if (!filterActive(f)) return games
  return games.filter((g) => {
    if (f.pinnedOnly && !g.pinned) return false
    if (f.kinds.length === 0) return true
    const kind = gameKind(g)
    return kind !== null && f.kinds.includes(kind)
  })
}

export function kindCounts(games: Pick<GameSummary, 'gameMode' | 'matchResult'>[]): Record<MatchKind, number> {
  const counts: Record<MatchKind, number> = { normal: 0, rank: 0, rumble_out: 0, cobalt: 0 }
  for (const g of games) {
    const kind = gameKind(g)
    if (kind) counts[kind] += 1
  }
  return counts
}
