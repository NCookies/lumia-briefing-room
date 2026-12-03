import assert from 'node:assert/strict'
import test from 'node:test'

import {
  BOOT_STEPS,
  FIRST_STEP_AT,
  HOLD_MS,
  MIN_STEP_MS,
  SPEED,
  TIMING,
  bootFrame,
  boxVisual,
  cursorState,
  failText,
  playMode,
  recordingNote,
  tickCount,
  treeLayout,
  type StepOutcomes,
} from '../src/bootTimeline.ts'

const allOk = (at: number): StepOutcomes => ({
  BRIEFING_ROOM: { at, ok: true, note: 'V0.3.0' },
  CONFIG: { at, ok: true, note: '' },
  STEAM_RECORDING: { at, ok: true, note: '1440P' },
  GAME_INDEX: { at, ok: true, note: '128' },
})

test('the speed is fixed at 1.35 and the timings are the prototype ones scaled by it', () => {
  assert.equal(SPEED, 1.35)
  assert.equal(TIMING.msPerChar, 21 * 1.35)
  assert.equal(TIMING.gap, 190 * 1.35)
  assert.equal(TIMING.exitMs, 280)
  assert.deepEqual(
    BOOT_STEPS.map((s) => s.id),
    ['BRIEFING_ROOM', 'CONFIG', 'STEAM_RECORDING', 'GAME_INDEX', 'READY'],
  )
})

test('a fast app still plays the whole sequence once and finishes about 3.7 s in', () => {
  const outcomes = allOk(50)
  const total = FIRST_STEP_AT + BOOT_STEPS.reduce((sum, s) => sum + MIN_STEP_MS[s.id], 0) + HOLD_MS
  assert.ok(Math.abs(total - 3672.5) < 1, `total ${total}`)
  assert.equal(bootFrame(outcomes, 100, true).steps.length, 0)
  assert.deepEqual(
    bootFrame(outcomes, FIRST_STEP_AT, true).steps.map((s) => [s.id, s.state]),
    [['BRIEFING_ROOM', 'run']],
  )
  const mid = bootFrame(outcomes, 1200, true)
  assert.deepEqual(
    mid.steps.map((s) => [s.id, s.state]),
    [
      ['BRIEFING_ROOM', 'done'],
      ['CONFIG', 'done'],
      ['STEAM_RECORDING', 'run'],
    ],
  )
  assert.equal(mid.steps[0].note, 'V0.3.0')
  const end = bootFrame(outcomes, 4000, true)
  assert.equal(end.steps.length, 5)
  assert.ok(end.steps.every((s) => s.state === 'done'))
  assert.ok(Math.abs((end.finishAt ?? 0) - 3672.5) < 1)
})

test('a slow step holds the sequence on that step until it is ready, then the rest keeps its pace', () => {
  const outcomes: StepOutcomes = { ...allOk(50), GAME_INDEX: undefined }
  const waiting = bootFrame(outcomes, 9000, true)
  assert.deepEqual(waiting.steps.map((s) => s.state), ['done', 'done', 'done', 'run'])
  assert.equal(waiting.finishAt, null)

  const late = { ...outcomes, GAME_INDEX: { at: 9000, ok: true as const, note: '3' } }
  const frame = bootFrame(late, 9001, true)
  assert.deepEqual(frame.steps.map((s) => s.state), ['done', 'done', 'done', 'done', 'run'])
  assert.equal(frame.finishAt, null)
  assert.equal(bootFrame(late, 9000 + MIN_STEP_MS.READY, true).finishAt, 9000 + MIN_STEP_MS.READY + HOLD_MS)
})

test('a failed step is shown as failed when the animation reaches it and nothing after it appears', () => {
  const outcomes: StepOutcomes = {
    ...allOk(50),
    STEAM_RECORDING: { at: 60, ok: false, message: '첫 실행 정보 불러오기에 실패했습니다 (500)' },
  }
  const before = bootFrame(outcomes, 1000, true)
  assert.equal(before.failed, false)
  const after = bootFrame(outcomes, 6000, true)
  assert.equal(after.failed, true)
  assert.equal(after.finishAt, null)
  assert.deepEqual(after.steps.map((s) => [s.id, s.state]), [
    ['BRIEFING_ROOM', 'done'],
    ['CONFIG', 'done'],
    ['STEAM_RECORDING', 'fail'],
  ])
  assert.equal(after.steps[2].message, '첫 실행 정보 불러오기에 실패했습니다 (500)')
})

