import { useEffect, useState } from 'react'
import { showTuningUi, useAppInfo, versionLabel } from './appInfo'
import { AdminPanel } from './components/AdminPanel'
import { BackfillDialog } from './components/BackfillDialog'
import { ClipArchive } from './components/ClipArchive'
import { GuideDialog } from './components/GuideDialog'
import { FirstRunScreen } from './components/FirstRunScreen'
import { LegacyStorageGate } from './components/LegacyStorageGate'
import { GameList } from './components/GameList'
import { SettingsModal } from './components/SettingsModal'
import { VodGameList } from './components/VodGameList'
import { UpdateBanner } from './components/UpdateBanner'
import { UpdateBadge } from './components/UpdateBadge'
import { ActivityBar } from './components/ActivityBar'
import { NoticeBanner } from './components/NoticeBanner'
import { CleanupRuleNotice } from './components/CleanupRuleNotice'
import { WatchFailureBanner } from './components/WatchFailureBanner'
import { analysisPanel, stripItems } from './analysisProgress'
import { useActivity } from './useActivity'
import { LegacyTrashDialog } from './components/LegacyTrashDialog'
import { getConfirmDelete, getDeleteMode, setConfirmDelete, setDeleteMode } from './exportApi'
import type { DeleteMode } from './deleteConfirm'
import { getFirstRun } from './onboardingApi'
import { trackStartup } from './bootStartup'
import { recordingNote } from './bootTimeline'
import { isBackfillActive, progressPercent, type BackfillStatus } from './backfill'
import { getBackfillStatus } from './backfillApi'
import { getLegacyTrashCount } from './legacyTrashApi'
import { probePlayback } from './playback'
import { reportClientCapabilities } from './telemetryApi'
import type { Route, TabId } from './route'
import { useRoute, type GameNav } from './useRoute'

const ADMIN_TAB = { id: 'admin', label: '관리자' } as const
type Tab = TabId
const TABS: { id: Tab; label: string }[] = [
  { id: 'steam', label: '스팀 녹화' },
  { id: 'vod', label: '영상 파일' },
  { id: 'library', label: '클립' },
]
const TAB_KEY = 'lumia.tab'

function loadTab(): Tab {
  try {
    const saved = localStorage.getItem(TAB_KEY)
    return saved === 'vod' || saved === 'library' || saved === 'admin' ? saved : 'steam'
  } catch {
    return 'steam'
  }
}

