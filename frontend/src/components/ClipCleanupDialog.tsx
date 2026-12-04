import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { AUTO_ARCHIVE, DEFAULT_FORM, criteriaFrom, deleteConfirmLabel, deleteResultMessage, formatDay, orphanConfirmLabel, previewSummary, type CleanupForm } from '../clipCleanup'
import { deleteCleanup, deleteOrphans, getOrphans, previewCleanup, type CleanupPreview, type OrphanList } from '../clipCleanupApi'
import type { DeleteMode } from '../deleteConfirm'
import { formatBytes } from '../retention'
import { useDebouncedValue } from '../useDebouncedValue'
import { DeleteConfirmDialog } from './DeleteConfirmDialog'

interface Props {
  onClose: () => void
  /** 무언가 지운 뒤 클립 탭 목록을 다시 읽는다. */
  onChanged: () => void
  confirmDelete: boolean
  onConfirmDeleteChange: (value: boolean) => void
  deleteMode: DeleteMode
  onDeleteModeChange: (value: DeleteMode) => void
}

type Pending = { label: string; action: (mode: DeleteMode) => Promise<string> }

const box = 'lb-ticks flex flex-col gap-2 rounded-md border border-zinc-700/70 bg-zinc-950/60 px-3 py-2.5'
const heading = 'flex items-center gap-2 text-sm font-bold text-zinc-100'
const input = 'rounded-md border border-zinc-600/70 bg-zinc-900 px-2 py-1 text-sm text-zinc-100 disabled:opacity-40'

function Heading({ children }: { children: React.ReactNode }) {
  return (
    <h3 className={heading}>
      <span aria-hidden className="h-[14px] w-[3px] bg-sky-500" />
      {children}
    </h3>
  )
}

