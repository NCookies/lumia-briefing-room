import { useEffect, useRef, useState } from 'react'
import { MARKER_LABEL, candidateTitle, dragRange, effectiveRange, formatClock, isDismissed, isSaved, type Candidate, type DragKind, type Marker } from '../games'
import { rowState } from '../archive'
import { BookmarkFilledIcon } from './ViewerIcons'
import { barPct, candidateAtTime, panView, rangeModified, tickStep, timeFromBar, type View } from '../playerBar'

const MARKER_COLOR: Record<string, string> = {
  kill: 'bg-emerald-400',
  assist: 'bg-sky-300',
  death: 'bg-rose-500',
  teammate_death: 'bg-orange-400',
}

const MIN_BADGE_WIDTH_PCT = 0.8

const isArchived = (c: Candidate) => rowState(isSaved(c), c.user.archived === true, false).bookmark === 'archived'

interface HandleDrag {
  kind: DragKind
  id: string
  originTime: number
  base: [number, number]
  live: [number, number]
}

interface Props {
  duration: number
  view: View
  time: number
  cands: Candidate[]
  selectedId: string | null
  markers: Marker[]
  overrides: Record<string, [number, number]>
  onSeek: (t: number) => void
  /** 마우스 휠로 배율을 바꾼다: 위로 굴리면 확대, 아래로 굴리면 축소. `center` 는 포인터가 가리키는 시각. */
  onWheelZoom?: (direction: 'in' | 'out', center: number) => void
  onSelect: (id: string) => void
  onRangeCommit: (id: string, next: [number, number], prev: [number, number]) => void
}

