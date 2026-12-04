import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { dayAnchorId, dayId, visibleCollapsed } from '../dayFold'
import { groupByDay } from '../gameDays'
import type { GameSummary } from '../games'
import { getGameList, setGamePinned } from '../gamesApi'
import { trackStartup } from '../bootStartup'
import { onlyDueGames } from '../cleanupPreview'
import { formatAgo } from '../grouping'
import { gameCountLabel } from '../listLoad'
import { matchLabel } from '../search'
import { useSearch } from '../useSearch'
import { formatBytes } from '../retention'
import { useCleanupPreview } from '../useCleanupPreview'
import { useStorageUsage } from '../useStorageUsage'
import { useListScroll } from '../useListScroll'
import { returnedToList } from '../listLoad'
import type { GameNav } from '../useRoute'
import { useDayFold } from '../useDayFold'
import { useGameDelete } from '../useGameDelete'
import { useGameEdit } from '../useGameEdit'
import { useConfirm } from '../confirmContext'
import { reanalyzeConfirmMessage } from '../reanalyze'
import { useGameJobs } from '../useGameJobs'
import type { DeleteMode } from '../deleteConfirm'
import { EMPTY_GAME_FILTER, filterActive, filterGames, kindCounts, type GameFilter } from '../gameFilter'
import { DueOnlyToggle } from './DueOnlyToggle'
import { GameFilterBar } from './GameFilterBar'
import { GameDayHeader } from './GameDayHeader'
import { GameRow } from './GameRow'
import { GameViewer } from './GameViewer'
import { EmptyPanel } from './EmptyPanel'
import { LoadPanel } from './LoadPanel'
import type { AnalysisPanelView } from '../analysisProgress'
import { SearchBox } from './SearchBox'
import { StorageUsageBar } from './StorageUsageBar'

function formatShort(iso: string | null): string {
  if (!iso) return '시각 미상'
  const d = new Date(iso)
  const hh = String(d.getHours()).padStart(2, '0')
  const mm = String(d.getMinutes()).padStart(2, '0')
  return `${d.getMonth() + 1}/${d.getDate()} ${hh}:${mm}`
}

interface Props {
  active: boolean
  nav: GameNav
  refreshTick: number
  analysis: AnalysisPanelView | null
  onBackfill: () => void
  backfillLabel: string
  confirmDelete: boolean
  onConfirmDeleteChange: (value: boolean) => void
  deleteMode: DeleteMode
  onDeleteModeChange: (value: DeleteMode) => void
}

