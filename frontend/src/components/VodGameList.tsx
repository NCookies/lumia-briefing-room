import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useConfirm } from '../confirmContext'
import type { DeleteMode } from '../deleteConfirm'
import { onlyDueGames } from '../cleanupPreview'
import { dayAnchorId, dayId, visibleCollapsed } from '../dayFold'
import type { GameSummary } from '../games'
import { getGames, setGamePinned } from '../gamesApi'
import { trackStartup } from '../bootStartup'
import { useGameDelete } from '../useGameDelete'
import { useGameEdit } from '../useGameEdit'
import { formatBytes } from '../retention'
import { useCleanupPreview } from '../useCleanupPreview'
import { useStorageUsage } from '../useStorageUsage'
import { useListScroll } from '../useListScroll'
import { gameCountLabel, listLoading, returnedToList } from '../listLoad'
import type { GameNav } from '../useRoute'
import { useDayFold } from '../useDayFold'
import { matchLabel } from '../search'
import { useSearch } from '../useSearch'
import {
  cancelAnalysis,
  deleteVod,
  deleteVodClips,
  getAnalysis,
  getDeleteSourceAfter,
  listVods,
  setDeleteSourceAfter,
  setStreamer,
  setVideoDate,
  startAnalysis,
  startFullVideos,
  type AnalysisJob,
} from '../vodApi'
import { groupVodsByDate } from '../vodDates'
import { resolvedDeleteSource } from '../vodDeleteSource'
import { vodAnalyzeConfirmMessage, vodDoneNotice } from '../vodAnalyzeConfirm'
import { analysisEnded, buildableGameCount, groupGamesByVod, vodDeleteAllMessage, vodGameTime, vodRemoveMessage, vodTotals, withGamesOnly } from '../vodGames'
import { probeProgress, type Vod } from '../vodGrouping'
import { DeleteConfirmDialog } from './DeleteConfirmDialog'
import { EMPTY_GAME_FILTER, filterActive, filterGames, kindCounts, type GameFilter } from '../gameFilter'
import { DueOnlyToggle } from './DueOnlyToggle'
import { GameFilterBar } from './GameFilterBar'
import { GameDayHeader } from './GameDayHeader'
import { GameRow } from './GameRow'
import { GameViewer } from './GameViewer'
import { LoadingBar } from './LoadingBar'
import { LoadPanel } from './LoadPanel'
import { SearchBox } from './SearchBox'
import { StorageUsageBar } from './StorageUsageBar'
import { EmptyPanel } from './EmptyPanel'
import { VideoFormatHelp } from './VideoFormatHelp'
import { VodSection } from './VodSection'

interface DeleteRequest {
  label: string
  run: (mode: DeleteMode) => Promise<unknown>
}

interface Props {
  active: boolean
  nav: GameNav
  refreshTick: number
  confirmDelete: boolean
  onConfirmDeleteChange: (value: boolean) => void
  deleteMode: DeleteMode
  onDeleteModeChange: (value: DeleteMode) => void
  onAddVodSources: () => void
}