/** 클립 탭의 "일괄 정리": 모든 카테고리에서 카테고리·기간·게임으로 골라 지우고, 탐색기에서 영상만 지워 남은 클립 정보를 골라 지운다. */
export function ClipCleanupDialog({ onClose, onChanged, confirmDelete, onConfirmDeleteChange, deleteMode, onDeleteModeChange }: Props) {
  const [tab, setTab] = useState<'criteria' | 'orphans'>('criteria')
  const [form, setForm] = useState<CleanupForm>(DEFAULT_FORM)
  const [preview, setPreview] = useState<CleanupPreview | null>(null)
  const [previewFor, setPreviewFor] = useState('')
  const [orphans, setOrphans] = useState<OrphanList | null>(null)
  const [chosenOrphans, setChosenOrphans] = useState<ReadonlySet<string>>(new Set())
  const [pending, setPending] = useState<Pending | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [info, setInfo] = useState<string | null>(null)
  const [tick, setTick] = useState(0)
  const wanted = useMemo(() => criteriaFrom(form), [form])
  const criteria = useDebouncedValue(wanted)
  const stale = previewFor !== JSON.stringify(wanted)
  const seq = useRef(0)

  useEffect(() => {
    const mine = ++seq.current
    previewCleanup(criteria)
      .then((p) => {
        if (mine !== seq.current) return
        setPreview(p)
        setPreviewFor(JSON.stringify(criteria))
      })
      .catch((e: Error) => setError(e.message))
  }, [criteria, tick])

  const loadOrphans = useCallback(() => {
    getOrphans()
      .then((list) => {
        setOrphans(list)
        setChosenOrphans((prev) => new Set([...prev].filter((k) => list.orphans.some((o) => o.key === k))))
      })
      .catch((e: Error) => setError(e.message))
  }, [])

  useEffect(() => loadOrphans(), [loadOrphans, tick])

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && !pending) onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose, pending])

  const execute = async (action: Pending['action'], mode: DeleteMode) => {
    setBusy(true)
    setError(null)
    setInfo(null)
    try {
      setInfo(await action(mode))
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
      setTick((t) => t + 1)
      onChanged()
    }
  }

  const request = (next: Pending) => {
    if (confirmDelete) setPending(next)
    else void execute(next.action, deleteMode)
  }

  const deleteShown = () => {
    if (!preview || preview.count === 0) return
    const items = preview.items.map((i) => i.relPath)
    request({ label: deleteConfirmLabel(preview), action: async (mode) => deleteResultMessage(await deleteCleanup(items, mode)) })
  }

  const emptyAuto = async () => {
    setError(null)
    setInfo(null)
    try {
      const found = await previewCleanup({ categories: [AUTO_ARCHIVE] })
      if (found.count === 0) return setInfo('자동 보관에 지울 클립이 없습니다.')
      const items = found.items.map((i) => i.relPath)
      request({ label: `자동 보관을 비웁니다. ${deleteConfirmLabel(found)}`, action: async (mode) => deleteResultMessage(await deleteCleanup(items, mode)) })
    } catch (e) {
      setError((e as Error).message)
    }
  }

  const deleteChosenOrphans = () => {
    const keys = [...chosenOrphans]
    if (keys.length === 0) return
    request({
      label: orphanConfirmLabel(keys.length),
      action: async (mode) => {
        const result = await deleteOrphans(keys, mode)
        setChosenOrphans(new Set())
        return result.skipped > 0
          ? `클립 정보 ${result.deleted}개를 삭제했습니다. 그사이 영상이 다시 보인 ${result.skipped}개는 남겼습니다.`
          : `클립 정보 ${result.deleted}개를 삭제했습니다.`
      },
    })
  }

  const toggleCategory = (name: string, on: boolean) =>
    setForm((f) => ({ ...f, categories: on ? [...f.categories, name] : f.categories.filter((c) => c !== name) }))

  const autoTally = preview?.categories.find((c) => c.name === AUTO_ARCHIVE)
  const orphanCount = orphans?.orphans.length ?? 0

  return (
    <div className="fixed inset-0 z-[95] flex items-center justify-center bg-black/70 p-4" onClick={onClose}>
      <div
        role="dialog"
        aria-modal="true"
        aria-label="클립 일괄 정리"
        data-testid="clip-cleanup"
        className="flex h-[85vh] max-h-[820px] w-full max-w-4xl flex-col gap-3 rounded-xl border border-zinc-600/70 bg-zinc-800 p-5 text-zinc-100 shadow-xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center gap-3">
          <h2 className="text-lg font-semibold">클립 일괄 정리</h2>
          <div role="tablist" className="flex gap-1 text-sm">
            <button type="button" role="tab" aria-selected={tab === 'criteria'} className={`rounded-md border px-3 py-1 ${tab === 'criteria' ? 'border-sky-500 bg-sky-500/20' : 'border-zinc-600/70 transition hover:bg-zinc-700'}`} onClick={() => setTab('criteria')}>
              조건으로 고르기
            </button>
            <button type="button" role="tab" aria-selected={tab === 'orphans'} className={`rounded-md border px-3 py-1 ${tab === 'orphans' ? 'border-sky-500 bg-sky-500/20' : 'border-zinc-600/70 transition hover:bg-zinc-700'}`} onClick={() => setTab('orphans')}>
              영상 없는 정보{orphanCount > 0 ? ` (${orphanCount})` : ''}
            </button>
          </div>
          <button type="button" className="ml-auto rounded-md px-2 py-1 text-sm text-zinc-300 transition hover:bg-zinc-700" onClick={onClose}>
            닫기
          </button>
        </div>

        {error && <p className="rounded-md border border-rose-500/60 bg-rose-500/10 px-3 py-2 text-sm text-rose-200">{error}</p>}
        {info && <p className="text-sm text-zinc-300" data-testid="cleanup-info">{info}</p>}

        {tab === 'criteria' ? (
          <div className="flex min-h-0 flex-1 flex-col gap-3">
            <div className="flex flex-wrap items-center gap-3 rounded-md border border-rose-500/40 bg-rose-500/5 px-3 py-2 text-sm">
              <button type="button" className="rounded-md border border-rose-500/60 px-3 py-1 text-rose-200 transition hover:bg-rose-500/20 disabled:opacity-40" disabled={busy || !autoTally?.count} onClick={() => void emptyAuto()}>
                자동 보관 비우기
              </button>
              <span className="text-zinc-400">
                {autoTally ? `자동 보관 클립 ${autoTally.count}개 · ${formatBytes(autoTally.bytes)}` : ''} — 보관함·내 카테고리 클립은 건드리지 않습니다.
              </span>
            </div>

            <div className="grid gap-3 md:grid-cols-3">
              <section className={box} aria-label="카테고리">
                <Heading>카테고리</Heading>
                {preview?.categories.map((c) => (
                  <label key={c.name} className="flex items-center gap-2 text-sm">
                    <input type="checkbox" checked={form.categories.includes(c.name)} onChange={(e) => toggleCategory(c.name, e.target.checked)} />
                    <span className="min-w-0 flex-1 truncate">{c.name}</span>
                    <span className="font-hud text-xs text-zinc-500">{c.count}개 · {formatBytes(c.bytes)}</span>
                  </label>
                ))}
                <p className="text-xs text-zinc-500">보관함·내 카테고리는 체크했을 때만 지웁니다.</p>
              </section>

              <section className={box} aria-label="기간">
                <Heading>기간</Heading>
                <label className="flex items-center gap-2 text-sm">
                  <input type="radio" name="cleanup-period" checked={form.period === 'all'} onChange={() => setForm((f) => ({ ...f, period: 'all' }))} />
                  전체
                </label>
                <label className="flex items-center gap-2 text-sm">
                  <input type="radio" name="cleanup-period" checked={form.period === 'older'} onChange={() => setForm((f) => ({ ...f, period: 'older' }))} />
                  <input
                    type="number"
                    min={0}
                    aria-label="며칠 지난 클립"
                    className={`${input} w-16`}
                    value={Number.isNaN(form.olderThanDays) ? '' : form.olderThanDays}
                    onFocus={() => setForm((f) => ({ ...f, period: 'older' }))}
                    onChange={(e) => setForm((f) => ({ ...f, period: 'older', olderThanDays: e.target.valueAsNumber }))}
                  />
                  일 지난 것
                </label>
                <label className="flex flex-wrap items-center gap-2 text-sm">
                  <input type="radio" name="cleanup-period" checked={form.period === 'range'} onChange={() => setForm((f) => ({ ...f, period: 'range' }))} />
                  <input type="date" aria-label="시작 날짜" className={input} value={form.dateFrom} onChange={(e) => setForm((f) => ({ ...f, period: 'range', dateFrom: e.target.value }))} />
                  ~
                  <input type="date" aria-label="끝 날짜" className={input} value={form.dateTo} onChange={(e) => setForm((f) => ({ ...f, period: 'range', dateTo: e.target.value }))} />
                </label>
                <p className="text-xs text-zinc-500">클립을 만든 게임의 날짜로 셉니다.</p>
              </section>

              <section className={box} aria-label="게임">
                <Heading>게임</Heading>
                <select aria-label="게임 고르기" className={input} value={form.gameKey} onChange={(e) => setForm((f) => ({ ...f, gameKey: e.target.value }))}>
                  <option value="">모든 게임</option>
                  {preview?.games.map((g) => (
                    <option key={g.key} value={g.key}>
                      {formatDay(g.when)} {g.label} ({g.count}개){g.pinned ? ' · 고정' : ''}
                    </option>
                  ))}
                </select>
                <p className="text-xs text-zinc-500">고정한 게임의 클립은 일괄 정리로 지우지 않습니다.</p>
              </section>
            </div>

            <div className="flex flex-wrap items-center gap-3 rounded-md border border-sky-600/60 bg-sky-500/10 px-3 py-2 text-sm">
              <span className="text-sky-100" data-testid="cleanup-summary">{preview ? previewSummary(preview) : '찾는 중…'}</span>
              <button
                type="button"
                className="ml-auto rounded-md border border-rose-500/60 px-3 py-1 text-rose-200 transition hover:bg-rose-500/20 disabled:opacity-40"
                disabled={busy || stale || !preview || preview.count === 0}
                onClick={deleteShown}
              >
                {preview && preview.count > 0 ? `${preview.count}개 삭제` : '삭제'}
              </button>
            </div>

            <ul className="min-h-0 flex-1 overflow-y-auto rounded-md border border-zinc-700/70 bg-zinc-900/60" aria-label="지울 클립">
              {preview?.items.map((item) => (
                <li key={item.relPath} className="flex items-center gap-3 border-b border-zinc-800 px-3 py-1.5 text-sm last:border-b-0">
                  <span className="font-hud w-24 shrink-0 text-xs text-zinc-500">{formatDay(item.when)}</span>
                  <span className={`shrink-0 rounded-md px-1.5 text-xs ${item.userArchived ? 'bg-amber-500/20 text-amber-200' : 'bg-zinc-700/80 text-zinc-300'}`}>{item.category}</span>
                  <span className="min-w-0 flex-1 truncate" title={item.title}>{item.title}</span>
                  <span className="font-hud shrink-0 text-xs text-zinc-500">{formatBytes(item.sizeBytes)}</span>
                </li>
              ))}
            </ul>
          </div>
        ) : (
          <div className="flex min-h-0 flex-1 flex-col gap-3">
            <p className="text-sm leading-relaxed text-zinc-300">
              탐색기에서 영상만 지운 클립의 정보·썸네일·재생용 변환 영상입니다. 영상이 잠시 뺀 드라이브에 있을 수도 있어서 저절로 지우지 않습니다 — 확인하고 고른 것만 지웁니다.
            </p>
            {orphans && !orphans.reachable && (
              <p className="rounded-md border border-amber-500/50 bg-amber-500/10 px-3 py-2 text-sm text-amber-100" data-testid="orphans-unreachable">
                클립 폴더를 찾을 수 없어 확인하지 않았습니다. 저장 폴더가 있는 드라이브가 연결돼 있는지 확인해 주세요.
              </p>
            )}
            {orphans?.reachable && orphanCount === 0 && <p className="py-8 text-center text-sm text-zinc-500">영상 없이 남은 클립 정보가 없습니다.</p>}
            {orphanCount > 0 && (
              <>
                <div className="flex flex-wrap items-center gap-3 rounded-md border border-sky-600/60 bg-sky-500/10 px-3 py-2 text-sm">
                  <span className="text-sky-100">{chosenOrphans.size}개 선택 / {orphanCount}개</span>
                  <button type="button" className="text-zinc-400 hover:text-zinc-100" onClick={() => setChosenOrphans(new Set(orphans!.orphans.map((o) => o.key)))}>
                    모두 선택
                  </button>
                  <button
                    type="button"
                    className="ml-auto rounded-md border border-rose-500/60 px-3 py-1 text-rose-200 transition hover:bg-rose-500/20 disabled:opacity-40"
                    disabled={busy || chosenOrphans.size === 0}
                    onClick={deleteChosenOrphans}
                  >
                    선택한 정보 삭제
                  </button>
                </div>
                <ul className="min-h-0 flex-1 overflow-y-auto rounded-md border border-zinc-700/70 bg-zinc-900/60" aria-label="영상 없는 클립 정보">
                  {orphans!.orphans.map((o) => (
                    <li key={o.key} className="border-b border-zinc-800 last:border-b-0">
                      <label className="flex items-center gap-3 px-3 py-1.5 text-sm">
                        <input
                          type="checkbox"
                          aria-label={`${o.title} 선택`}
                          checked={chosenOrphans.has(o.key)}
                          onChange={(e) =>
                            setChosenOrphans((prev) => {
                              const next = new Set(prev)
                              if (e.target.checked) next.add(o.key)
                              else next.delete(o.key)
                              return next
                            })
                          }
                        />
                        <span className="font-hud w-24 shrink-0 text-xs text-zinc-500">{formatDay(o.when)}</span>
                        <span className="shrink-0 rounded-md bg-zinc-700/80 px-1.5 text-xs text-zinc-300">{o.source === 'vod' ? '영상 파일' : '스팀 녹화'}</span>
                        <span className="min-w-0 flex-1 truncate" title={o.title}>{o.title}</span>
                        <span className="font-hud shrink-0 text-xs text-zinc-500">파일 {o.files}개 · {formatBytes(o.bytes)}</span>
                      </label>
                    </li>
                  ))}
                </ul>
              </>
            )}
          </div>
        )}
      </div>
      {pending && (
        <div onClick={(e) => e.stopPropagation()}>
          <DeleteConfirmDialog
            label={pending.label}
            deleteMode={deleteMode}
            onCancel={() => setPending(null)}
            onConfirm={({ mode, skipNext }) => {
              const action = pending.action
              setPending(null)
              if (skipNext) onConfirmDeleteChange(false)
              if (mode !== deleteMode) onDeleteModeChange(mode)
              void execute(action, mode)
            }}
          />
        </div>
      )}
    </div>
  )
}