export function GameList({
  active,
  nav,
  refreshTick,
  analysis,
  onBackfill,
  backfillLabel,
  confirmDelete,
  onConfirmDeleteChange,
  deleteMode,
  onDeleteModeChange,
}: Props) {
  const [games, setGames] = useState<GameSummary[] | null>(null)
  const [storageMissing, setStorageMissing] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const open = nav.openKey
  const rememberScroll = useListScroll(open, active)
  const [dueOnly, setDueOnly] = useState(false)
  const cleanup = useCleanupPreview(active)
  const storage = useStorageUsage(active, games)
  const [gameFilter, setGameFilter] = useState<GameFilter>(EMPTY_GAME_FILTER)
  const filtering = filterActive(gameFilter)
  const filtered = useMemo(() => filterGames(games ?? [], gameFilter), [games, gameFilter])
  const kinds = useMemo(() => kindCounts(games ?? []), [games])
  const pinnedCount = useMemo(() => (games ?? []).filter((g) => g.pinned).length, [games])
  const shown = useMemo(() => onlyDueGames(filtered, cleanup, dueOnly), [filtered, cleanup, dueOnly])
  const dueCount = useMemo(() => onlyDueGames(filtered, cleanup, true).length, [filtered, cleanup])
  const dayGroups = useMemo(
    () => groupByDay(shown.map((g) => ({ ...g, matchStartUtc: g.matchStartUtc ?? '' }))),
    [shown],
  )
  const dayList = useMemo(() => dayGroups.map((d) => d.day), [dayGroups])
  const fold = useDayFold('steam', dayList)

  const loadSeq = useRef(0)
  const queryRef = useRef('')
  const load = useCallback(() => {
    const seq = ++loadSeq.current
    trackStartup('GAME_INDEX', getGameList('steam', queryRef.current), (list) => String(list.games.length))
      .then((list) => {
        if (seq !== loadSeq.current) return
        setGames(list.games)
        setStorageMissing(list.storageMissing)
      })
      .catch((e: Error) => setError(e.message))
  }, [])
  const search = useSearch(active, load)
  queryRef.current = search.applied
  const [fullBytes, setFullBytes] = useState(0)
  useEffect(() => {
    if (games && !search.applied) setFullBytes(games.reduce((sum, g) => sum + (g.fullVideoSizeBytes ?? 0), 0))
  }, [games, search.applied])
  const collapsedDays = visibleCollapsed(fold.collapsed, search.searching)
  const [viewerTick, setViewerTick] = useState(0)
  const jobs = useGameJobs(
    useCallback(() => {
      load()
      setViewerTick((t) => t + 1)
    }, [load]),
  )
  const gameEdit = useGameEdit({
    onDone: () => {
      load()
      setViewerTick((t) => t + 1)
    },
    onError: setError,
  })
  const ask = useConfirm()
  const reanalyzeItem = (key: string) => ({
    label: '다시 분석',
    disabled: key in jobs.jobs,
    title: '원본 녹화가 남아 있으면 풀영상·후보·결과표·초상화를 전부 다시 만들고, 없으면 풀영상에서 후보만 다시 찾습니다',
    onSelect: async () => {
      try {
        const mode = await jobs.plan(key)
        if (mode === null) return jobs.fail(key, '원본 녹화도 풀영상도 남아 있지 않아 다시 분석할 수 없습니다')
        const answer = await ask({ message: reanalyzeConfirmMessage(), confirmLabel: '다시 분석' })
        if (answer.ok) jobs.startReanalysis(key)
      } catch (e) {
        jobs.fail(key, (e as Error).message)
      }
    },
  })
  const gameDelete = useGameDelete({
    confirmDelete,
    onConfirmDeleteChange,
    deleteMode,
    onDeleteModeChange,
    onDone: load,
    onError: setError,
  })
  const viewerDelete = useGameDelete({
    confirmDelete,
    onConfirmDeleteChange,
    deleteMode,
    onDeleteModeChange,
    onDone: () => {
      nav.close()
      load()
    },
    onError: setError,
  })

  useEffect(() => {
    if (active) load()
  }, [active, load, refreshTick])

  const prevOpen = useRef(open)
  useEffect(() => {
    if (returnedToList(prevOpen.current, open)) load()
    prevOpen.current = open
  }, [open, load])

  if (open) {
    const summary = games?.find((g) => g.key === open)
    return (
      <>
        <GameViewer key={`${open}-${viewerTick}`} active={active} gameKey={open} initialSelected={nav.openCand} backLabel={nav.backLabel} autoPlay={viewerTick === 0 && nav.userOpened} onMissing={nav.missing} onBack={nav.close} onChanged={load} menu={summary && viewerDelete.menuFor(open, summary, [...gameEdit.menuItems(open, summary), reanalyzeItem(open)])} />
        {viewerDelete.dialog}
        {gameEdit.dialog}
      </>
    )
  }

  if (!games) {
    return (
      <div className="flex min-h-[50vh] flex-col items-center justify-center gap-3 px-4 text-center" data-testid="steam-loading">
        {error ? <p className="text-sm text-rose-300">{error}</p> : <LoadPanel title="Game List" label="GAME_INDEX" detail="게임 목록을 불러오는 중입니다" />}
      </div>
    )
  }

  return (
    <div className="mx-auto flex w-full max-w-[1760px] flex-1 flex-col gap-2 px-6 pb-6 pt-5">
      <div className="lb-ticks mb-3 flex flex-wrap items-center gap-3 rounded-md border border-zinc-700/70 bg-zinc-950/60 px-3 py-2.5 text-base text-zinc-200">
        {games.length > 0 && (
          <>
            <button
              type="button"
              className="rounded-md border border-zinc-600/70 px-3 py-1.5 text-sm transition hover:bg-zinc-700 disabled:opacity-40"
              disabled={search.searching || fold.collapsed.size === 0}
              onClick={fold.expandAll}
            >
              날짜 모두 펼치기
            </button>
            <button
              type="button"
              className="rounded-md border border-zinc-600/70 px-3 py-1.5 text-sm transition hover:bg-zinc-700 disabled:opacity-40"
              disabled={search.searching || fold.allCollapsed}
              onClick={fold.collapseAll}
            >
              날짜 모두 접기
            </button>
          </>
        )}
        <DueOnlyToggle checked={dueOnly} count={dueCount} onChange={setDueOnly} />
        {games.length > 0 && <GameFilterBar filter={gameFilter} counts={kinds} pinnedCount={pinnedCount} onChange={setGameFilter} />}
        <button
          type="button"
          className="rounded-md border border-zinc-600/70 px-3 py-1.5 text-sm text-zinc-200 transition hover:bg-zinc-700"
          title="게임 로그에 남지 않은 과거 녹화에서 게임을 찾아 만듭니다"
          onClick={onBackfill}
        >
          {backfillLabel}
        </button>
        <span>{gameCountLabel({ loaded: true, total: games.length, shown: shown.length, dueOnly: dueOnly || filtering, searching: search.searching })}</span>
        <StorageUsageBar totals={storage} tabBytes={storage ? storage.steamBytes : fullBytes} />
        {!(storage && storage.autoCleanEnabled && storage.limitGb) && (
          <span className="text-sm text-zinc-400">풀영상 {formatBytes(fullBytes)}</span>
        )}
        <div className="ml-auto"><SearchBox value={search.query} onChange={search.setQuery} label="게임 검색" placeholder="게임·후보·클립·메모 검색" /></div>
      </div>
      {(dueOnly || filtering) && games.length > 0 && shown.length === 0 && (
        <p className="py-10 text-center text-sm text-zinc-500">{dueOnly ? '삭제 예정인 게임이 없습니다.' : '필터에 맞는 게임이 없습니다.'}</p>
      )}
      {games.length === 0 && !storageMissing && search.searching && <p className="py-10 text-center text-sm text-zinc-500">검색에 맞는 게임이 없습니다.</p>}
      {games.length === 0 && storageMissing && (
        <EmptyPanel tag="OFFLINE" title="풀영상 드라이브를 찾을 수 없습니다" testId="steam-storage-missing">
          <p className="max-w-md break-all text-sm leading-relaxed text-zinc-400">
            <code className="text-zinc-200">{storageMissing}</code> 에 연결할 수 없어 게임을 보여 줄 수 없습니다. 게임이 지워진 것이
            아닙니다 — 외장 드라이브라면 연결한 뒤 이 탭을 다시 열어 주세요. 그동안 자동 정리는 멈춥니다.
          </p>
        </EmptyPanel>
      )}
      {games.length === 0 && !storageMissing && !search.searching && analysis && (
        <div className="flex min-h-[50vh] flex-col items-center justify-center gap-3 px-4 text-center" data-testid="steam-analyzing">
          <LoadPanel title={analysis.title} label={analysis.label} fraction={analysis.fraction} detail={analysis.detail} />
          <p className="text-xs text-zinc-500">{analysis.hint}</p>
        </div>
      )}
      {games.length === 0 && !storageMissing && !search.searching && !analysis && (
        <EmptyPanel tag="STANDBY" title="아직 처리한 게임이 없습니다" testId="steam-empty">
          <p className="max-w-md text-sm leading-relaxed text-zinc-400">
            게임을 한 판 마치면 전체 영상과 교전 후보가 여기에 쌓입니다. 이미 녹화해 둔 게임은 위쪽 "과거 녹화 분석"으로 가져올 수 있습니다.
          </p>
        </EmptyPanel>
      )}
      {dayGroups.map((dayGroup) => (
        <section
          key={dayGroup.day ?? 'unknown'}
          id={dayAnchorId('steam', dayGroup.day)}
          className="flex flex-col gap-2 [&+&]:mt-4"
        >
          <GameDayHeader
            day={dayGroup.day}
            gameCount={dayGroup.games.length}
            clipCount={dayGroup.games.reduce((n, g) => n + g.savedClipCount, 0)}
            clipBytes={dayGroup.games.reduce((n, g) => n + (g.fullVideoSizeBytes ?? 0), 0)}
            bytesLabel="풀영상 "
            collapsed={collapsedDays.has(dayId(dayGroup.day))}
            onToggle={() => fold.toggle(dayGroup.day)}
          />
          {!collapsedDays.has(dayId(dayGroup.day)) && (
          <ul className="flex flex-col gap-2">
            {dayGroup.games.map((g) => (
              <GameRow
                key={g.key}
                game={g}
                time={{ main: formatShort(g.matchStartUtc), sub: g.matchStartUtc ? formatAgo(g.matchStartUtc) : '' }}
                due={cleanup[g.key]}
                matchText={matchLabel(g.match)}
                menu={gameDelete.menuFor(g.key, g, [...gameEdit.menuItems(g.key, g), reanalyzeItem(g.key)])}
                onRename={(title) => void gameEdit.saveTitle(g.key, title)}
                onOpen={() => {
                  rememberScroll()
                  nav.open(g.key)
                }}
                job={
                  jobs.jobs[g.key]
                    ? { text: jobs.jobs[g.key].text, queued: jobs.jobs[g.key].state === 'queued', onCancel: () => void jobs.cancel(g.key) }
                    : undefined
                }
                rebuild={
                  g.canRebuildFullVideo && !g.hasFullVideo
                    ? {
                        label: '풀영상 만들기',
                        disabled: g.key in jobs.jobs,
                        onClick: () => jobs.startRebuild(g.key),
                      }
                    : undefined
                }
                onPin={() =>
                  void setGamePinned(g.key, !g.pinned)
                    .then(load)
                    .catch((err: Error) => setError(err.message))
                }
              />
            ))}
          </ul>
          )}
        </section>
      ))}
      {jobs.result && (
        <p className={`text-sm ${jobs.result.error ? 'text-rose-300' : 'text-emerald-300'}`}>{jobs.result.text}</p>
      )}
      {error && <p className="text-sm text-rose-300">{error}</p>}
      {gameDelete.dialog}
      {gameEdit.dialog}
    </div>
  )
}
