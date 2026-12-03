import assert from 'node:assert/strict'
import test from 'node:test'

import {
  cleanupReasonLabel,
  cleanupReasonTooltip,
  gameCleanupEntry,
  type CleanupPreviewMap,
} from '../src/cleanupPreview.ts'

const NOW = new Date('2026-09-28T00:00:00Z')

test('age reason counts whole days remaining until dueAt', () => {
  assert.equal(cleanupReasonLabel({ reason: 'age', dueAt: '2026-10-01T00:00:00Z' }, NOW), '3일 후 삭제 예정')
})

test('age reason already past its dueAt says it is about to be deleted', () => {
  assert.equal(cleanupReasonLabel({ reason: 'age', dueAt: '2026-09-27T00:00:00Z' }, NOW), '곧 삭제 예정')
})

test('count and size reasons share the same generic label', () => {
  assert.equal(cleanupReasonLabel({ reason: 'count', dueAt: null }, NOW), '한도 초과로 삭제 예정')
  assert.equal(cleanupReasonLabel({ reason: 'size', dueAt: null }, NOW), '한도 초과로 삭제 예정')
})

test('only count/size reasons get the "current estimate" tooltip', () => {
  assert.equal(cleanupReasonTooltip({ reason: 'age', dueAt: '2026-10-01T00:00:00Z' }), undefined)
  assert.equal(typeof cleanupReasonTooltip({ reason: 'count', dueAt: null }), 'string')
})

test('game entry is null unless every clip in the game is pending deletion', () => {
  const preview: CleanupPreviewMap = { a: { reason: 'age', dueAt: '2026-10-01T00:00:00Z' } }
  assert.equal(gameCleanupEntry(['a', 'b'], preview), null)
  assert.equal(gameCleanupEntry([], preview), null)
})

test('game entry picks the soonest age-based reason among the game clips', () => {
  const preview: CleanupPreviewMap = {
    a: { reason: 'age', dueAt: '2026-10-05T00:00:00Z' },
    b: { reason: 'age', dueAt: '2026-10-01T00:00:00Z' },
  }
  assert.deepEqual(gameCleanupEntry(['a', 'b'], preview), { reason: 'age', dueAt: '2026-10-01T00:00:00Z' })
})

test('game entry falls back to a count/size reason when no clip has an age reason', () => {
  const preview: CleanupPreviewMap = {
    a: { reason: 'count', dueAt: null },
    b: { reason: 'count', dueAt: null },
  }
  assert.deepEqual(gameCleanupEntry(['a', 'b'], preview), { reason: 'count', dueAt: null })
})

test('onlyDueGames keeps games with a preview entry and a full video', async () => {
  const { onlyDueGames } = await import('../src/cleanupPreview.ts')
  const games = [
    { key: 'a', hasFullVideo: true },
    { key: 'b', hasFullVideo: true },
    { key: 'c', hasFullVideo: false },
  ]
  const preview: CleanupPreviewMap = {
    a: { reason: 'size', dueAt: null },
    c: { reason: 'size', dueAt: null },
  }
  assert.deepEqual(onlyDueGames(games, preview, true).map((g) => g.key), ['a'])
  assert.equal(onlyDueGames(games, preview, false).length, 3)
})

test('onlyDueGames also keeps games whose auto-archived clips are due even when the full video stays', async () => {
  const { onlyDueGames } = await import('../src/cleanupPreview.ts')
  const games = [
    { key: 'clipsOnly', hasFullVideo: false },
    { key: 'kept', hasFullVideo: true },
  ]
  const preview: CleanupPreviewMap = {
    clipsOnly: { reason: 'size', dueAt: null, fullVideo: false, autoClips: 2 },
    kept: { reason: 'size', dueAt: null, fullVideo: false, autoClips: 0 },
  }
  assert.deepEqual(onlyDueGames(games, preview, true).map((g) => g.key), ['clipsOnly'])
})

test('dueBadge names what goes: the full video, the auto-archived clips or both', async () => {
  const { dueBadge } = await import('../src/cleanupPreview.ts')
  assert.equal(dueBadge({ reason: 'size', dueAt: null }, true, NOW), '한도 초과로 삭제 예정')
  assert.equal(dueBadge({ reason: 'size', dueAt: null, fullVideo: true, autoClips: 3 }, true, NOW), '한도 초과로 삭제 예정 · 자동 보관 클립 3개 포함')
  assert.equal(dueBadge({ reason: 'size', dueAt: null, fullVideo: false, autoClips: 2 }, false, NOW), '자동 보관 클립 2개 삭제 예정')
  assert.equal(dueBadge({ reason: 'size', dueAt: null, fullVideo: true, autoClips: 0 }, false, NOW), null)
})

test('preserveLabel shows how many clips are kept before deleting', async () => {
  const { preserveLabel } = await import('../src/cleanupPreview.ts')
  assert.equal(preserveLabel({ reason: 'size', dueAt: null, preserveCount: 3 }), '지우기 전에 클립 3개를 남깁니다')
  assert.equal(preserveLabel({ reason: 'size', dueAt: null, preserveCount: 0 }), null)
  assert.equal(preserveLabel({ reason: 'size', dueAt: null }), null)
})
