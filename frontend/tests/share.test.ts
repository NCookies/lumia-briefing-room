import assert from 'node:assert/strict'
import test from 'node:test'

import { canShare, clipLength, expiryLabel, linkSizeLabel, stageLabel, tooLongMessage } from '../src/share.ts'

const on = { available: true as const, lifetimes: [30, 90], maxDurationSec: 180, maxBytes: 1 }
const clip = { eligible: true, reason: null, durationSec: 20, link: null }

test('the share button needs both the server and the clip to allow it', () => {
  assert.equal(canShare(on, clip), true)
  assert.equal(canShare(null, clip), false)
  assert.equal(canShare({ available: false, reason: 'off' }, clip), false)
  assert.equal(canShare(on, { ...clip, eligible: false, reason: 'x' }), false)
  assert.equal(canShare(on, null), false)
})

test('clip length is M:SS', () => {
  assert.equal(clipLength(12), '0:12')
  assert.equal(clipLength(125.4), '2:05')
})

test('a clip over the limit explains how to shorten it', () => {
  assert.equal(tooLongMessage(181, 180), '180초보다 긴 클립은 공유할 수 없습니다. 자르기로 줄인 뒤 공유해 주세요')
  assert.equal(tooLongMessage(180, 180), null)
  assert.equal(tooLongMessage(900, 0), null)
})

test('expiry shows the days left and the date', () => {
  const now = new Date('2026-12-04T12:00:00Z')
  assert.equal(expiryLabel('2027-01-03T12:00:00Z', now), '30일 남음 · 2027-01-03 까지')
  assert.equal(expiryLabel('2026-12-04T13:00:00Z', now), '1일 남음 · 2026-12-04 까지')
  assert.equal(expiryLabel('2026-12-01T00:00:00Z', now), '만료됨 · 2026-12-01')
  assert.equal(expiryLabel('nope', now), '')
})

test('size uses the shared byte format', () => {
  assert.equal(linkSizeLabel(3 * 1024 ** 2), '3.0 MB')
})

test('stage labels follow the encoding and upload steps', () => {
  assert.equal(stageLabel({ state: 'running', stage: 'encode', progress: 0.45 }), '공유용 영상 만드는 중… 45%')
  assert.equal(stageLabel({ state: 'running', stage: 'upload', progress: 0.7 }), '올리는 중… 70%')
  assert.equal(stageLabel({ state: 'done', stage: 'done', progress: 1 }), '완료')
  assert.equal(stageLabel({ state: 'running', stage: 'upload', progress: 4 }), '올리는 중… 100%')
})
