import { formatDayLabel } from '../gameDays'
import { formatBytes } from '../retention'

interface Props {
  day: string | null
  gameCount: number
  clipCount: number
  clipBytes: number
  bytesLabel?: string
  videoCount?: number
  collapsed?: boolean
  onToggle?: () => void
}

export function GameDayHeader({
  day,
  gameCount,
  clipCount,
  clipBytes,
  bytesLabel = '',
  videoCount,
  collapsed = false,
  onToggle,
}: Props) {
  const foldable = onToggle !== undefined
  return (
    <div
      className={`lb-dayh sticky top-0 z-10 -mx-6 flex items-center gap-3 px-6 py-2.5 ${
        foldable ? 'cursor-pointer select-none' : ''
      }`}
      {...(foldable
        ? {
            role: 'button',
            tabIndex: 0,
            'aria-expanded': !collapsed,
            onClick: onToggle,
            onKeyDown: (e: React.KeyboardEvent) => {
              if (e.key === 'Enter' || e.key === ' ') {
                e.preventDefault()
                onToggle()
              }
            },
          }
        : {})}
    >
      {foldable && (
        <span aria-hidden className="w-3 text-xs text-zinc-400">
          {collapsed ? '▶' : '▼'}
        </span>
      )}
      <span aria-hidden className="h-[18px] w-[3px] bg-sky-500" />
      <h2 className="text-base font-bold text-zinc-100">{formatDayLabel(day)}</h2>
      <span aria-hidden className="h-px flex-1 bg-zinc-700/70" />
      <span className="text-[13px] text-zinc-400">
        {videoCount !== undefined && `영상 ${videoCount}개 · `}게임 {gameCount}개 · 클립 {clipCount}개 · {bytesLabel}{formatBytes(clipBytes)}
      </span>
    </div>
  )
}