test('without animation the screen shows the real state and finishes as soon as everything is ready', () => {
  const partial: StepOutcomes = { BRIEFING_ROOM: { at: 10, ok: true, note: '' }, GAME_INDEX: { at: 20, ok: true, note: '4' } }
  const frame = bootFrame(partial, 30, false)
  assert.deepEqual(frame.steps.map((s) => [s.id, s.state]), [
    ['BRIEFING_ROOM', 'done'],
    ['CONFIG', 'run'],
  ])
  assert.equal(frame.finishAt, null)
  const ready = bootFrame(allOk(40), 41, false)
  assert.equal(ready.steps.length, 5)
  assert.equal(ready.finishAt, 40)
})

test('the sequence plays on a fresh window, and not after it already played or with reduced motion', () => {
  assert.equal(playMode({ reducedMotion: false, played: false }), 'animate')
  assert.equal(playMode({ reducedMotion: false, played: true }), 'static')
  assert.equal(playMode({ reducedMotion: true, played: false }), 'static')
})

test('a step box fades in as a ghost, unfolds, then types its label', () => {
  const ghost = boxVisual(TIMING.ghost / 2, 6)
  assert.ok(Math.abs(ghost.opacity - 0.175) < 1e-9)
  assert.equal(ghost.widthFactor, 0.4)
  assert.equal(ghost.typed, 0)
  const unfolded = boxVisual(TIMING.ghost + TIMING.unfold, 6)
  assert.equal(unfolded.opacity, 1)
  assert.equal(unfolded.widthFactor, 1)
  const typeStart = TIMING.ghost + TIMING.typeDelay
  assert.ok(Math.abs(boxVisual(typeStart + 3 * TIMING.msPerChar, 6).typed - 0.5) < 1e-9)
  assert.equal(boxVisual(typeStart + 100 * TIMING.msPerChar, 6).typed, 1)
  assert.equal(boxVisual(-5, 6).opacity, 0)
})

test('the cursor sits before the label while typing and blinks after it on the last step only', () => {
  const typeStart = TIMING.ghost + TIMING.typeDelay
  assert.equal(cursorState(typeStart - 100, 6, true), 'hidden')
  assert.equal(cursorState(typeStart + 10, 6, true), 'start')
  const typedAt = typeStart + 6 * TIMING.msPerChar
  assert.equal(cursorState(typedAt + 1, 6, true), 'end')
  assert.equal(cursorState(typedAt + TIMING.blink + 1, 6, true), 'hidden')
  assert.equal(cursorState(typedAt + 1, 6, false), 'hidden')
})

test('the tree indents by level, stacks by pitch and grows under a failed step', () => {
  const layout = treeLayout([{ level: 0, failed: false }, { level: 1, failed: false }, { level: 2, failed: true }])
  assert.deepEqual(layout.boxes.map((b) => [b.x, b.y, b.w]), [
    [0, 0, 53.75],
    [11.1, 9, 64.7 - 11.1],
    [20.4, 18, 64.7 - 20.4],
  ])
  assert.ok(Math.abs(layout.height - (18 + 4.6)) < 1e-9)
  assert.deepEqual(treeLayout([]).boxes, [])
})

test('ticks light up in proportion to progress', () => {
  assert.equal(tickCount(0, 31), 0)
  assert.equal(tickCount(0.5, 31), 16)
  assert.equal(tickCount(1, 31), 31)
  assert.equal(tickCount(2, 31), 31)
})

test('a failure is shown in readable Korean even when the browser only says the fetch failed', () => {
  assert.equal(failText(new Error('게임 목록 불러오기에 실패했습니다 (500)')), '게임 목록 불러오기에 실패했습니다 (500)')
  assert.equal(failText(new TypeError('Failed to fetch')), '앱 서버에 연결하지 못했습니다')
  assert.equal(failText('boom'), '앱 서버에 연결하지 못했습니다')
})

test('the recording step notes the real recording state', () => {
  const base = { root: 'C:/rec', source: 'config' as const, exists: true, resolution: null }
  assert.equal(recordingNote({ ...base, session: { name: 's', width: 2560, height: 1440, codec: null } }), '1440P')
  assert.equal(recordingNote({ ...base, session: null }), 'EMPTY')
  assert.equal(recordingNote({ ...base, exists: false, session: null }), 'MISSING')
  assert.equal(recordingNote({ ...base, root: null, exists: false, session: null }), 'NOT SET')
})
