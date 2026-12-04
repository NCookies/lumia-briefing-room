import assert from 'node:assert/strict'
import test from 'node:test'

import { TAG_FILTERS, filterCandidates, tagFilterCounts } from '../src/candidateFilter.ts'
import type { Candidate } from '../src/games.ts'

const cand = (id: string, tags: string[], user: Candidate['user'] = {}): Candidate => ({ id, start: 0, end: 10, title: id, tags, certain: false, user })

const SET = [
  cand('g_01', ['kill', 'assist']),
  cand('g_02', ['death']),
  cand('g_03', ['no_result']),
  cand('g_04', ['kill']),
  cand('g_u1', []),
  cand('g_05', ['assist'], { dismissed: true }),
]

const ids = (cs: Candidate[]) => cs.map((c) => c.id)

test('필터 칩은 전체·킬·어시·데스 순이다', () => {
  assert.deepEqual(TAG_FILTERS.map((f) => f.id), ['all', 'kill', 'assist', 'death'])
  assert.deepEqual(TAG_FILTERS.map((f) => f.label), ['전체', '킬', '어시', '데스'])
})

test('전체는 아무것도 거르지 않는다', () => {
  assert.deepEqual(ids(filterCandidates(SET, 'all')), ids(SET))
})

test('태그를 하나라도 가진 후보가 남고 직접 추가한 구간은 늘 남는다', () => {
  assert.deepEqual(ids(filterCandidates(SET, 'kill')), ['g_01', 'g_04', 'g_u1'])
  assert.deepEqual(ids(filterCandidates(SET, 'assist')), ['g_01', 'g_u1', 'g_05'])
  assert.deepEqual(ids(filterCandidates(SET, 'death')), ['g_02', 'g_u1'])
})

test('개수는 삭제한 후보를 빼고 세며 직접 추가한 구간은 모든 칩에 센다', () => {
  assert.deepEqual(tagFilterCounts(SET), { all: 5, kill: 3, assist: 2, death: 2 })
  assert.deepEqual(tagFilterCounts([]), { all: 0, kill: 0, assist: 0, death: 0 })
})
