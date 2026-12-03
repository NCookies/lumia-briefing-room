import assert from 'node:assert/strict'
import test from 'node:test'

import { copyResultMessage } from '../src/clipboardCopy.ts'

const MB = 1024 ** 2

test('a single clip says it is copied, how to paste, and the file size', () => {
  assert.equal(
    copyResultMessage({ copied: 1, missing: 0, totalBytes: 150 * MB }),
    '클립보드에 복사했습니다 — Ctrl+V 로 붙여넣으세요 (150.0 MB)',
  )
})

test('several clips show the count and the total size', () => {
  assert.equal(
    copyResultMessage({ copied: 3, missing: 0, totalBytes: 3 * 1024 * MB }),
    '클립 3개를 클립보드에 복사했습니다 — Ctrl+V 로 붙여넣으세요 (합계 3.00 GB)',
  )
})

test('clips whose file is gone are reported', () => {
  assert.equal(
    copyResultMessage({ copied: 2, missing: 1, totalBytes: 20 * MB }),
    '클립 2개를 클립보드에 복사했습니다 — Ctrl+V 로 붙여넣으세요 (합계 20.0 MB). 파일이 없는 1개는 뺐습니다',
  )
})