export default function App() {
  const appInfo = useAppInfo()
  const version = versionLabel(appInfo)
  const isDev = showTuningUi(appInfo)
  const { route, inApp, memo, navigate, back } = useRoute(loadTab())
  const tab: Tab = route.tab === 'admin' && !isDev ? 'steam' : route.tab
  const navTabs: { id: Tab; label: string }[] = isDev ? [...TABS, ADMIN_TAB] : TABS
  const [showSettings, setShowSettings] = useState(false)
  const [showGuide, setShowGuide] = useState(false)
  const [settingsTab, setSettingsTab] = useState<'general' | 'vod' | 'cleanup' | 'about'>('general')
  const [browserKey, setBrowserKey] = useState(0)
  const [confirmDelete, setConfirmDeleteState] = useState(true)
  const [deleteMode, setDeleteModeState] = useState<DeleteMode>('recycle')
  const [firstRun, setFirstRun] = useState(false)
  const [showBackfill, setShowBackfill] = useState(false)
  const [backfill, setBackfill] = useState<BackfillStatus>({ state: 'idle' })
  const [legacyTrashCount, setLegacyTrashCount] = useState(0)

  useEffect(() => {
    trackStartup('STEAM_RECORDING', getFirstRun(), (info) => recordingNote(info.recording))
      .then((info) => setFirstRun(info.needed))
      .catch(() => {})
  }, [])

  useEffect(() => {
    probePlayback()
      .then(reportClientCapabilities)
      .catch(() => {})
  }, [])

  useEffect(() => {
    const confirm = getConfirmDelete()
    const mode = getDeleteMode()
    trackStartup('CONFIG', Promise.all([confirm, mode])).catch(() => {})
    confirm.then(setConfirmDeleteState).catch(() => {})
    mode.then(setDeleteModeState).catch(() => {})
  }, [])

  useEffect(() => {
    getBackfillStatus()
      .then(setBackfill)
      .catch(() => {})
  }, [])

  useEffect(() => {
    getLegacyTrashCount()
      .then(setLegacyTrashCount)
      .catch(() => {})
  }, [])

  const backfillRunning = isBackfillActive(backfill.state)
  const { tasks, refreshTick } = useActivity(backfillRunning)
  useEffect(() => {
    if (!backfillRunning) return
    const timer = window.setInterval(() => {
      getBackfillStatus()
        .then((next) => {
          setBackfill(next)
          if (!isBackfillActive(next.state)) setBrowserKey((k) => k + 1)
        })
        .catch(() => {})
    }, 1500)
    return () => window.clearInterval(timer)
  }, [backfillRunning])

  const changeConfirmDelete = (value: boolean) => {
    setConfirmDeleteState(value)
    setConfirmDelete(value).catch(() => {})
  }

  const changeDeleteMode = (value: DeleteMode) => {
    setDeleteModeState(value)
    setDeleteMode(value).catch(() => {})
  }

  useEffect(() => {
    try {
      localStorage.setItem(TAB_KEY, route.tab)
    } catch {
      // 저장하지 못해도 화면은 동작한다
    }
  }, [route.tab])

  const routeOf = (id: Tab): Route => (route.tab === id ? route : (memo[id] ?? { tab: id }))
  const selectTab = (next: Tab) => {
    if (next !== tab) navigate(routeOf(next))
  }
  const gameNav = (id: 'steam' | 'vod'): GameNav => {
    const own = routeOf(id)
    const fromClip = own.cand !== undefined
    return {
      openKey: own.game ?? null,
      openCand: own.cand ?? null,
      backLabel: fromClip ? '← 클립' : undefined,
      userOpened: inApp,
      open: (key) => navigate({ tab: id, game: key }),
      close: () => (fromClip ? back(own, routeOf('library')) : back(own)),
      missing: () => navigate({ tab: id }, true),
    }
  }

  return (
    <div className="flex min-h-screen flex-col bg-zinc-900 text-zinc-100">
      {firstRun && (
        <FirstRunScreen
          onDone={(backfillStarted) => {
            setFirstRun(false)
            if (backfillStarted) {
              getBackfillStatus()
                .then(setBackfill)
                .catch(() => {})
            }
          }}
        />
      )}
      {!firstRun && <LegacyStorageGate key={browserKey} onMoved={() => setBrowserKey((k) => k + 1)} />}
      <header className="lb-header flex h-[60px] items-center justify-between border-b border-zinc-800 px-6">
        <div className="flex items-center gap-10 self-stretch">
          <h1 className="flex items-center gap-3 whitespace-nowrap text-[17px] font-bold">
            <svg aria-hidden viewBox="0 0 100 100" className="h-[30px] w-[30px] shrink-0">
              <defs>
                <clipPath id="lbHeaderMarkClip">
                  <circle cx="50" cy="50" r="42.5" />
                </clipPath>
              </defs>
              <circle cx="50" cy="50" r="48" fill="#061820" />
              <circle cx="50" cy="50" r="45.5" fill="#00b7fd" />
              <circle cx="50" cy="50" r="40" fill="#061820" />
              <g clipPath="url(#lbHeaderMarkClip)">
                <path
                  fill="#00b7fd"
                  d="M50 4.5L62.2 37.5H56.2L50 20L43.8 37.5H37.8ZM10.5 35.5H89.5L86.3 39.8H13.7ZM14.7 41.8H85.3L82.1 46.1H17.9ZM18.9 48.1H81.1L77.9 52.4H22.1ZM34.5 50H42.5L29.5 93H17.5ZM65.5 50H57.5L70.5 93H82.5Z"
                />
                <path fill="#061820" d="M45.2 34.5H54.8L56.8 40.5H43.2ZM42.8 47H57.2L59 53.5H41Z" />
              </g>
              <path d="M44 62.5L58.5 71.5L44 80.5Z" fill="#dcf4ff" />
            </svg>
            루미아 브리핑룸
            <span className="font-hud flex flex-col text-left font-normal leading-tight">
              {version && <span className="text-[11px] text-zinc-500">{version}</span>}
              <span className="lb-cap text-[9.5px]">UNOFFICIAL FAN TOOL</span>
            </span>
            <UpdateBadge />
          </h1>
          <nav className="flex gap-1 self-stretch" role="tablist">
            {navTabs.map((t) => (
              <button
                key={t.id}
                type="button"
                role="tab"
                aria-selected={tab === t.id}
                className={`lb-tab px-[18px] text-[15px] font-semibold transition-colors ${
                  tab === t.id ? 'lb-tab-on text-white' : 'text-zinc-400 hover:text-zinc-100'
                }`}
                onClick={() => selectTab(t.id)}
              >
                {t.label}
              </button>
            ))}
          </nav>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            className="font-hud inline-flex h-[34px] w-[34px] items-center justify-center rounded-md border border-zinc-600 text-sm font-semibold leading-none text-zinc-300 transition hover:border-sky-500 hover:bg-sky-500/10 hover:text-white"
            aria-label="사용 안내"
            title="풀영상·후보·클립이 무엇인지 안내"
            onClick={() => setShowGuide(true)}
          >
            ?
          </button>
          <button
            type="button"
            className="inline-flex h-[34px] items-center gap-1.5 rounded-md border border-zinc-600 px-3 text-sm text-zinc-200 transition hover:border-sky-500 hover:bg-sky-500/10 hover:text-white"
            onClick={() => {
              setSettingsTab('general')
              setShowSettings(true)
            }}
          >
            ⚙ 옵션
          </button>
        </div>
      </header>

      <ActivityBar items={stripItems(tasks, backfill)} />
      <WatchFailureBanner />
      <NoticeBanner />
      {!firstRun && !showSettings && (
        <CleanupRuleNotice
          onOpenOptions={() => {
            setSettingsTab('cleanup')
            setShowSettings(true)
          }}
        />
      )}

      <UpdateBanner />

      {isDev && (
        <div className={tab === 'admin' ? 'flex flex-1 flex-col' : 'hidden'}>
          <AdminPanel active={tab === 'admin'} />
        </div>
      )}

      <div className={tab === 'steam' ? 'flex flex-1 flex-col' : 'hidden'}>
        <GameList
          key={browserKey}
          active={tab === 'steam'}
          nav={gameNav('steam')}
          refreshTick={refreshTick}
          analysis={analysisPanel(tasks, backfill)}
          onBackfill={() => setShowBackfill(true)}
          backfillLabel={backfillRunning ? `과거 녹화 분석 중 ${progressPercent(backfill)}%` : '과거 녹화 분석'}
          confirmDelete={confirmDelete}
          onConfirmDeleteChange={changeConfirmDelete}
          deleteMode={deleteMode}
          onDeleteModeChange={changeDeleteMode}
        />
      </div>

      <div key={`vod-${browserKey}`} className={tab === 'vod' ? 'flex flex-1 flex-col' : 'hidden'}>
        <VodGameList
          active={tab === 'vod'}
          nav={gameNav('vod')}
          refreshTick={refreshTick}
          confirmDelete={confirmDelete}
          onConfirmDeleteChange={changeConfirmDelete}
          deleteMode={deleteMode}
          onDeleteModeChange={changeDeleteMode}
          onAddVodSources={() => {
            setSettingsTab('vod')
            setShowSettings(true)
          }}
        />
      </div>

      <div className={tab === 'library' ? 'flex flex-1 flex-col' : 'hidden'}>
        <ClipArchive
          key={`library-${browserKey}`}
          active={tab === 'library'}
          category={routeOf('library').category ?? null}
          onCategoryChange={(name, replace) => navigate({ tab: 'library', category: name ?? undefined }, replace)}
          clipId={routeOf('library').clip ?? null}
          onClipChange={(name, id, replace) => navigate({ tab: 'library', category: name ?? undefined, clip: id ?? undefined }, replace)}
          onCloseClip={() => back(routeOf('library'))}
          onOpenGame={(tab, gameKey, candidateId) => navigate({ tab, game: gameKey, cand: candidateId })}
          onOpenStorage={() => {
            setSettingsTab('general')
            setShowSettings(true)
          }}
          refreshTick={refreshTick}
          confirmDelete={confirmDelete}
          onConfirmDeleteChange={changeConfirmDelete}
          deleteMode={deleteMode}
          onDeleteModeChange={changeDeleteMode}
        />
      </div>

      {showBackfill && (
        <BackfillDialog
          status={backfill}
          onStatusChange={setBackfill}
          onClose={() => {
            setShowBackfill(false)
            if (backfill.state === 'done' || backfill.state === 'cancelled') setBrowserKey((k) => k + 1)
          }}
        />
      )}

      {showGuide && <GuideDialog onClose={() => setShowGuide(false)} />}
      {showSettings && (
        <SettingsModal
          confirmDelete={confirmDelete}
          onConfirmDeleteChange={changeConfirmDelete}
          deleteMode={deleteMode}
          onDeleteModeChange={changeDeleteMode}
          initialTab={settingsTab}
          onClose={() => setShowSettings(false)}
          onClipsDirChanged={() => setBrowserKey((k) => k + 1)}
        />
      )}

      {legacyTrashCount > 0 && (
        <LegacyTrashDialog
          count={legacyTrashCount}
          onDone={() => {
            setLegacyTrashCount(0)
            setBrowserKey((k) => k + 1)
          }}
          onLater={() => setLegacyTrashCount(0)}
        />
      )}
    </div>
  )
}
