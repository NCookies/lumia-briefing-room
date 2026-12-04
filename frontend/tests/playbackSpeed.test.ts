import assert from 'node:assert/strict'
import test from 'node:test'

import { FRAME_STEP_SEC, SPEEDS, formatSpeed, frameStepTarget, parseSpeed, stepSpeed } from '../src/playbackSpeed.ts'

test('속도는 정해진 단계 사이를 한 칸씩 오가고 양 끝에서 멈춘다', () => {
  assert.deepEqual(SPEEDS, [0.25, 0.5, 1, 1.5, 2])
  assert.equal(stepSpeed(1, 1), 1.5)
  assert.equal(stepSpeed(1, -1), 0.5)
  assert.equal(stepSpeed(2, 1), 2)
  assert.equal(stepSpeed(0.25, -1), 0.25)
})

test('단계에 없는 값에서도 가까운 다음 단계로 간다', () => {
  assert.equal(stepSpeed(1.2, 1), 1.5)
  assert.equal(stepSpeed(1.2, -1), 1)
})

test('저장된 값은 단계에 있는 숫자만 받고 나머지는 1배속이다', () => {
  assert.equal(parseSpeed('1.5'), 1.5)
  assert.equal(parseSpeed('0.25'), 0.25)
  assert.equal(parseSpeed(null), 1)
  assert.equal(parseSpeed('abc'), 1)
  assert.equal(parseSpeed('3'), 1)
})

test('프레임 이동은 1/60초씩이고 영상 처음과 끝을 넘지 않는다', () => {
  assert.ok(Math.abs(FRAME_STEP_SEC - 1 / 60) < 1e-9)
  assert.ok(Math.abs(frameStepTarget(10, 100, 1) - (10 + 1 / 60)) < 1e-9)
  assert.ok(Math.abs(frameStepTarget(10, 100, -1) - (10 - 1 / 60)) < 1e-9)
  assert.equal(frameStepTarget(0, 100, -1), 0)
  assert.equal(frameStepTarget(100, 100, 1), 100)
})

test('배속 표기', () => {
  assert.equal(formatSpeed(1), '1×')
  assert.equal(formatSpeed(0.25), '0.25×')
  assert.equal(formatSpeed(1.5), '1.5×')
})
