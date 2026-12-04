import { useCallback, useEffect, useState } from 'react'
import {
  RECORDING_STATE_TEXT,
  canOfferFirstBackfill,
  consentSummaryText,
  resolutionLine,
  recordingState,
  type FirstRunInfo,
} from '../onboarding'
import { DEFAULT_CHOICES, consentPatch, isPending, type ConsentChoices } from '../consent'
import { saveConsentPatch } from '../consentApi'
import { startBackfill } from '../backfillApi'
import { completeFirstRun, getFirstRun, setRecordingRoot } from '../onboardingApi'
import { ConsentChoicesForm } from './ConsentChoicesForm'
import { StorageSection } from './StorageSection'
import { FolderPicker } from './FolderPicker'
import { StorageCapLine } from './StorageCapLine'
import { useLabelingState } from '../labelingContext'

const TONE_CLASS = {
  ok: 'border-emerald-500/50 bg-emerald-500/10 text-emerald-200',
  info: 'border-sky-500/50 bg-sky-500/10 text-sky-200',
  warn: 'border-amber-500/60 bg-amber-500/10 text-amber-200',
}

function FolderEditor({
  title,
  hint,
  onSave,
  onCancel,
}: {
  title: string
  hint: string
  onSave: (path: string) => Promise<void>
  onCancel?: () => void
}) {
  const [dir, setDir] = useState('')
  const [error, setError] = useState<string | null>(null)
  const pick = useCallback((path: string) => setDir(path), [])

  const save = async () => {
    try {
      await onSave(dir)
    } catch (e) {
      setError((e as Error).message)
    }
  }

  return (
    <div className="flex flex-col gap-2 rounded-lg border border-zinc-600/70 bg-zinc-900/60 p-3">
      <h4 className="text-sm font-medium">{title}</h4>
      <p className="text-xs text-zinc-400">{hint}</p>
      <FolderPicker value={dir} onChange={pick} />
      <div className="flex items-center justify-end gap-2">
        {error && <span className="text-xs text-rose-300">{error}</span>}
        {onCancel && (
          <button type="button" className="rounded-md px-3 py-1 text-sm text-zinc-300 transition hover:bg-zinc-700" onClick={onCancel}>
            취소
          </button>
        )}
        <button
          type="button"
          className="rounded-md bg-sky-600 px-3 py-1 text-sm transition hover:bg-sky-500 disabled:opacity-40"
          disabled={dir === ''}
          onClick={save}
        >
          이 폴더로 지정
        </button>
      </div>
    </div>
  )
}

