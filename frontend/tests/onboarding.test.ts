import assert from 'node:assert/strict'
import test from 'node:test'

import { RESOLUTION_TONE, recordingState, type RecordingReport } from '../src/onboarding.ts'

const base: RecordingReport = { root: 'H:/video', source: 'auto', exists: true, session: null, resolution: null }

test('recording state distinguishes missing root, missing folder, no session, ok', () => {
  assert.equal(recordingState({ ...base, root: null, source: null, exists: false }), 'no-root')
  assert.equal(recordingState({ ...base, exists: false }), 'missing-folder')
  assert.equal(recordingState(base), 'no-session')
  assert.equal(
    recordingState({ ...base, session: { name: 'bg_1', width: 2560, height: 1440, codec: null } }),
    'ok',
  )
})

test('unsupported aspect ratio is a warning, measured is ok', () => {
  assert.equal(RESOLUTION_TONE.measured, 'ok')
  assert.equal(RESOLUTION_TONE.scaled, 'info')
  assert.equal(RESOLUTION_TONE.unsupported_ratio, 'warn')
})

import { canOfferFirstBackfill, type FirstRunInfo } from '../src/onboarding.ts'

const session = { name: 'bg_1', width: 2560, height: 1440, codec: null }
const info: FirstRunInfo = {
  needed: true,
  pendingItems: ['setup', 'update'],
  answeredVersion: 0,
  currentVersion: 3,
  recording: { ...base, session },
  ffmpegFound: true,
  disk: { available: true, freeGb: 30, belowRecommended: true, low: false, recommendedGb: [50, 100] },
}

test('the past-recording analysis is offered on a first run when the recording folder and ffmpeg are there', () => {
  assert.equal(canOfferFirstBackfill(info), true)
})

test('the past-recording analysis is not offered without a recognised recording, without ffmpeg, or on a consent-only prompt', () => {
  assert.equal(canOfferFirstBackfill({ ...info, recording: { ...base, session: null } }), false)
  assert.equal(canOfferFirstBackfill({ ...info, recording: { ...base, root: null, exists: false, session } }), false)
  assert.equal(canOfferFirstBackfill({ ...info, ffmpegFound: false }), false)
  assert.equal(canOfferFirstBackfill({ ...info, pendingItems: ['update', 'labels'] }), false)
})

import {
  consentSummaryText,
  diskBelowCap,
  parseCapGb,
  resolutionLine,
  storageCapText,
} from '../src/onboarding.ts'

const cap = { autoCleanEnabled: true, maxTotalGb: 50 }

test('the storage line states the cap and automatic cleanup when it is on', () => {
  assert.equal(storageCapText(cap), '최대 50GB까지 쓰고, 넘으면 오래된 것부터 자동으로 정리합니다.')
  assert.equal(storageCapText({ autoCleanEnabled: true, maxTotalGb: 12.5 }), '최대 12.5GB까지 쓰고, 넘으면 오래된 것부터 자동으로 정리합니다.')
})

test('the storage line is honest when cleanup is off or has no cap', () => {
  assert.match(storageCapText({ autoCleanEnabled: false, maxTotalGb: 50 }), /자동 정리가 꺼져 있어/)
  assert.match(storageCapText({ autoCleanEnabled: false, maxTotalGb: 50 }), /2~5GB/)
  assert.match(storageCapText({ autoCleanEnabled: true, maxTotalGb: null }), /용량 한도가 없어/)
})

test('the red disk line shows only when free space is below the cap', () => {
  const disk = { available: true, freeGb: 30, recommendedGb: [50, 100] as [number, number] }
  assert.equal(diskBelowCap(disk, cap), true)
  assert.equal(diskBelowCap({ ...disk, freeGb: 80 }, cap), false)
  assert.equal(diskBelowCap({ ...disk, freeGb: 30 }, { autoCleanEnabled: true, maxTotalGb: null }), false)
  assert.equal(diskBelowCap({ available: false, recommendedGb: [50, 100] }, cap), false)
})

test('the cap input accepts a positive number only', () => {
  assert.equal(parseCapGb('80'), 80)
  assert.equal(parseCapGb(' 12.5 '), 12.5)
  assert.equal(parseCapGb('0'), null)
  assert.equal(parseCapGb('abc'), null)
  assert.equal(parseCapGb(''), null)
})

test('the resolution line is hidden for measured or missing recordings and shown for scaled or unsupported ones', () => {
  const rec = (kind: 'measured' | 'scaled' | 'unsupported_ratio') => ({
    ...base,
    session,
    resolution: { kind, message: 'm', width: 1, height: 1 },
  })
  assert.equal(resolutionLine(rec('measured')), null)
  assert.equal(resolutionLine({ ...base, session: null, resolution: null }), null)
  assert.deepEqual(resolutionLine(rec('scaled')), { tone: 'info', text: 'm' })
  assert.deepEqual(resolutionLine(rec('unsupported_ratio')), { tone: 'warn', text: 'm' })
})

test('the optional features summary counts what is switched on', () => {
  assert.equal(consentSummaryText({ update: false, labels: false, logs: false }, ['update', 'labels', 'logs']), '선택 기능 (모두 꺼짐)')
  assert.equal(consentSummaryText({ update: true, labels: false, logs: true }, ['update', 'labels', 'logs']), '선택 기능 (2개 켜짐)')
  assert.equal(consentSummaryText({ update: true, labels: true, logs: true }, ['update']), '선택 기능 (1개 켜짐)')
})
