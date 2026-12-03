import { useEffect, useState } from 'react'
import {
  getAutoStart,
  getExportDefault,
  getNickname,
  getNotifyAnalysisDone,
  getProxyPrefetch,
  getSaveMode,
  setAutoStart,
  setExportDefault,
  setNickname,
  setNotifyAnalysisDone,
  setProxyPrefetch,
  setSaveMode,
  type SaveMode,
} from '../exportApi'
import { needsPermanentSkipWarning, type DeleteMode } from '../deleteConfirm'
import { AboutPanel } from './AboutPanel'
import { CleanupPanel } from './CleanupPanel'
import { SAVE_MODE_HELP } from '../helpTexts'
import { HelpTip } from './HelpTip'
import { StorageSection } from './StorageSection'
import { FolderPicker } from './FolderPicker'
import { RecordingRootSection } from './RecordingRootSection'
import { VodSettingsPanel } from './VodSettingsPanel'

type Tab = 'general' | 'export' | 'steam' | 'vod' | 'cleanup' | 'about'

const TABS: { id: Tab; label: string }[] = [
  { id: 'general', label: '일반' },
  { id: 'export', label: '클립 내보내기' },
  { id: 'steam', label: '스팀 녹화' },
  { id: 'vod', label: '영상 파일' },
  { id: 'cleanup', label: '자동 정리' },
  { id: 'about', label: '정보·진단' },
]

interface Props {
  confirmDelete: boolean
  onConfirmDeleteChange: (value: boolean) => void
  deleteMode: DeleteMode
  onDeleteModeChange: (value: DeleteMode) => void
  onClose: () => void
  onClipsDirChanged: () => void
  initialTab?: Tab
}

