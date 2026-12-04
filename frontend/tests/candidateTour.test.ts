import assert from 'node:assert/strict'
import test from 'node:test'

import { tourSpans, tourStep } from '../src/candidateTour.ts'
import type { Candidate } from '../src/games.ts'

const cand = (id: string, start: number, end: number, user: Candidate['user'] = {}): Candidate => ({
  id,
  start,
  end,
  title: id,
  tags: [],
  certain: false,
  user,
})

const DURATION = 100

test('구간은 시작 순으로 정렬되고 삭제한 후보는 빠진다', () => {
  const spans = tourSpans([cand('b', 40, 50), cand('a', 10, 20), cand('x', 60, 70, { dismissed: true })], DURATION)
  assert.deepEqual(spans, [
    { start: 10, end: 20 },
    { start: 40, end: 50 },
  ])
})

test('고친 범위를 쓰고 영상 길이를 넘지 않는다', () => {
  assert.deepEqual(tourSpans([cand('a', 10, 20, { start: 12, end: 130 })], DURATION), [{ start: 12, end: 100 }])
})

test('겹치거나 맞닿은 구간은 하나로 합쳐 한 번만 본다', () => {
  assert.deepEqual(tourSpans([cand('a', 10, 30), cand('b', 25, 40), cand('c', 40, 45), cand('d', 60, 70)], DURATION), [
    { start: 10, end: 45 },
    { start: 60, end: 70 },
  ])
})

test('후보 안에서는 그대로 재생한다', () => {
  const spans = tourSpans([cand('a', 10, 20), cand('b', 40, 50)], DURATION)
  assert.deepEqual(tourStep(spans, 10), { kind: 'continue' })
  assert.deepEqual(tourStep(spans, 15), { kind: 'continue' })
  assert.deepEqual(tourStep(spans, 19.9), { kind: 'continue' })
  assert.deepEqual(tourStep(spans, 9.97), { kind: 'continue' })
})

test('후보 끝을 지나면 다음 후보 시작으로 건너뛴다', () => {
  const spans = tourSpans([cand('a', 10, 20), cand('b', 40, 50)], DURATION)
  assert.deepEqual(tourStep(spans, 20), { kind: 'seek', to: 40 })
  assert.deepEqual(tourStep(spans, 30), { kind: 'seek', to: 40 })
})

test('첫 후보 앞(영상 처음 포함)에 있으면 첫 후보 시작으로 간다', () => {
  const spans = tourSpans([cand('a', 10, 20)], DURATION)
  assert.deepEqual(tourStep(spans, 0), { kind: 'seek', to: 10 })
})

test('마지막 후보 끝을 지나면 멈춘다. 다시 재생(wrap)하면 처음 후보부터 본다', () => {
  const spans = tourSpans([cand('a', 10, 20), cand('b', 40, 50)], DURATION)
  assert.deepEqual(tourStep(spans, 50), { kind: 'stop' })
  assert.deepEqual(tourStep(spans, 80), { kind: 'stop' })
  assert.deepEqual(tourStep(spans, 80, { wrap: true }), { kind: 'seek', to: 10 })
  assert.deepEqual(tourStep(spans, 45, { wrap: true }), { kind: 'continue' })
})

test('후보가 없으면 아무것도 하지 않는다', () => {
  assert.deepEqual(tourStep([], 5), { kind: 'continue' })
})
