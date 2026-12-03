import assert from 'node:assert/strict'
import test from 'node:test'

import { TIMING } from '../src/bootTimeline.ts'
import { PANEL_TICKS, panelCursor, panelPercent, panelTicks, panelTyped } from '../src/loadPanel.ts'

test('the panel shows the real fraction as a whole percent, clamped', () => {
  assert.equal(panelPercent(0.364), 36)
  assert.equal(panelPercent(-1), 0)
  assert.equal(panelPercent(3), 100)
  assert.equal(panelPercent(Number.NaN), 0)
})

test('ticks light up in proportion to the fraction', () => {
  assert.equal(PANEL_TICKS, 40)
  assert.equal(panelTicks(0), 0)
  assert.equal(panelTicks(0.58), 23)
  assert.equal(panelTicks(1), 40)
})

test('the label types out after a short delay, or appears at once without motion', () => {
  assert.equal(panelTyped(0, 10, false), 0)
  assert.equal(panelTyped(60 + 5 * TIMING.msPerChar, 10, false), 0.5)
  assert.equal(panelTyped(60 + 50 * TIMING.msPerChar, 10, false), 1)
  assert.equal(panelTyped(0, 10, true), 1)
})

test('the cursor sits before the label while typing, blinks after it, and hides once done or failed', () => {
  assert.equal(panelCursor(0.5, 0, 'run'), 'start')
  assert.equal(panelCursor(1, 0, 'run'), 'end')
  assert.equal(panelCursor(1, TIMING.blink, 'run'), 'hidden')
  assert.equal(panelCursor(1, 0, 'done'), 'hidden')
  assert.equal(panelCursor(0.2, 0, 'fail'), 'hidden')
})
