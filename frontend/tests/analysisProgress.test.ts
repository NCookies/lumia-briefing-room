import assert from 'node:assert/strict'
import test from 'node:test'

import { AUTO_REFRESH_HINT, analysisPanel, stripItems } from '../src/analysisProgress.ts'

const task = (id: number, kind: string, label: string) => ({ id, kind, label, startedAt: id })
const running = { state: 'running' as const, phase: 'process' as const, fraction: 0.364, sessionIndex: 2, sessionTotal: 5, gamesDone: 0, gamesTotal: 3, clips: 4 }

test('no panel while nothing runs or the backfill is over', () => {
  assert.equal(analysisPanel([], { state: 'idle' }), null)
  assert.equal(analysisPanel([], { state: 'done' }), null)
  assert.equal(analysisPanel([task(1, 'reprocess', '다시 분석')], { state: 'idle' }), null)
})

test('a running backfill shows a determinate panel with the real fraction and its description', () => {
  const view = analysisPanel([], running)
  assert.equal(view?.label, 'PAST_RECORDINGS')
  assert.equal(view?.fraction, 0.364)
  assert.equal(view?.detail, '2/5 클립 만드는 중 · 1/3번째 게임 · 클립 4개')
  assert.equal(view?.hint, AUTO_REFRESH_HINT)
})

test('a backfill without a fraction yet starts at zero, a bad fraction is clamped', () => {
  assert.equal(analysisPanel([], { state: 'running' })?.fraction, 0)
  assert.equal(analysisPanel([], { state: 'running', fraction: 4 })?.fraction, 1)
})

test('the watcher analysing a game shows an indeterminate panel with the task label', () => {
  const view = analysisPanel([task(7, 'watch', '게임 분석 중 (09/24 15:55 시작)')], { state: 'idle' })
  assert.equal(view?.label, 'MATCH_ANALYSIS')
  assert.equal(view?.fraction, undefined)
  assert.equal(view?.detail, '게임 분석 중 (09/24 15:55 시작)')
})

test('the backfill wins over a watcher task for the panel', () => {
  assert.equal(analysisPanel([task(7, 'watch', 'x')], running)?.label, 'PAST_RECORDINGS')
})

test('the strip lists every task with a tag, and the backfill last with its fraction', () => {
  const items = stripItems([task(1, 'watch', '게임 분석 중'), task(2, 'reprocess', '다시 분석'), task(3, 'rebuild-full-video', '풀영상'), task(4, 'other', '기타')], running)
  assert.deepEqual(
    items.map((i) => [i.tag, i.text, i.fraction]),
    [
      ['MATCH_ANALYSIS', '게임 분석 중', undefined],
      ['REANALYZE', '다시 분석', undefined],
      ['FULL_VIDEO', '풀영상', undefined],
      ['TASK', '기타', undefined],
      ['PAST_RECORDINGS', '과거 녹화 분석 중', 0.364],
    ],
  )
  assert.deepEqual(stripItems([], { state: 'idle' }), [])
})