function GeneralPanel({
  confirmDelete,
  onConfirmDeleteChange,
  deleteMode,
  onDeleteModeChange,
  onClipsDirChanged,
}: {
  confirmDelete: boolean
  onConfirmDeleteChange: (value: boolean) => void
  deleteMode: DeleteMode
  onDeleteModeChange: (value: DeleteMode) => void
  onClipsDirChanged: () => void
}) {
  const [nickname, setDraft] = useState('')
  const [status, setStatus] = useState<string | null>(null)
  const [autoStart, setAutoStartState] = useState(true)
  const [autoStartError, setAutoStartError] = useState<string | null>(null)
  const [notifyDone, setNotifyDoneState] = useState(true)
  const [prefetch, setPrefetchState] = useState(true)
  const [saveMode, setSaveModeState] = useState<SaveMode>('auto')
  const [saveModeError, setSaveModeError] = useState<string | null>(null)

  useEffect(() => {
    getNickname()
      .then(setDraft)
      .catch((e: Error) => setStatus(e.message))
    getAutoStart()
      .then(setAutoStartState)
      .catch(() => {})
    getNotifyAnalysisDone()
      .then(setNotifyDoneState)
      .catch(() => {})
    getProxyPrefetch()
      .then(setPrefetchState)
      .catch(() => {})
    getSaveMode()
      .then(setSaveModeState)
      .catch(() => {})
  }, [])

  const changeSaveMode = async (value: SaveMode) => {
    const previous = saveMode
    setSaveModeState(value)
    setSaveModeError(null)
    try {
      await setSaveMode(value)
    } catch (e) {
      setSaveModeState(previous)
      setSaveModeError((e as Error).message)
    }
  }

  const changeAutoStart = async (value: boolean) => {
    const previous = autoStart
    setAutoStartState(value)
    setAutoStartError(null)
    try {
      await setAutoStart(value)
    } catch (e) {
      setAutoStartState(previous)
      setAutoStartError((e as Error).message)
    }
  }

  const changeNotifyDone = (value: boolean) => {
    setNotifyDoneState(value)
    setNotifyAnalysisDone(value).catch(() => setNotifyDoneState(!value))
  }

  const changePrefetch = (value: boolean) => {
    setPrefetchState(value)
    setProxyPrefetch(value).catch(() => setPrefetchState(!value))
  }

  const save = async () => {
    try {
      await setNickname(nickname.trim())
      setStatus('저장했습니다')
    } catch (e) {
      setStatus((e as Error).message)
    }
  }

  return (
    <div className="flex flex-col gap-6">
    <section className="flex flex-col gap-2">
      <h3 className="text-sm font-medium text-zinc-200">시작</h3>
      <label className="flex items-center gap-2 text-sm text-zinc-300">
        <input type="checkbox" checked={autoStart} onChange={(e) => void changeAutoStart(e.target.checked)} />
        Windows에 로그인할 때 자동으로 실행
      </label>
      <p className="text-xs text-zinc-500">
        켜 두면 로그인할 때 트레이에 조용히 떠서 게임이 끝날 때마다 클립을 만듭니다.
        꺼도 이미 만든 클립은 그대로 남고, 직접 실행하면 그때부터 다시 감시합니다.
      </p>
      {autoStartError && <p className="text-xs text-rose-300">{autoStartError}</p>}
    </section>
    <section className="flex flex-col gap-2">
      <h3 className="text-sm font-medium text-zinc-200">알림</h3>
      <label className="flex items-center gap-2 text-sm text-zinc-300">
        <input type="checkbox" checked={notifyDone} onChange={(e) => changeNotifyDone(e.target.checked)} />
        경기 분석이 끝나면 Windows 알림으로 알려 주기
      </label>
      <p className="text-xs text-zinc-500">
        알림을 누르면 그 경기가 열립니다. 알림이 사라진 뒤에도 10분 안에 트레이 아이콘으로 앱을 열면 그 경기로 열립니다.
      </p>
    </section>
    <StorageSection onChanged={onClipsDirChanged} />
    <section className="flex flex-col gap-2">
      <h3 className="flex items-center gap-1.5 text-sm font-medium text-zinc-200">
        클립 보관 방식
        <HelpTip label="클립 보관 방식 설명" wide text={SAVE_MODE_HELP} />
      </h3>
      <label className="flex items-start gap-2 text-sm text-zinc-300">
        <input
          type="radio"
          name="saveMode"
          className="mt-1"
          checked={saveMode === 'auto'}
          onChange={() => void changeSaveMode('auto')}
        />
        <span>
          자동 보관 (기본)
          <span className="block text-xs text-zinc-500">
            게임 분석이 끝나면 교전 후보를 전부 클립으로 만들어 "자동 보관" 카테고리에 보관합니다. 게임마다 1.5~2GB 씩 쌓이고, 자동 정리가 켜져 있으면 용량 한도에 들어가 오래된 것부터 지워집니다(보관함·내 카테고리로 옮긴 클립은 지워지지 않습니다).
          </span>
        </span>
      </label>
      <label className="flex items-start gap-2 text-sm text-zinc-300">
        <input
          type="radio"
          name="saveMode"
          className="mt-1"
          checked={saveMode === 'manual'}
          onChange={() => void changeSaveMode('manual')}
        />
        <span>
          직접 보관
          <span className="block text-xs text-zinc-500">
            클립을 자동으로 만들지 않습니다. 게임의 풀영상 화면에서 남기고 싶은 교전 후보만 골라 보관합니다. 이미 보관한 클립에는 영향이 없습니다.
          </span>
        </span>
      </label>
      {saveModeError && <p className="text-xs text-rose-300">{saveModeError}</p>}
    </section>
    <section className="flex flex-col gap-2">
      <h3 className="text-sm font-medium text-zinc-200">삭제</h3>
      <label className="flex items-center gap-2 text-sm text-zinc-300">
        <input
          type="checkbox"
          checked={confirmDelete}
          onChange={(e) => {
            const next = e.target.checked
            if (
              !next &&
              needsPermanentSkipWarning({ skipNext: true, permanent: deleteMode === 'permanent' }) &&
              !window.confirm(
                '영구 삭제 + 다시 묻지 않기를 함께 켜면, 앞으로 삭제할 때 확인도 복구도 없이 즉시 완전히 지워집니다. 계속하시겠습니까?',
              )
            ) {
              return
            }
            onConfirmDeleteChange(next)
          }}
        />
        클립을 삭제할 때 확인 창 표시
      </label>
      <label className="flex items-center gap-2 text-sm text-zinc-300">
        삭제 방식
        <select
          className="rounded-md border border-zinc-600/70 bg-zinc-900 px-2 py-1 text-sm"
          value={deleteMode}
          onChange={(e) => {
            const next = e.target.value as DeleteMode
            if (
              !confirmDelete &&
              needsPermanentSkipWarning({ skipNext: true, permanent: next === 'permanent' }) &&
              !window.confirm(
                '영구 삭제 + 다시 묻지 않기를 함께 켜면, 앞으로 삭제할 때 확인도 복구도 없이 즉시 완전히 지워집니다. 계속하시겠습니까?',
              )
            ) {
              return
            }
            onDeleteModeChange(next)
          }}
        >
          <option value="recycle">Windows 휴지통으로 이동</option>
          <option value="permanent">영구 삭제</option>
        </select>
      </label>
      <p className="text-xs text-zinc-500">
        휴지통으로 보내면 Windows 휴지통에서 클립의 영상·정보·썸네일을 모두 복원해야 이 앱에서 다시 볼 수 있습니다.
        확인 창을 끄면 삭제 버튼을 누르는 즉시 이 방식으로 지웁니다.
      </p>
    </section>
    <section className="flex flex-col gap-2">
      <h3 className="text-sm font-medium text-zinc-200">재생</h3>
      <label className="flex items-center gap-2 text-sm text-zinc-300">
        <input type="checkbox" checked={prefetch} onChange={(e) => changePrefetch(e.target.checked)} />
        다음 클립의 재생용 영상을 미리 만들기
      </label>
      <p className="text-xs text-zinc-500">
        이 PC에서 원본(HEVC)을 바로 재생할 수 없어 재생용 영상을 만들 때만 해당합니다. 켜 두면 지금 보는 클립의 재생용 영상이 준비된 뒤 다음 클립의 것을 백그라운드에서 미리 만들어 두므로,
        넘길 때 기다리지 않습니다. 재생 중에 CPU를 조금 더 사용합니다.
      </p>
    </section>
    <section className="flex flex-col gap-2">
      <h3 className="text-sm font-medium text-zinc-200">내 닉네임</h3>
      <p className="text-xs text-zinc-500">
        첫 게임의 결과 화면에서 자동으로 인식해 채워집니다. 잘못 인식되었다면 여기서 수정하세요. (한글, 영문, 일본어, 한자를 모두 사용할 수 있습니다.)
      </p>
      <div className="flex items-center gap-2">
        <input
          className="flex-1 rounded-md border border-zinc-600/70 bg-zinc-900 px-2 py-1 text-sm"
          placeholder="아직 인식된 닉네임이 없습니다"
          value={nickname}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => e.key === 'Enter' && save()}
        />
        <button type="button" className="rounded-md bg-sky-600 px-4 py-1.5 text-sm transition hover:bg-sky-500" onClick={save}>
          저장
        </button>
      </div>
      {status && <span className="text-xs text-zinc-400">{status}</span>}
    </section>
    </div>
  )
}