/** 영상 파일 탭: 날짜 머리줄 > 영상 묶음(분석·이름·날짜 조작 그대로) > 게임 행(스팀 녹화 탭과 같은 모양) → 게임을 누르면 풀영상 화면. */
export function VodGameList({
  active,
  nav,
  refreshTick,
  confirmDelete,
  onConfirmDeleteChange,
  deleteMode,
  onDeleteModeChange,
  onAddVodSources,
}: Props) {
  const [vods, setVods] = useState<Vod[]>([])
  const [vodsLoaded, setVodsLoaded] = useState(false)
  const [games, setGames] = useState<GameSummary[] | null>(null)
  const [job, setJob] = useState<AnalysisJob | null>(null)
  const open = nav.openKey
  const rememberScroll = useListScroll(open, active)
  const [error, setError] = useState<string | null>(null)
  const [actionError, setActionError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [collapsedVods, setCollapsedVods] = useState<Set<string>>(new Set())
  const [deleteRequest, setDeleteRequest] = useState<DeleteRequest | null>(null)
  const ask = useConfirm()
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

  const loadSeq = useRef(0)
  const queryRef = useRef('')
  const reloadGames = useCallback(() => {
    const seq = ++loadSeq.current
    return trackStartup('GAME_INDEX', getGames('vod', queryRef.current), (list) => String(list.length))
      .then((list) => seq === loadSeq.current && setGames(list))
      .catch((e: Error) => setError(e.message))
  }, [])
  const search = useSearch(active, reloadGames)
  queryRef.current = search.applied
  const searching = search.searching

  const groups = useMemo(() => {
    if (games === null) return []
    const all = groupGamesByVod(vods, shown)
    return dueOnly || filtering || searching ? withGamesOnly(all) : all
  }, [vods, games, shown, dueOnly, filtering, searching])
  const dateGroups = useMemo(() => groupVodsByDate(groups, 'desc'), [groups])
  const days = useMemo(() => dateGroups.map((d) => d.day), [dateGroups])
  const fold = useDayFold('vod', days)
  const [fullBytes, setFullBytes] = useState(0)
  useEffect(() => {
    if (games && !search.applied) setFullBytes(vodTotals(games).bytes)
  }, [games, search.applied])
  const collapsedDays = visibleCollapsed(fold.collapsed, searching)

  const reloadVods = useCallback(() => {
    return listVods()
      .then(setVods)
      .catch((e: Error) => setError(e.message))
      .finally(() => setVodsLoaded(true))
  }, [])

  const reload = useCallback(() => {
    setError(null)
    return Promise.all([reloadVods(), reloadGames()])
  }, [reloadVods, reloadGames])

  const [refreshing, setRefreshing] = useState(false)
  const refresh = useCallback(() => {
    setRefreshing(true)
    reload().finally(() => setRefreshing(false))
  }, [reload])

  useEffect(() => {
    if (active) reload()
  }, [active, reload])

  const prevOpen = useRef(open)
  useEffect(() => {
    if (returnedToList(prevOpen.current, open)) reloadGames()
    prevOpen.current = open
  }, [open, reloadGames])

  const handledTick = useRef(refreshTick)
  useEffect(() => {
    if (handledTick.current === refreshTick) return
    handledTick.current = refreshTick
    if (active) reload()
  }, [refreshTick, active, reload])

  const gameDelete = useGameDelete({
    confirmDelete,
    onConfirmDeleteChange,
    deleteMode,
    onDeleteModeChange,
    onDone: reload,
    onError: setActionError,
  })
  const viewerDelete = useGameDelete({
    confirmDelete,
    onConfirmDeleteChange,
    deleteMode,
    onDeleteModeChange,
    onDone: () => {
      nav.close()
      reload()
    },
    onError: setActionError,
  })

  const [viewerTick, setViewerTick] = useState(0)
  const gameEdit = useGameEdit({
    onDone: () => {
      reload()
      setViewerTick((t) => t + 1)
    },
    onError: setActionError,
  })

  const runningVodId = vods.find((v) => v.status === 'analyzing')?.id ?? null
  const probe = probeProgress(vods)

  const lastRunningVodId = useRef(runningVodId)
  useEffect(() => {
    if (analysisEnded(lastRunningVodId.current, runningVodId)) reloadGames()
    lastRunningVodId.current = runningVodId
  }, [runningVodId, reloadGames])

  useEffect(() => {
    if (!active || !probe.active) return
    const timer = setInterval(() => {
      listVods()
        .then(setVods)
        .catch(() => {})
    }, 2000)
    return () => clearInterval(timer)
  }, [active, probe.active])

  const hasQueuedVod = vods.some((v) => v.status === 'queued')
  useEffect(() => {
    if (!active || (runningVodId === null && !hasQueuedVod)) return
    const timer = setInterval(async () => {
      try {
        if (runningVodId === null) {
          setVods(await listVods())
          return
        }
        const status = await getAnalysis(runningVodId)
        setJob(status)
        setVods(await listVods())
        if (status.state === 'running') return
        if (status.state === 'error') setActionError(status.message ?? '작업에 실패했습니다')
        if (status.state === 'done') setNotice(vodDoneNotice(status))
        reloadGames()
      } catch (e) {
        setActionError((e as Error).message)
      }
    }, 2000)
    return () => clearInterval(timer)
  }, [active, runningVodId, hasQueuedVod, reloadGames])

  const runAndReload = async (action: () => Promise<unknown>) => {
    setActionError(null)
    try {
      await action()
    } catch (e) {
      setActionError((e as Error).message)
    } finally {
      reload()
    }
  }

  const requestDelete = (label: string, run: (mode: DeleteMode) => Promise<unknown>) => {
    if (!confirmDelete) {
      void runAndReload(() => run(deleteMode))
      return
    }
    setDeleteRequest({ label, run })
  }

  const handleDeleteConfirm = async ({ mode, skipNext }: { mode: DeleteMode; skipNext: boolean }) => {
    const request = deleteRequest
    setDeleteRequest(null)
    if (skipNext) onConfirmDeleteChange(false)
    if (mode !== deleteMode) onDeleteModeChange(mode)
    if (request) await runAndReload(() => request.run(mode))
  }

  const handleAnalyze = async (vod: Vod, options: { force?: boolean; rebuild?: boolean }) => {
    const fromFull = !vod.exists && vod.canReanalyzeFromFullVideos === true
    const result = await ask({
      message: vodAnalyzeConfirmMessage(vod.name, options, fromFull),
      confirmLabel: options.force ? '다시 분석' : options.rebuild ? '다시 만들기' : '분석 시작',
    })
    if (!result.ok) return

    if (fromFull) {
      setActionError(null)
      setNotice(null)
      try {
        await startAnalysis(vod.id, {})
        reloadVods()
      } catch (e) {
        setActionError((e as Error).message)
      }
      return
    }

    let deleteSource = resolvedDeleteSource(await getDeleteSourceAfter())
    if (deleteSource === null) {
      const choice = await ask({
        message: '게임 풀영상 저장이 끝나면 원본 영상 파일을 삭제할까요?',
        confirmLabel: '삭제',
        cancelLabel: '삭제 안 함',
        allowSkip: true,
        danger: true,
      })
      deleteSource = choice.ok
      if (choice.skipNext) await setDeleteSourceAfter(choice.ok ? 'always' : 'never')
    }

    setActionError(null)
    setNotice(null)
    try {
      await startAnalysis(vod.id, { ...options, deleteSource })
      reloadVods()
    } catch (e) {
      setActionError((e as Error).message)
    }
  }

  const handleBuildFullVideos = async (vod: Vod, count: number) => {
    const size = vod.sizeBytes ? `디스크를 최대 ${formatBytes(vod.sizeBytes)}(원본 크기) 안에서 새로 씁니다.` : ''
    const result = await ask({
      message: `"${vod.name}" 에서 이전 버전에 분석한 게임 ${count}개의 풀영상을 원본에서 잘라 만듭니다.\n원본 영상은 그대로 두고, 저장해 둔 클립은 다시 만들지 않습니다. ${size}\n게임마다 결과 화면·초상화를 다시 찾아 몇 분 걸립니다(게임 하나에 30초~1분). 계속하시겠습니까?`,
      confirmLabel: '풀영상 만들기',
    })
    if (!result.ok) return
    setActionError(null)
    setNotice(null)
    try {
      await startFullVideos(vod.id)
      reloadVods()
    } catch (e) {
      setActionError((e as Error).message)
    }
  }

  const handleCancel = (vod: Vod) =>
    cancelAnalysis(vod.id)
      .then(reloadVods)
      .catch((e: Error) => setActionError(e.message))

  const handleRenameStreamer = (vod: Vod, name: string) =>
    setStreamer(vod.id, name)
      .then(reloadVods)
      .catch((e: Error) => setActionError(e.message))

  const handleEditVideoDate = (vod: Vod, date: string) =>
    setVideoDate(vod.id, date)
      .then(reloadVods)
      .catch((e: Error) => setActionError(e.message))

  const handleDeleteAll = (vodId: string, name: string, totals: ReturnType<typeof vodTotals>) =>
    requestDelete(vodDeleteAllMessage(name, totals.games, totals.autoClips, totals.clips), () => deleteVodClips(vodId))

  const handleRemoveVod = async (id: string, name: string, keptClips: number) => {
    const result = await ask({
      message: vodRemoveMessage(name, keptClips),
      confirmLabel: '목록에서 삭제',
      danger: true,
    })
    if (result.ok) await runAndReload(() => deleteVod(id))
  }

  if (open) {
    const summary = games?.find((g) => g.key === open)
    return (
      <>
        <GameViewer key={`${open}-${viewerTick}`} active={active} gameKey={open} initialSelected={nav.openCand} autoPlay={nav.userOpened} onMissing={nav.missing} backLabel={nav.backLabel ?? '← 영상 목록'} onBack={nav.close} onChanged={reloadGames} menu={summary && viewerDelete.menuFor(open, summary, [gameEdit.menuItem(open, summary)])} />
        {viewerDelete.dialog}
        {gameEdit.dialog}
      </>
    )
  }

  const allGames = games ?? []
  const total = vodTotals(allGames)
  const loading = listLoading({ vodsLoaded, gamesLoaded: games !== null, failed: error !== null })
  const empty = !loading && games !== null && groups.length === 0 && !dueOnly && !filtering && !searching

  return (
    <div className="mx-auto flex w-full max-w-[1760px] flex-1 flex-col gap-2 px-6 pb-6 pt-5">
      <div className="lb-ticks mb-3 flex flex-wrap items-center gap-3 rounded-md border border-zinc-700/70 bg-zinc-950/60 px-3 py-2.5 text-base text-zinc-200">
        {days.length > 0 && (
          <>
            <button
              type="button"
              className="rounded-md border border-zinc-600/70 px-3 py-1.5 text-sm transition hover:bg-zinc-700 disabled:opacity-40"
              disabled={searching || fold.collapsed.size === 0}
              onClick={fold.expandAll}
            >
              날짜 모두 펼치기
            </button>
            <button
              type="button"
              className="rounded-md border border-zinc-600/70 px-3 py-1.5 text-sm transition hover:bg-zinc-700 disabled:opacity-40"
              disabled={searching || fold.allCollapsed}
              onClick={fold.collapseAll}
            >
              날짜 모두 접기
            </button>
          </>
        )}
        <DueOnlyToggle checked={dueOnly} count={dueCount} onChange={setDueOnly} />
        {total.games > 0 && <GameFilterBar filter={gameFilter} counts={kinds} pinnedCount={pinnedCount} onChange={setGameFilter} />}
        <button
          type="button"
          className="rounded-md border border-zinc-600/70 px-3 py-1.5 text-sm text-zinc-200 transition hover:bg-zinc-700 disabled:opacity-40"
          title="영상 파일 목록과 분석 결과를 다시 읽습니다"
          disabled={refreshing}
          onClick={refresh}
        >
          {refreshing ? '읽는 중…' : '새로고침'}
        </button>
        <span>{gameCountLabel({ loaded: games !== null, total: total.games, shown: shown.length, dueOnly: dueOnly || filtering, searching })}</span>
        <StorageUsageBar totals={storage} tabBytes={storage ? storage.vodBytes : fullBytes} />
        {games !== null && !(storage && storage.autoCleanEnabled && storage.limitGb) && (
          <span className="text-sm text-zinc-400">풀영상 {formatBytes(fullBytes)}</span>
        )}
        <div className="ml-auto"><SearchBox value={search.query} onChange={search.setQuery} label="게임 검색" placeholder="게임·후보·메모·영상 검색" /></div>
      </div>

      {loading && (
        <div className="flex min-h-[40vh] items-center justify-center" data-testid="vod-loading">
          <LoadPanel title="Video Files" label="VOD_INDEX" detail="영상 파일 목록을 불러오는 중입니다" />
        </div>
      )}
      {vodsLoaded && probe.active && (
        <div className="rounded-lg border border-zinc-700/60 bg-zinc-800/60 p-3">
          <LoadingBar
            label={`영상 정보를 읽는 중입니다 (${probe.done}/${probe.total})`}
            detail="용량이 큰 영상은 길이를 읽는 데 1분 넘게 걸릴 수 있습니다. 그동안에도 다른 화면은 쓸 수 있고, 끝나면 목록이 자동으로 채워집니다."
            percent={probe.percent}
          />
        </div>
      )}
      {error && <p className="text-sm text-rose-400">오류가 발생했습니다: {error}</p>}
      {actionError && <p className="text-sm text-rose-400">{actionError}</p>}
      {notice && <p className="text-sm text-emerald-400">{notice}</p>}

      {searching && games !== null && groups.length === 0 && <p className="text-sm text-zinc-500">검색에 맞는 게임이 없습니다.</p>}
      {(dueOnly || filtering) && !searching && groups.length === 0 && (
        <p className="text-sm text-zinc-500">{dueOnly ? '삭제 예정인 게임이 없습니다.' : '필터에 맞는 게임이 없습니다.'}</p>
      )}

      {empty && (
        <EmptyPanel tag="NO SOURCE" title="분석할 영상 파일이 없습니다. 영상 파일이나 폴더를 추가해 주세요">
          <button
            type="button"
            className="rounded-md border border-sky-500 bg-sky-500/15 px-5 py-2 text-sm font-semibold text-sky-100 transition hover:bg-sky-500/30"
            onClick={onAddVodSources}
          >
            영상 경로 추가
          </button>
          <span className="flex items-center gap-1.5 text-xs text-zinc-400">
            어떤 영상을 넣을 수 있나요?
            <VideoFormatHelp centered />
          </span>
        </EmptyPanel>
      )}

      <div className="flex flex-col gap-3">
        {dateGroups.map((dateGroup) => (
          <section key={dateGroup.day ?? 'unknown'} id={dayAnchorId('vod', dateGroup.day)} className="flex flex-col gap-3 [&+&]:mt-5">
            <GameDayHeader
              day={dateGroup.day}
              videoCount={dateGroup.vods.length}
              gameCount={dateGroup.vods.reduce((n, vg) => n + vg.games.length, 0)}
              clipCount={dateGroup.vods.reduce((n, vg) => n + vodTotals(vg.games).clips, 0)}
              clipBytes={dateGroup.vods.reduce((n, vg) => n + vodTotals(vg.games).bytes, 0)}
              bytesLabel="풀영상 "
              collapsed={collapsedDays.has(dayId(dateGroup.day))}
              onToggle={() => fold.toggle(dateGroup.day)}
            />
            {!collapsedDays.has(dayId(dateGroup.day)) &&
              dateGroup.vods.map((vg) => {
                const totals = vodTotals(vg.games)
                const buildable = buildableGameCount(vg.games)
                const vod = vg.vod
                return (
                  <VodSection
                    key={vg.vodId}
                    name={vg.name}
                    vod={vod}
                    job={job?.id === vg.vodId ? job : null}
                    expanded={searching || !collapsedVods.has(vg.vodId)}
                    gameCount={totals.games}
                    clipCount={totals.clips}
                    visibleGameCount={vg.games.length}
                    clipBytes={totals.bytes}
                    bytesLabel="풀영상 "
                    deletable={vg.games.length > 0 || (vod?.clipCount ?? 0) > 0}
                    emptyHint={
                      vod?.status === 'done'
                        ? '이 영상에서 찾은 게임이 없습니다'
                        : '아직 게임이 없습니다. 분석을 시작하면 게임별로 풀영상이 만들어집니다.'
                    }
                    buildableCount={buildable}
                    onBuildFullVideos={() => vod && handleBuildFullVideos(vod, buildable)}
                    onToggle={() =>
                      setCollapsedVods((prev) => {
                        const next = new Set(prev)
                        if (!next.delete(vg.vodId)) next.add(vg.vodId)
                        return next
                      })
                    }
                    onAnalyze={(options) => vod && handleAnalyze(vod, options)}
                    onCancel={() => vod && handleCancel(vod)}
                    onRenameStreamer={(name) => vod && handleRenameStreamer(vod, name)}
                    onEditDate={(date) => vod && handleEditVideoDate(vod, date)}
                    onDeleteClips={() => handleDeleteAll(vg.vodId, vg.name, totals)}
                    onDeleteVod={() => handleRemoveVod(vg.vodId, vg.name, totals.clips)}
                  >
                    <ul className="flex flex-col gap-2">
                      {vg.games.map((g) => (
                        <GameRow
                          key={g.key}
                          game={g}
                          time={vodGameTime(g)}
                          matchText={matchLabel(g.match)}
                          menu={gameDelete.menuFor(g.key, g, [gameEdit.menuItem(g.key, g)])}
                          onRename={(title) => void gameEdit.saveTitle(g.key, title)}
                          due={cleanup[g.key]}
                          onOpen={() => {
                            rememberScroll()
                            nav.open(g.key)
                          }}
                          onPin={() =>
                            void setGamePinned(g.key, !g.pinned)
                              .then(reloadGames)
                              .catch((err: Error) => setActionError(err.message))
                          }
                        />
                      ))}
                    </ul>
                  </VodSection>
                )
              })}
          </section>
        ))}
      </div>

      {gameDelete.dialog}
      {gameEdit.dialog}
      {deleteRequest && (
        <DeleteConfirmDialog
          label={deleteRequest.label}
          deleteMode={deleteMode}
          onCancel={() => setDeleteRequest(null)}
          onConfirm={handleDeleteConfirm}
        />
      )}
    </div>
  )
}
