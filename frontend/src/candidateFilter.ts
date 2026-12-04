import { isDismissed, type Candidate } from './games.ts'

export type TagFilter = 'all' | 'kill' | 'assist' | 'death'

export const TAG_FILTERS: { id: TagFilter; label: string }[] = [
  { id: 'all', label: '전체' },
  { id: 'kill', label: '킬' },
  { id: 'assist', label: '어시' },
  { id: 'death', label: '데스' },
]

const isUserAdded = (c: Candidate) => c.id.includes('_u')

/** 직접 추가한 구간은 태그가 없어 걸러 내면 방금 만든 구간이 사라지므로 늘 남긴다. */
export function filterCandidates(cands: Candidate[], filter: TagFilter): Candidate[] {
  if (filter === 'all') return cands
  return cands.filter((c) => isUserAdded(c) || c.tags.includes(filter))
}

/** 칩에 적는 개수 = 그 필터를 켰을 때 `후보 N개` 로 보일 수(삭제한 후보 제외, 직접 추가한 구간은 모든 칩에 센다). */
export function tagFilterCounts(cands: Candidate[]): Record<TagFilter, number> {
  const live = cands.filter((c) => !isDismissed(c))
  const count = (f: TagFilter) => filterCandidates(live, f).length
  return { all: count('all'), kill: count('kill'), assist: count('assist'), death: count('death') }
}
