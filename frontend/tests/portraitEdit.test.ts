import assert from 'node:assert/strict'
import test from 'node:test'

import {
  buildPortraitSave,
  clipPortraitUrl,
  emptyDraft,
  frameLabel,
  framesAreGuesses,
  rowPortraits,
  allFromFrame,
  setSlot,
  slotPreview,
} from '../src/portraitEdit.ts'

const game = {
  portraits: { me: 'portrait_me.jpg', teammate1: 'portrait_teammate1.jpg', teammate2: null },
  portraitsSource: 'route_select',
  portraitsEditedAt: null,
}

test('아무것도 바꾸지 않으면 보낼 것이 없다', () => {
  assert.equal(buildPortraitSave(emptyDraft()), null)
})

test('바꾼 칸만 보낸다: 장면에서 다시 자르기는 {t}, 이 캐릭터 아님은 null', () => {
  let draft = setSlot(emptyDraft(), 'me', { kind: 'frame', t: 70.5 })
  draft = setSlot(draft, 'teammate2', { kind: 'clear' })
  assert.deepEqual(buildPortraitSave(draft), { me: { t: 70.5 }, teammate2: null })
})

test('한 장면의 세 칸을 모두 고를 수 있다', () => {
  assert.deepEqual(buildPortraitSave(allFromFrame(40)), { me: { t: 40 }, teammate1: { t: 40 }, teammate2: { t: 40 } })
})

test('미리보기: 고른 장면 그림, 비운 칸은 없음, 그대로인 칸은 지금 그림', () => {
  const draft = setSlot(setSlot(emptyDraft(), 'me', { kind: 'frame', t: 40 }), 'teammate1', { kind: 'clear' })
  assert.equal(slotPreview('K', game, draft, 'me'), '/api/games/K/portrait-frames/me?t=40')
  assert.equal(slotPreview('K', game, draft, 'teammate1'), null)
  assert.equal(slotPreview('K', game, emptyDraft(), 'teammate1'), '/api/games/K/asset/portrait_teammate1.jpg')
  assert.equal(slotPreview('K', game, emptyDraft(), 'teammate2'), null)
})

test('고친 게임의 그림 주소에는 고친 시각이 붙어 옛 그림이 캐시에서 나오지 않는다', () => {
  const edited = { portraits: { me: 'portrait_me_edit.jpg' }, portraitsSource: 'manual', portraitsEditedAt: '2026-12-04T10:00:00Z' }
  assert.equal(slotPreview('K', edited, emptyDraft(), 'me'), '/api/games/K/asset/portrait_me_edit.jpg?v=2026-12-04T10%3A00%3A00Z')
  assert.equal(clipPortraitUrl('c1', 'me', '2026-12-04T10:00:00Z'), '/api/clips/c1/character-portrait/me?v=2026-12-04T10%3A00%3A00Z')
  assert.equal(clipPortraitUrl('c1', 'me'), '/api/clips/c1/character-portrait/me')
})

test('게임 행: 그림이 있으면 세 칸을 자리대로 그리고 빈 칸은 비워 둔다', () => {
  assert.deepEqual(
    rowPortraits('K', { portraits: { me: null, teammate1: null, teammate2: 'portrait_teammate2.jpg' } }).map((p) => [p.slot, p.url]),
    [['me', null], ['teammate1', null], ['teammate2', '/api/games/K/asset/portrait_teammate2.jpg']],
  )
})

test('게임 행: 초상화가 하나도 없으면 그리지 않지만, 사용자가 모두 비운 게임은 빈 칸 세 개를 그린다', () => {
  assert.deepEqual(rowPortraits('K', { portraits: {} }), [])
  assert.equal(rowPortraits('K', { portraits: { me: null, teammate1: null, teammate2: null }, portraitsSource: 'manual' }).length, 3)
})

test('장면 이름: 어느 화면인지와 풀영상 안 시각', () => {
  assert.equal(frameLabel({ t: 70.5, page: 'route_select' }), '루트 선택 · 1:10')
  assert.equal(frameLabel({ t: 40, page: 'character_select' }), '캐릭터 선택 · 0:40')
  assert.equal(frameLabel({ t: 3, page: null }), '0:03')
  assert.equal(framesAreGuesses([{ t: 3, page: null }]), true)
  assert.equal(framesAreGuesses([{ t: 3, page: null }, { t: 6, page: 'route_select' }]), false)
  assert.equal(framesAreGuesses([]), false)
})
