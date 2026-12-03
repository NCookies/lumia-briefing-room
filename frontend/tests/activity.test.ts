import assert from 'node:assert/strict'
import test from 'node:test'

import { shouldRefresh } from '../src/activity.ts'

test('lists refresh every interval while work is running', () => {
  assert.equal(shouldRefresh({ wasBusy: true, busy: true, msSinceRefresh: 5000, intervalMs: 5000 }), true)
  assert.equal(shouldRefresh({ wasBusy: true, busy: true, msSinceRefresh: 4999, intervalMs: 5000 }), false)
})

test('lists refresh once right when the work finishes', () => {
  assert.equal(shouldRefresh({ wasBusy: true, busy: false, msSinceRefresh: 100, intervalMs: 5000 }), true)
})

test('nothing refreshes while idle', () => {
  assert.equal(shouldRefresh({ wasBusy: false, busy: false, msSinceRefresh: 999999, intervalMs: 5000 }), false)
})

test('a task that just started refreshes at the next interval, not immediately', () => {
  assert.equal(shouldRefresh({ wasBusy: false, busy: true, msSinceRefresh: 100, intervalMs: 5000 }), false)
})
