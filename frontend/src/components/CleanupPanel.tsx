import { useEffect, useState } from 'react'
import { useConfirm } from '../confirmContext'
import { AUTO_CLEAN_HELP } from '../helpTexts'
import { HelpTip } from './HelpTip'
import { getRetention, runCleanup, setRetention } from '../exportApi'
import { CleanupRuleNotice } from './CleanupRuleNotice'
import { TAG_LABELS } from '../labels'
import { describeCleanup, parseLimit, type CleanupResult, type RetentionSettings } from '../retention'
import type { ClipTag } from '../types'

const PROTECTABLE: ClipTag[] = ['kill', 'assist', 'death', 'teammate_death', 'no_result']
const INPUT = 'w-24 rounded-md border border-zinc-600/70 bg-zinc-900 px-2 py-1 text-sm'

interface Draft {
  autoCleanEnabled: boolean
  deleteMode: 'recycle' | 'permanent'
  ageOn: boolean
  maxAgeDays: string
  countOn: boolean
  maxCount: string
  gbOn: boolean
  maxTotalGb: string
  protectPinned: boolean
  protectTags: string[]
  keepGameRecords: boolean
  preserveBeforeDelete: boolean
}

const toDraft = (r: RetentionSettings): Draft => ({
  autoCleanEnabled: r.autoCleanEnabled,
  deleteMode: r.deleteMode,
  ageOn: r.maxAgeDays != null,
  maxAgeDays: r.maxAgeDays == null ? '' : String(r.maxAgeDays),
  countOn: r.maxCount != null,
  maxCount: r.maxCount == null ? '' : String(r.maxCount),
  gbOn: r.maxTotalGb != null,
  maxTotalGb: r.maxTotalGb == null ? '' : String(r.maxTotalGb),
  protectPinned: r.protectPinned,
  protectTags: r.protectTags,
  keepGameRecords: r.keepGameRecords ?? true,
  preserveBeforeDelete: r.preserveBeforeDelete ?? false,
})

const toSettings = (d: Draft): RetentionSettings => ({
  autoCleanEnabled: d.autoCleanEnabled,
  deleteMode: d.deleteMode,
  maxAgeDays: d.ageOn ? parseLimit(d.maxAgeDays) : null,
  maxCount: d.countOn ? parseLimit(d.maxCount) : null,
  maxTotalGb: d.gbOn ? parseLimit(d.maxTotalGb) : null,
  protectPinned: d.protectPinned,
  protectTags: d.protectTags,
  keepGameRecords: d.keepGameRecords,
  preserveBeforeDelete: d.preserveBeforeDelete,
})

