import assert from 'node:assert/strict'
import test from 'node:test'

import { AUTO_ARCHIVE, DEFAULT_FORM, criteriaFrom, deleteConfirmLabel, deleteResultMessage, orphanConfirmLabel, previewSummary } from '../src/clipCleanup.ts'
import type { CleanupPreview } from '../src/clipCleanupApi.ts'

const MB = 1024 ** 2

function preview(auto: [number, number], user: [number, number], protectedCount = 0): CleanupPreview {
  return {
    enabled: true,
    count: auto[0] + user[0],
    totalBytes: auto[1] + user[1],
    auto: { count: auto[0], bytes: auto[1] },
    user: { count: user[0], bytes: user[1] },
    protected: { count: protectedCount, bytes: 0 },
    items: [],
    categories: [],
    games: [],
  }
}

test('the form starts on the auto archive category, every period and every game', () => {
  assert.deepEqual(DEFAULT_FORM.categories, [AUTO_ARCHIVE])
  assert.deepEqual(criteriaFrom(DEFAULT_FORM), { categories: [AUTO_ARCHIVE] })
})

test('the period and the game become criteria only when chosen', () => {
  assert.deepEqual(criteriaFrom({ ...DEFAULT_FORM, period: 'older', olderThanDays: 14, gameKey: 'g1' }), {
    categories: [AUTO_ARCHIVE],
    olderThanDays: 14,
    gameKeys: ['g1'],
  })
  assert.deepEqual(criteriaFrom({ ...DEFAULT_FORM, period: 'range', dateFrom: '2026-11-01', dateTo: '' }), {
    categories: [AUTO_ARCHIVE],
    dateFrom: '2026-11-01',
  })
})

test('a bad number of days falls back to no age criterion instead of sending garbage', () => {
  assert.deepEqual(criteriaFrom({ ...DEFAULT_FORM, period: 'older', olderThanDays: Number.NaN }), { categories: [AUTO_ARCHIVE] })
})

test('the summary separates auto archived clips from clips the user archived', () => {
  assert.equal(previewSummary(preview([10, 100 * MB], [0, 0])), '클립 10개 · 100.0 MB — 자동 보관 10개')
  assert.equal(
    previewSummary(preview([3, 30 * MB], [2, 20 * MB], 4)),
    '클립 5개 · 50.0 MB — 자동 보관 3개, 보관한 클립 2개 · 고정한 게임의 클립 4개는 남깁니다',
  )
  assert.equal(previewSummary(preview([0, 0], [0, 0])), '조건에 맞는 클립이 없습니다')
})

test('the confirmation warns when clips the user archived are included', () => {
  assert.equal(deleteConfirmLabel(preview([10, 100 * MB], [0, 0])), '클립 10개(100.0 MB)를 삭제합니다. 모두 자동 보관 클립입니다.')
  assert.equal(
    deleteConfirmLabel(preview([3, 30 * MB], [2, 20 * MB])),
    '클립 5개(50.0 MB)를 삭제합니다. 자동 보관 3개, 직접 보관한 클립(보관함·내 카테고리) 2개가 들어 있습니다.',
  )
})

test('the result says how many were deleted and what was left alone', () => {
  assert.equal(deleteResultMessage({ deleted: 3, freedBytes: 3 * MB, skippedProtected: 0, missing: 0 }), '클립 3개를 삭제했습니다 (3.0 MB).')
  assert.equal(
    deleteResultMessage({ deleted: 1, freedBytes: MB, skippedProtected: 1, missing: 2 }),
    '클립 1개를 삭제했습니다 (1.0 MB). 고정한 게임의 클립 1개는 남겼습니다. 그사이 없어진 2개는 건너뛰었습니다.',
  )
})

test('the orphan confirmation reminds that the video may be on another drive', () => {
  assert.equal(
    orphanConfirmLabel(2),
    '영상이 없는 클립 정보 2개(정보·썸네일·재생용 변환 영상)를 삭제합니다. 영상이 잠시 뺀 드라이브에 있다면 지우지 마세요.',
  )
})
