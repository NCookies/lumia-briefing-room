import { useEffect, useState } from 'react'
import { getRetention, setRetention } from '../exportApi'
import {
  diskBelowCap,
  diskBelowCapText,
  parseCapGb,
  storageCapText,
  type DiskReport,
} from '../onboarding'
import type { RetentionSettings } from '../retention'

const BTN = 'rounded-md border border-zinc-600/70 px-3 py-1 text-sm transition hover:bg-zinc-700 disabled:opacity-40'

export function StorageCapLine({ disk }: { disk: DiskReport }) {
  const [retention, setRetentionState] = useState<RetentionSettings | null>(null)
  const [editing, setEditing] = useState(false)
  const [on, setOn] = useState(true)
  const [gb, setGb] = useState('')
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    getRetention()
      .then(setRetentionState)
      .catch((e: Error) => setError(e.message))
  }, [])

  if (!retention) return error ? <p className="text-sm text-rose-300">{error}</p> : null

  const open = () => {
    setOn(retention.autoCleanEnabled)
    setGb(retention.maxTotalGb == null ? '' : String(retention.maxTotalGb))
    setError(null)
    setEditing(true)
  }

  const parsed = parseCapGb(gb)
  const valid = !on || parsed !== null

  const save = async () => {
    const next = { ...retention, autoCleanEnabled: on, maxTotalGb: parsed ?? retention.maxTotalGb }
    try {
      await setRetention(next)
      setRetentionState(next)
      setEditing(false)
    } catch (e) {
      setError((e as Error).message)
    }
  }

  return (
    <div className="flex flex-col gap-2" data-testid="disk-notice">
      <div className="flex items-center gap-2">
        <p className="flex-1 text-sm text-zinc-300">{storageCapText(retention)}</p>
        {!editing && (
          <button type="button" className={BTN} onClick={open}>
            변경
          </button>
        )}
      </div>
      {!editing && diskBelowCap(disk, retention) && (
        <p className="rounded-md border border-rose-500/60 bg-rose-500/10 px-3 py-2 text-sm text-rose-200">
          {diskBelowCapText(disk, retention)}
        </p>
      )}
      {editing && (
        <div className="flex flex-col gap-2 rounded-lg border border-zinc-600/70 bg-zinc-900/60 p-3">
          <label className="flex cursor-pointer items-center gap-2 text-sm">
            <input type="checkbox" checked={on} onChange={(e) => setOn(e.target.checked)} />
            <span>오래된 것부터 자동으로 정리하기</span>
          </label>
          <label className="flex items-center gap-2 text-sm">
            <span>최대</span>
            <input
              type="text"
              inputMode="decimal"
              aria-label="최대 용량(GB)"
              className="w-24 rounded-md border border-zinc-600/70 bg-zinc-900 px-2 py-1 text-sm disabled:opacity-40"
              value={gb}
              disabled={!on}
              onChange={(e) => setGb(e.target.value)}
            />
            <span>GB</span>
          </label>
          <p className="text-xs text-zinc-500">게임 하나에 2~5GB 가 저장됩니다. 옵션 → 자동 정리에서 더 자세히 정할 수 있습니다.</p>
          <div className="flex items-center justify-end gap-2">
            {error && <span className="text-xs text-rose-300">{error}</span>}
            <button type="button" className="rounded-md px-3 py-1 text-sm text-zinc-300 transition hover:bg-zinc-700" onClick={() => setEditing(false)}>
              취소
            </button>
            <button
              type="button"
              className="rounded-md bg-sky-600 px-3 py-1 text-sm transition hover:bg-sky-500 disabled:opacity-40"
              disabled={!valid}
              onClick={save}
            >
              저장
            </button>
          </div>
        </div>
      )}
    </div>
  )
}
