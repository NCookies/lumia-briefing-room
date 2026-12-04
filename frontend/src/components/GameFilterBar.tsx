import { MATCH_KINDS, toggleKind, togglePinned, type GameFilter, type MatchKind } from '../gameFilter'

interface Props {
  filter: GameFilter
  counts: Record<MatchKind, number>
  pinnedCount: number
  onChange: (next: GameFilter) => void
}

const chip = (on: boolean) =>
  `rounded-md border px-2 py-1 text-xs transition disabled:opacity-40 ${
    on ? 'border-sky-400/80 bg-sky-500/20 text-sky-200' : 'border-zinc-600/70 text-zinc-200 hover:bg-zinc-700'
  }`

/** 도구 줄의 게임 필터: 종류(여럿 가능)와 고정한 게임만. 글자가 바뀌지 않는 칩이라 줄의 다른 버튼 자리가 밀리지 않는다. */
export function GameFilterBar({ filter, counts, pinnedCount, onChange }: Props) {
  return (
    <div role="group" aria-label="게임 필터" className="flex items-center gap-1">
      {MATCH_KINDS.map((k) => {
        const on = filter.kinds.includes(k.id)
        return (
          <button
            key={k.id}
            type="button"
            aria-pressed={on}
            disabled={!on && counts[k.id] === 0}
            title={`${k.label} 판만 봅니다(여러 종류를 함께 켤 수 있습니다)`}
            className={chip(on)}
            onClick={() => onChange(toggleKind(filter, k.id))}
          >
            {k.label}
          </button>
        )
      })}
      <button
        type="button"
        aria-pressed={filter.pinnedOnly}
        disabled={!filter.pinnedOnly && pinnedCount === 0}
        title="고정한 게임만 봅니다"
        className={chip(filter.pinnedOnly)}
        onClick={() => onChange(togglePinned(filter))}
      >
        고정만
      </button>
    </div>
  )
}