export function FirstRunScreen({ onDone }: { onDone: (backfillStarted: boolean) => void }) {
  const { reload } = useLabelingState()
  const [choices, setChoices] = useState<ConsentChoices>(DEFAULT_CHOICES)
  const [info, setInfo] = useState<FirstRunInfo | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [editing, setEditing] = useState<'recording' | null>(null)
  const [analyzePast, setAnalyzePast] = useState(true)

  const load = useCallback(() => {
    getFirstRun()
      .then(setInfo)
      .catch((e: Error) => setError(e.message))
  }, [])

  useEffect(load, [load])

  const finish = async () => {
    try {
      await saveConsentPatch(consentPatch(choices, info?.pendingItems ?? []))
      await completeFirstRun()
      let started = false
      if (info && analyzePast && canOfferFirstBackfill(info)) {
        started = await startBackfill().then(
          () => true,
          () => false,
        )
      }
      reload()
      onDone(started)
    } catch (e) {
      setError((e as Error).message)
    }
  }

  const saveRecording = async (path: string) => {
    await setRecordingRoot(path)
    setEditing(null)
    load()
  }

  if (!info) {
    return (
      <div className="fixed inset-0 z-[90] flex items-center justify-center bg-zinc-900 text-zinc-300">
        {error ?? '불러오는 중…'}
      </div>
    )
  }

  const showSetup = isPending(info.pendingItems, 'setup')
  const showConsent = ['update', 'labels', 'logs'].some((k) => isPending(info.pendingItems, k))
  const state = recordingState(info.recording)
  const resolution = resolutionLine(info.recording)

  const consentForm = <ConsentChoicesForm choices={choices} pending={info.pendingItems} onChange={setChoices} />
  const consentNote = (
    <p className="text-xs text-zinc-400">
      모두 꺼진 채로 시작하고, 켠 것만 동작합니다. 켠 항목에 해당하는 데이터만 보내며, 옵션 → 정보·진단에서 언제든 바꿀 수 있습니다.
    </p>
  )

  return (
    <div className="fixed inset-0 z-[90] overflow-y-auto bg-zinc-900 p-4 text-zinc-100">
      <div className="lb-empty lb-ticks mx-auto my-8 flex max-w-2xl flex-col gap-4 px-8 py-8">
        <header>
          <div className="hd">
            <i />
            <b>FIRST RUN</b>
          </div>
          <h2 className="text-2xl font-semibold">루미아 브리핑룸에 오신 것을 환영합니다</h2>
          <p className="mt-1 text-sm text-zinc-400">
            스팀 배경 녹화에서 교전 장면을 자동으로 잘라 주며, 스팀이 저장한 파일만 읽습니다.
          </p>
        </header>

        {showSetup && (
          <>
            <section className="flex flex-col gap-2" data-testid="recording-root">
              {state === 'ok' ? (
                <div className="flex items-center gap-2">
                  <p className={`min-w-0 flex-1 rounded-md border px-3 py-2 text-sm ${TONE_CLASS.ok}`}>
                    스팀 녹화 폴더를 찾았습니다{' '}
                    <span className="break-all font-mono text-xs">{info.recording.root}</span>
                  </p>
                  {editing !== 'recording' && (
                    <button
                      type="button"
                      className="rounded-md border border-zinc-600/70 px-3 py-1 text-sm transition hover:bg-zinc-700"
                      onClick={() => setEditing('recording')}
                    >
                      변경
                    </button>
                  )}
                </div>
              ) : (
                <>
                  <div className={`rounded-md border px-3 py-2 text-sm ${TONE_CLASS.warn}`}>
                    <p>{RECORDING_STATE_TEXT[state]}</p>
                    {info.recording.root && <p className="mt-1 break-all font-mono text-xs">{info.recording.root}</p>}
                  </div>
                  <p className="text-xs text-zinc-400">
                    스팀 → 설정 → 게임 녹화에서 <b>배경 녹화</b>를 켜고 녹화 폴더를 정해 두세요. 폴더 안에{' '}
                    <span className="font-mono">bg_1049590_…</span> 같은 이름의 폴더들이 생기는 곳이 이 앱이 찾는
                    폴더입니다. 스팀에서 녹화 폴더를 바꾸지 않았다면 기본 위치는{' '}
                    <span className="font-mono">스팀 설치 폴더\userdata\숫자\gamerecordings\video</span> 입니다. 폴더를
                    지정하면 앱이 곧바로 감시를 시작합니다.
                  </p>
                </>
              )}
              {(state !== 'ok' || editing === 'recording') && (
                <FolderEditor
                  title="스팀 녹화 폴더 고르기"
                  hint="bg_로 시작하는 폴더들이 들어 있는 폴더(보통 이름이 video)를 고르세요."
                  onSave={saveRecording}
                  onCancel={state === 'ok' ? () => setEditing(null) : undefined}
                />
              )}
              {!info.ffmpegFound && (
                <p className="rounded-md border border-amber-500/60 bg-amber-500/10 px-3 py-2 text-sm text-amber-200">
                  ffmpeg를 찾지 못했습니다. 클립을 만들 수 없습니다.
                </p>
              )}
            </section>

            <StorageSection variant="firstRun" onChanged={load} />

            <StorageCapLine disk={info.disk} />

            {resolution && (
              <p className={`rounded-md border px-3 py-2 text-sm ${TONE_CLASS[resolution.tone]}`} data-testid="resolution-line">
                {resolution.text}
              </p>
            )}

            {canOfferFirstBackfill(info) && (
              <label className="flex cursor-pointer items-start gap-2 text-sm">
                <input type="checkbox" className="mt-1" checked={analyzePast} onChange={(e) => setAnalyzePast(e.target.checked)} />
                <span>
                  <b>스팀에 남아 있는 과거 녹화도 분석하기</b>
                  <span className="block text-xs text-zinc-400">게임 하나에 2~6분쯤 걸리고, 진행 상황은 화면 위쪽에 보입니다.</span>
                </span>
              </label>
            )}
          </>
        )}

        {showConsent &&
          (showSetup ? (
            <details className="rounded-lg border border-zinc-700/60 p-3" data-testid="consent-details">
              <summary className="cursor-pointer text-sm text-zinc-300">{consentSummaryText(choices, info.pendingItems)}</summary>
              <div className="mt-3 flex flex-col gap-2">
                {consentNote}
                {consentForm}
              </div>
            </details>
          ) : (
            <section className="flex flex-col gap-2" data-testid="consent-details">
              <h3 className="text-base font-medium">선택 기능</h3>
              {consentNote}
              {consentForm}
            </section>
          ))}

        {error && <p className="text-sm text-rose-300">{error}</p>}
        <div className="flex justify-end">
          <button
            type="button"
            className="rounded-md bg-sky-600 px-6 py-2 text-sm font-medium transition hover:bg-sky-500 disabled:cursor-not-allowed disabled:opacity-40"
            onClick={finish}
          >
            시작하기
          </button>
        </div>
        <p className="text-xs text-zinc-500">이 창을 그냥 닫으면 다음 실행 때 다시 나타나고, 그때까지 선택 기능은 꺼진 채입니다.</p>
      </div>
    </div>
  )
}