function ExportPanel() {
  const [dir, setDir] = useState('')
  const [ready, setReady] = useState(false)
  const [status, setStatus] = useState<string | null>(null)

  useEffect(() => {
    getExportDefault()
      .then(setDir)
      .catch((e: Error) => setStatus(e.message))
      .finally(() => setReady(true))
  }, [])

  const save = async () => {
    try {
      await setExportDefault(dir)
      setStatus('저장했습니다')
    } catch (e) {
      setStatus((e as Error).message)
    }
  }

  return (
    <section className="flex flex-col gap-2">
      <h3 className="text-sm font-medium text-zinc-200">클립 내보내기 기본 폴더</h3>
      <p className="text-xs text-zinc-500">
        저장 창을 열면 이 폴더에서 시작합니다. 영상을 저장할 때마다 마지막으로 선택한 폴더로 자동 변경됩니다.
      </p>
      {ready && <FolderPicker value={dir} onChange={setDir} />}
      <div className="flex items-center justify-end gap-3">
        {status && <span className="text-xs text-zinc-400">{status}</span>}
        <button
          type="button"
          className="rounded-md bg-sky-600 px-4 py-1.5 text-sm transition hover:bg-sky-500 disabled:opacity-40"
          disabled={dir === ''}
          onClick={save}
        >
          기본 폴더로 지정
        </button>
      </div>
    </section>
  )
}

export function SettingsModal({
  confirmDelete,
  onConfirmDeleteChange,
  deleteMode,
  onDeleteModeChange,
  onClose,
  onClipsDirChanged,
  initialTab,
}: Props) {
  const [tab, setTab] = useState<Tab>(initialTab ?? 'general')

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])

  return (
    <div className="fixed inset-0 z-[80] flex items-center justify-center bg-black/70 p-4" onClick={onClose}>
      <div
        className="flex h-[min(40rem,90vh)] w-full max-w-3xl flex-col rounded-lg border border-zinc-600/70 bg-zinc-800 text-zinc-100"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between border-b border-zinc-700 px-4 py-3">
          <h2 className="text-lg font-medium">옵션</h2>
          <button type="button" className="text-zinc-400 hover:text-zinc-100" onClick={onClose}>
            닫기 ✕
          </button>
        </div>
        <div className="flex min-h-0 flex-1">
          <nav className="flex w-36 shrink-0 flex-col gap-1 border-r border-zinc-700 p-2">
            {TABS.map((t) => (
              <button
                key={t.id}
                type="button"
                onClick={() => setTab(t.id)}
                className={`rounded-md px-3 py-2 text-left text-sm ${
                  tab === t.id ? 'bg-zinc-700 text-zinc-100' : 'text-zinc-400 transition hover:bg-zinc-700/50'
                }`}
              >
                {t.label}
              </button>
            ))}
          </nav>
          <div className="min-w-0 flex-1 overflow-y-auto p-4">
            {tab === 'general' && (
              <GeneralPanel
                confirmDelete={confirmDelete}
                onConfirmDeleteChange={onConfirmDeleteChange}
                deleteMode={deleteMode}
                onDeleteModeChange={onDeleteModeChange}
                onClipsDirChanged={onClipsDirChanged}
              />
            )}
            {tab === 'export' && <ExportPanel />}
            {tab === 'steam' && <RecordingRootSection />}
            {tab === 'vod' && <VodSettingsPanel onClipsDirChanged={onClipsDirChanged} />}
            {tab === 'cleanup' && <CleanupPanel />}
            {tab === 'about' && <AboutPanel />}
          </div>
        </div>
      </div>
    </div>
  )
}
