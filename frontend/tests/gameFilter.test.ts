import assert from 'node:assert/strict'
import test from 'node:test'

import { EMPTY_GAME_FILTER, MATCH_KINDS, filterActive, filterGames, gameKind, kindCounts, toggleKind, togglePinned } from '../src/gameFilter.ts'
import type { GameSummary, MatchResult } from '../src/games.ts'

const game = (key: string, over: { mode?: string | null; type?: MatchResult['matchType']; result?: boolean; pinned?: boolean } = {}): GameSummary =>
  ({
    key,
    gameMode: over.mode === undefined ? 'battle_royale' : over.mode,
    matchResult: over.result === false ? null : { placement: 3, matchType: over.type },
    pinned: over.pinned === true,
  }) as GameSummary

const GAMES = [
  game('n1', { type: 'normal' }),
  game('r1', { type: 'rank', pinned: true }),
  game('r2', { type: 'rank' }),
  game('u1', { type: 'rumble_out' }),
  game('c1', { mode: 'cobalt', type: 'normal' }),
  game('x1', { type: 'unknown' }),
  game('x2', { result: false }),
]

const keys = (gs: GameSummary[]) => gs.map((g) => g.key)

test('종류 칩은 일반·랭크·럼블 아웃·코발트 순이다', () => {
  assert.deepEqual(MATCH_KINDS.map((k) => k.label), ['일반', '랭크', '럼블 아웃', '코발트'])
})

test('코발트는 gameMode 로 가르고 나머지는 판독한 종류로 가른다. 판독 못 했으면 어느 종류도 아니다', () => {
  assert.equal(gameKind(GAMES[0]), 'normal')
  assert.equal(gameKind(GAMES[3]), 'rumble_out')
  assert.equal(gameKind(GAMES[4]), 'cobalt')
  assert.equal(gameKind(GAMES[5]), null)
  assert.equal(gameKind(GAMES[6]), null)
})

test('필터가 비어 있으면 전부 보인다', () => {
  assert.equal(filterActive(EMPTY_GAME_FILTER), false)
  assert.deepEqual(keys(filterGames(GAMES, EMPTY_GAME_FILTER)), keys(GAMES))
})

test('종류를 여러 개 켜면 그중 하나에 드는 게임이 보인다', () => {
  const f = toggleKind(toggleKind(EMPTY_GAME_FILTER, 'rank'), 'cobalt')
  assert.equal(filterActive(f), true)
  assert.deepEqual(keys(filterGames(GAMES, f)), ['r1', 'r2', 'c1'])
  assert.deepEqual(toggleKind(f, 'rank').kinds, ['cobalt'])
})

test('고정만 보기는 종류 필터와 겹쳐 쓴다', () => {
  const f = togglePinned(toggleKind(EMPTY_GAME_FILTER, 'rank'))
  assert.deepEqual(keys(filterGames(GAMES, f)), ['r1'])
  assert.deepEqual(keys(filterGames(GAMES, togglePinned(EMPTY_GAME_FILTER))), ['r1'])
  assert.equal(filterActive(togglePinned(EMPTY_GAME_FILTER)), true)
})

test('종류별 개수 — 칩을 켤 수 있는지 판단에 쓴다', () => {
  assert.deepEqual(kindCounts(GAMES), { normal: 1, rank: 2, rumble_out: 1, cobalt: 1 })
  assert.deepEqual(kindCounts([]), { normal: 0, rank: 0, rumble_out: 0, cobalt: 0 })
})