export function CleanupPanel() {
  const ask = useConfirm()
  const [draft, setDraft] = useState<Draft | null>(null)
  const [status, setStatus] = useState<string | null>(null)
  const [preview, setPreview] = useState<CleanupResult | null>(null)

  useEffect(() => {
    getRetention()
      .then((r) => setDraft(toDraft(r)))
      .catch((e: Error) => setStatus(e.message))
  }, [])

  if (!draft) return <p className="text-sm text-zinc-400">{status ?? '불러오는 중입니다...'}</p>

  const on = draft.autoCleanEnabled

  const patch = (change: Partial<Draft>) => {
    setDraft({ ...draft, ...change })
    setPreview(null)
    setStatus(null)
  }

  const toggleAutoClean = async (checked: boolean) => {
    if (checked && !draft.autoCleanEnabled) {
      const how = draft.deleteMode === 'recycle' ? 'Windows 휴지통으로 보내집니다' : '영구 삭제됩니다'
      let now = ''
      try {
        const result = await runCleanup(true, { ...toSettings(draft), autoCleanEnabled: true, budgetVersion: 2 })
        now = ` 지금 켜면 다음 정리 때: ${describeCleanup(result)}.`
      } catch {
        // 미리보기를 못 받아도 켤지는 묻는다
      }
      const message = `자동 정리를 켜면 기준에 해당하는 게임의 풀영상과 자동 보관 클립이 확인 없이 ${how}. 보관함·내 카테고리에 보관한 클립은 지워지지 않습니다.${now}`
      const confirmed = await ask({ message, confirmLabel: '켜기', danger: true })
      if (!confirmed.ok) return
    }
    patch({ autoCleanEnabled: checked })
  }

  const toggleTag = (tag: string) =>
    patch({
      protectTags: draft.protectTags.includes(tag)
        ? draft.protectTags.filter((t) => t !== tag)
        : [...draft.protectTags, tag],
    })

  const save = async () => {
    await setRetention(toSettings(draft))
    setStatus('저장했습니다')
  }

  const check = async () => {
    try {
      await save()
      setPreview(await runCleanup(true))
    } catch (e) {
      setStatus((e as Error).message)
    }
  }

  const runNow = async () => {
    const confirmed = await ask({ message: '지금 정리를 실행합니다. 계속하시겠습니까?', confirmLabel: '정리 실행', danger: true })
    if (!confirmed.ok) return
    try {
      await save()
      const result = await runCleanup(false)
      setPreview(null)
      setStatus(`정리를 실행했습니다: ${describeCleanup(result)}`)
    } catch (e) {
      setStatus((e as Error).message)
    }
  }

  return (
    <div className="flex flex-col gap-5">
      <section className="flex flex-col gap-2">
        <label className="flex items-center gap-2 text-sm font-medium text-zinc-100">
          <input
            type="checkbox"
            checked={draft.autoCleanEnabled}
            onChange={(e) => void toggleAutoClean(e.target.checked)}
          />
          자동 정리 켜기
          <HelpTip label="자동 정리 설명" wide text={AUTO_CLEAN_HELP} />
        </label>
        <p className="text-xs text-zinc-500">
          켜면 1시간마다 아래 기준을 넘은 만큼 오래된 게임부터 풀영상과 자동 보관 클립을 정리합니다. 보관함·내 카테고리에 보관한 클립은 정리 대상이 아니고, 게임 기록(후보·결과표)도 남습니다. 끄면 풀영상과 자동 보관 클립이 계속 쌓입니다.
        </p>
        <CleanupRuleNotice onAccepted={() => getRetention().then((r) => setDraft(toDraft(r)))} />
        {!on && (
          <p className="rounded-md border border-zinc-600/70 bg-zinc-800/60 px-3 py-1.5 text-xs text-zinc-300">
            자동 정리가 꺼져 있어 아래 정리 기준·삭제 방식·보호 설정은 적용되지 않습니다(회색으로 표시됩니다).
          </p>
        )}
      </section>

      <fieldset
        disabled={!on}
        className={`flex flex-col gap-5 border-0 p-0 transition-opacity ${on ? '' : 'opacity-40 grayscale'}`}
      >
      <section className="flex flex-col gap-2">
        <h3 className="text-sm font-medium text-zinc-200">정리 기준 (체크한 기준만 적용됩니다)</h3>
        <label className="flex items-center gap-2 text-sm text-zinc-300">
          <input
            type="checkbox"
            disabled={!on}
            checked={draft.ageOn}
            onChange={(e) => patch({ ageOn: e.target.checked })}
          />
          게임 후
          <input
            className={INPUT}
            inputMode="decimal"
            disabled={!on || !draft.ageOn}
            value={draft.maxAgeDays}
            onChange={(e) => patch({ maxAgeDays: e.target.value })}
          />
          일이 지난 풀영상
        </label>
        <label className="flex items-center gap-2 text-sm text-zinc-300">
          <input
            type="checkbox"
            disabled={!on}
            checked={draft.countOn}
            onChange={(e) => patch({ countOn: e.target.checked })}
          />
          풀영상이
          <input
            className={INPUT}
            inputMode="numeric"
            disabled={!on || !draft.countOn}
            value={draft.maxCount}
            onChange={(e) => patch({ maxCount: e.target.value })}
          />
          개를 넘으면 오래된 풀영상부터 정리
        </label>
        <label className="flex items-center gap-2 text-sm text-zinc-300">
          <input
            type="checkbox"
            disabled={!on}
            checked={draft.gbOn}
            onChange={(e) => patch({ gbOn: e.target.checked })}
          />
          총 용량이
          <input
            className={INPUT}
            inputMode="decimal"
            disabled={!on || !draft.gbOn}
            value={draft.maxTotalGb}
            onChange={(e) => patch({ maxTotalGb: e.target.value })}
          />
          GB를 넘으면 오래된 게임부터 정리 (풀영상 + 자동 보관 클립 합계, 권장 50GB, 게임 하나 약 2~5GB)
        </label>
      </section>

      <section className="flex flex-col gap-2">
        <h3 className="text-sm font-medium text-zinc-200">삭제 방식</h3>
        <select
          className="w-64 rounded-md border border-zinc-600/70 bg-zinc-900 px-2 py-1 text-sm"
          value={draft.deleteMode}
          onChange={(e) => patch({ deleteMode: e.target.value as Draft['deleteMode'] })}
        >
          <option value="permanent">즉시 완전 삭제 (기본)</option>
          <option value="recycle">Windows 휴지통으로 이동</option>
        </select>
        <p className="text-xs text-zinc-500">
          자동 정리는 디스크 용량 확보가 목적이라 기본은 영구 삭제입니다. 이 설정은 수동 삭제 방식과 별개입니다.
        </p>
      </section>

      <section className="flex flex-col gap-2">
        <h3 className="text-sm font-medium text-zinc-200">보호 (자동 정리에서 제외)</h3>
        <label className="flex items-center gap-2 text-sm text-zinc-300">
          <input
            type="checkbox"
            checked={draft.protectPinned}
            onChange={(e) => patch({ protectPinned: e.target.checked })}
          />
          고정한 게임
        </label>
        <div className="flex flex-wrap gap-1">
          {PROTECTABLE.map((tag) => (
            <button
              key={tag}
              type="button"
              onClick={() => toggleTag(tag)}
              className={`rounded-md border px-2 py-1 text-xs ${
                draft.protectTags.includes(tag)
                  ? 'border-sky-500 bg-sky-500/20 text-sky-200'
                  : 'border-zinc-600/70 text-zinc-400 hover:border-zinc-400'
              }`}
            >
              {TAG_LABELS[tag]}
            </button>
          ))}
        </div>
        <p className="text-xs text-zinc-500">고정한 게임과 선택한 태그가 붙은 후보가 있는 게임은 풀영상도 자동 보관 클립도 정리하지 않습니다(용량 합계에는 셉니다).</p>
      </section>
      <section className="flex flex-col gap-2">
        <h3 className="text-sm font-medium text-zinc-200">지우기 전에</h3>
        <label className="flex items-center gap-2 text-sm text-zinc-300">
          <input
            type="checkbox"
            checked={draft.preserveBeforeDelete}
            onChange={(e) => patch({ preserveBeforeDelete: e.target.checked })}
          />
          풀영상을 지우기 전에 확실한 교전 후보를 클립으로 남기기
        </label>
        <p className="text-xs text-zinc-500">
          킬·어시·사망이 있는 후보 중 아직 저장하지 않은 것을 풀영상에서 클립으로 잘라 남긴 뒤 풀영상을 지웁니다. 하나라도 남기지 못하면 그 풀영상은 이번에 지우지 않고 다음 정리 때 다시 시도합니다. 남긴 클립(과 확실한 후보의 자동 보관 클립)은 이 옵션이 켜져 있는 동안 자동으로 지워지지 않습니다.
        </p>
      </section>

      </fieldset>

      <section className="flex flex-col gap-2">
        <h3 className="text-sm font-medium text-zinc-200">게임 기록</h3>
        <label className="flex items-center gap-2 text-sm text-zinc-300">
          <input
            type="checkbox"
            checked={draft.keepGameRecords}
            onChange={(e) => patch({ keepGameRecords: e.target.checked })}
          />
          게임 기록은 유지
        </label>
        <p className="text-xs text-zinc-500">
          클립이 모두 삭제된 게임도 순위·전적·결과표를 목록에 &quot;클립 삭제됨&quot;으로 남깁니다(게임당 약 100~200KB). 끄면 그런 게임의 기록도 지웁니다.
        </p>
      </section>

      <section className="flex flex-wrap items-center gap-3 border-t border-zinc-700 pt-3">
        <button
          type="button"
          className="rounded-md bg-sky-600 px-4 py-1.5 text-sm transition hover:bg-sky-500"
          onClick={() => save().catch((e: Error) => setStatus(e.message))}
        >
          저장
        </button>
        <button
          type="button"
          className="rounded-md border border-zinc-600/70 px-3 py-1.5 text-sm transition hover:bg-zinc-700"
          onClick={check}
        >
          저장 후 정리 대상 확인
        </button>
        <button
          type="button"
          className="rounded-md border border-rose-500/60 px-3 py-1.5 text-sm text-rose-300 transition hover:bg-rose-500/20 disabled:opacity-40"
          disabled={!draft.autoCleanEnabled}
          onClick={runNow}
        >
          지금 정리 실행
        </button>
        {preview && <span className="text-sm text-zinc-300">{describeCleanup(preview)}</span>}
        {status && <span className="text-sm text-zinc-400">{status}</span>}
      </section>
    </div>
  )
}