export function ViewerBar({ duration, view, time, cands, selectedId, markers, overrides, onSeek, onWheelZoom, onSelect, onRangeCommit }: Props) {
  const bar = useRef<HTMLDivElement>(null)
  const [scrubbing, setScrubbing] = useState(false)
  const [drag, setDrag] = useState<HandleDrag | null>(null)
  const [hover, setHover] = useState<number | null>(null)

  const pointerTime = (clientX: number) => {
    const rect = bar.current?.getBoundingClientRect()
    return rect ? timeFromBar(clientX, rect.left, rect.width, view) : 0
  }

  const rangeOf = (c: Candidate): [number, number] =>
    drag && drag.id === c.id ? drag.live : (overrides[c.id] ?? effectiveRange(c, duration))

  useEffect(() => {
    const el = bar.current
    if (!el || !onWheelZoom) return
    const onWheel = (e: WheelEvent) => {
      if (e.deltaY === 0) return
      e.preventDefault()
      onWheelZoom(e.deltaY < 0 ? 'in' : 'out', pointerTime(e.clientX))
    }
    el.addEventListener('wheel', onWheel, { passive: false })
    return () => el.removeEventListener('wheel', onWheel)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [onWheelZoom, view, duration])

  useEffect(() => {
    if (!scrubbing) return
    const move = (e: PointerEvent) => onSeek(pointerTime(e.clientX))
    const up = () => setScrubbing(false)
    window.addEventListener('pointermove', move)
    window.addEventListener('pointerup', up)
    return () => {
      window.removeEventListener('pointermove', move)
      window.removeEventListener('pointerup', up)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [scrubbing, view, duration])

  useEffect(() => {
    if (!drag) return
    const move = (e: PointerEvent) => {
      const delta = pointerTime(e.clientX) - drag.originTime
      setDrag({ ...drag, live: dragRange(drag.kind, drag.base, delta, duration) })
    }
    const up = () => {
      const { id, live, base } = drag
      setDrag(null)
      if (live[0] !== base[0] || live[1] !== base[1]) onRangeCommit(id, live, base)
    }
    window.addEventListener('pointermove', move)
    window.addEventListener('pointerup', up)
    return () => {
      window.removeEventListener('pointermove', move)
      window.removeEventListener('pointerup', up)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [drag, view, duration])

  const press = (e: React.PointerEvent) => {
    if (e.button !== 0 || duration <= 0) return
    const t = pointerTime(e.clientX)
    onSeek(t)
    const hit = candidateAtTime(cands, t, duration)
    if (hit) onSelect(hit.id)
    setScrubbing(true)
  }

  const startHandle = (e: React.PointerEvent, kind: DragKind, c: Candidate) => {
    e.stopPropagation()
    e.preventDefault()
    const base = rangeOf(c)
    setDrag({ kind, id: c.id, originTime: pointerTime(e.clientX), base, live: base })
  }

  const step = tickStep(view[1] - view[0])
  const ticks: number[] = []
  for (let t = Math.ceil(view[0] / step) * step; t <= view[1]; t += step) ticks.push(t)

  const hovered = hover === null ? null : candidateAtTime(cands, hover, duration)
  const hoveredArchived = !!hovered && isArchived(hovered)
  const pinVisible = time >= view[0] && time <= view[1]

  return (
    <div
      ref={bar}
      data-testid="viewer-bar"
      className="relative h-16 touch-none cursor-pointer select-none"
      onPointerDown={press}
      onPointerMove={(e) => setHover(pointerTime(e.clientX))}
      onPointerLeave={() => setHover(null)}
    >
      {ticks.map((t) => (
        <span
          key={t}
          className="pointer-events-none absolute top-0 -translate-x-1/2 text-[10px] leading-4 text-zinc-500"
          style={{ left: `${barPct(t, view)}%` }}
        >
          {formatClock(t)}
        </span>
      ))}
      <div className="absolute inset-x-0 top-5 h-8">
        <div className="absolute inset-x-0 top-3 h-2 rounded-md bg-sky-600" />
        {cands.map((c) => {
          const [s, e] = rangeOf(c)
          if (e < view[0] || s > view[1]) return null
          const active = selectedId === c.id
          const dismissed = isDismissed(c)
          const modified = rangeModified({ ...c, user: { ...c.user, start: s, end: e } }, duration)
          const archived = !dismissed && isArchived(c)
          const left = barPct(s, view)
          const width = Math.max(0.3, barPct(e, view) - left)
          return (
            <div
              key={c.id}
              data-testid={`bar-cand-${c.id}`}
              data-archived={archived || undefined}
              className={`absolute inset-y-0 border-x-2 border-dashed ${
                dismissed
                  ? 'border-zinc-400 bg-zinc-500/30'
                  : modified
                    ? 'border-orange-400 bg-orange-500/60'
                    : archived
                      ? 'border-emerald-300 bg-emerald-400/60'
                      : 'border-yellow-300 bg-yellow-300/30'
              } ${active ? 'border-y border-y-white' : ''}`}
              style={{ left: `${left}%`, width: `${width}%` }}
            >
              {archived && width >= MIN_BADGE_WIDTH_PCT && (
                <span className="pointer-events-none absolute inset-0 flex items-center justify-center text-emerald-50 drop-shadow">
                  <BookmarkFilledIcon size={12} />
                </span>
              )}
              {active && s >= view[0] && (
                <span
                  data-testid="handle-start"
                  className="absolute -top-1 -bottom-1 -left-2 w-2 cursor-ew-resize"
                  onPointerDown={(ev) => startHandle(ev, 'start', c)}
                >
                  <span className="absolute inset-y-0 right-0 w-0.5 bg-white" />
                </span>
              )}
              {active && e <= view[1] && (
                <span
                  data-testid="handle-end"
                  className="absolute -top-1 -bottom-1 -right-2 w-2 cursor-ew-resize"
                  onPointerDown={(ev) => startHandle(ev, 'end', c)}
                >
                  <span className="absolute inset-y-0 left-0 w-0.5 bg-white" />
                </span>
              )}
            </div>
          )
        })}
      </div>
      {markers.map((m, i) =>
        m.t < view[0] || m.t > view[1] ? null : (
          <span
            key={`${m.kind}-${i}`}
            className={`pointer-events-none absolute bottom-0 h-2 w-1 -translate-x-1/2 rounded-b ${MARKER_COLOR[m.kind] ?? 'bg-zinc-300'}`}
            style={{ left: `${barPct(m.t, view)}%` }}
            title={`${MARKER_LABEL[m.kind]} ${formatClock(m.t)}`}
          />
        ),
      )}
      {pinVisible && (
        <span
          data-testid="viewer-pin"
          className="pointer-events-none absolute inset-y-0 z-10 w-0.5 -translate-x-1/2 bg-white"
          style={{ left: `${barPct(time, view)}%` }}
        >
          <span className="absolute -top-0.5 left-1/2 h-3 w-3 -translate-x-1/2 rounded-full bg-white shadow" />
        </span>
      )}
      {hover !== null && !drag && (
        <span
          className="pointer-events-none absolute -top-8 z-20 -translate-x-1/2 whitespace-nowrap rounded-md bg-black/85 px-2 py-0.5 text-xs text-zinc-100"
          style={{ left: `${barPct(hover, view)}%` }}
        >
          {formatClock(hover)}
          {hovered && ` · ${candidateTitle(hovered)}`}
          {hoveredArchived && ' · 보관됨'}
        </span>
      )}
    </div>
  )
}

/** 확대했을 때 보이는 범위를 좌우로 옮기는 스크롤 띠. 전체 보기일 때는 그리지 않는다. */
export function ViewerScroll({ duration, view, onPan }: { duration: number; view: View; onPan: (next: View) => void }) {
  const strip = useRef<HTMLDivElement>(null)
  const [grab, setGrab] = useState<{ originX: number; originView: View } | null>(null)

  useEffect(() => {
    if (!grab) return
    const move = (e: PointerEvent) => {
      const width = strip.current?.getBoundingClientRect().width ?? 0
      if (width > 0) onPan(panView(grab.originView, ((e.clientX - grab.originX) / width) * duration, duration))
    }
    const up = () => setGrab(null)
    window.addEventListener('pointermove', move)
    window.addEventListener('pointerup', up)
    return () => {
      window.removeEventListener('pointermove', move)
      window.removeEventListener('pointerup', up)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [grab, duration])

  const span = view[1] - view[0]
  if (duration <= 0 || span >= duration) return null

  const jumpTo = (e: React.PointerEvent) => {
    const rect = strip.current?.getBoundingClientRect()
    if (!rect || rect.width <= 0) return
    const center = ((e.clientX - rect.left) / rect.width) * duration
    onPan(panView(view, center - span / 2 - view[0], duration))
  }

  return (
    <div
      ref={strip}
      data-testid="viewer-scroll"
      className="relative h-3 cursor-pointer touch-none rounded-md bg-zinc-700"
      onPointerDown={jumpTo}
      onWheel={(e) => onPan(panView(view, (e.deltaY / 100) * (span / 5), duration))}
    >
      <div
        data-testid="viewer-scroll-thumb"
        className="absolute inset-y-0 cursor-grab rounded-md bg-zinc-400 transition hover:bg-zinc-300"
        style={{ left: `${(view[0] / duration) * 100}%`, width: `${(span / duration) * 100}%` }}
        onPointerDown={(e) => {
          e.stopPropagation()
          e.preventDefault()
          setGrab({ originX: e.clientX, originView: view })
        }}
      />
    </div>
  )
}
