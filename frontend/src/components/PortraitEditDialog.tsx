import { useEffect, useState } from 'react'
import { getPortraitFrames } from '../gamesApi'
import {
  allFromFrame,
  buildPortraitSave,
  emptyDraft,
  frameImageUrl,
  frameLabel,
  framesAreGuesses,
  isPicked,
  PORTRAIT_SLOTS,
  setSlot,
  SLOT_LABELS,
  slotPreview,
  type PortraitDraft,
  type PortraitFrame,
  type PortraitSave,
} from '../portraitEdit'

export interface PortraitEditable {
  portraits: Record<string, string | null>
  portraitsSource?: string | null
  portraitsEditedAt?: string | null
  hasFullVideo: boolean
}

interface Props {
  gameKey: string
  game: PortraitEditable
  onSave: (body: PortraitSave) => void
  onCancel: () => void
}

const CARD = 'aspect-[157/77] w-full overflow-hidden rounded-md border'
const SMALL_BUTTON = 'rounded-md px-2 py-0.5 text-xs transition'

/** `초상화 고치기`: 틀린 초상화를 풀영상 선택 화면의 다른 장면에서 다시 고르거나 "이 캐릭터 아님"으로 비운다. 저장하면 잠긴다. */
export function PortraitEditDialog({ gameKey, game, onSave, onCancel }: Props) {
  const [draft, setDraft] = useState<PortraitDraft>(emptyDraft)
  const [frames, setFrames] = useState<PortraitFrame[] | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (!game.hasFullVideo) return
    let alive = true
    getPortraitFrames(gameKey)
      .then((list) => alive && setFrames(list))
      .catch((e: Error) => alive && setError(e.message))
    return () => {
      alive = false
    }
  }, [gameKey, game.hasFullVideo])

  const body = buildPortraitSave(draft)

  return (
    <div className="fixed inset-0 z-[100] flex items-center justify-center bg-black/70 p-4" onClick={onCancel}>
      <div
        role="dialog"
        aria-modal="true"
        aria-label="초상화 고치기"
        className="flex max-h-[90vh] w-full max-w-2xl flex-col gap-4 overflow-y-auto rounded-xl border border-zinc-600/70 bg-zinc-800 p-5 text-zinc-100 shadow-xl"
        onClick={(e) => e.stopPropagation()}
        onKeyDown={(e) => e.key === 'Escape' && onCancel()}
      >
        <h2 className="text-base font-medium">초상화 고치기</h2>
        <div className="grid grid-cols-3 gap-3">
          {PORTRAIT_SLOTS.map((slot) => {
            const url = slotPreview(gameKey, game, draft, slot)
            const changed = draft[slot].kind !== 'keep'
            return (
              <div key={slot} className="flex flex-col gap-1.5" data-slot={slot}>
                <div className="text-xs text-zinc-400">{SLOT_LABELS[slot]}</div>
                <div className={`${CARD} ${changed ? 'border-sky-400' : 'border-zinc-600'} bg-zinc-900`}>
                  {url ? (
                    <img src={url} alt={SLOT_LABELS[slot]} className="h-full w-full object-cover" />
                  ) : (
                    <div className="flex h-full items-center justify-center text-xs text-zinc-500">비어 있음</div>
                  )}
                </div>
                <div className="flex gap-1">
                  <button
                    type="button"
                    className={`${SMALL_BUTTON} bg-zinc-700 hover:bg-zinc-600`}
                    disabled={draft[slot].kind === 'clear'}
                    onClick={() => setDraft((d) => setSlot(d, slot, { kind: 'clear' }))}
                  >
                    이 캐릭터 아님
                  </button>
                  {changed && (
                    <button
                      type="button"
                      className={`${SMALL_BUTTON} text-zinc-300 hover:bg-zinc-700`}
                      onClick={() => setDraft((d) => setSlot(d, slot, { kind: 'keep' }))}
                    >
                      되돌리기
                    </button>
                  )}
                </div>
              </div>
            )
          })}
        </div>

        <section className="flex flex-col gap-2">
          <h3 className="text-sm font-medium">풀영상에서 다른 장면 고르기</h3>
          {!game.hasFullVideo ? (
            <p className="text-xs leading-relaxed text-zinc-400">풀영상이 없어 다른 장면에서 다시 고를 수 없습니다. 틀린 초상화를 비우는 것만 할 수 있습니다.</p>
          ) : error ? (
            <p className="text-sm text-rose-300">{error}</p>
          ) : frames === null ? (
            <p className="text-xs text-zinc-400">풀영상 앞부분에서 캐릭터·루트 선택 화면을 찾는 중…</p>
          ) : frames.length === 0 ? (
            <p className="text-xs text-zinc-400">풀영상 앞부분에서 고를 장면을 찾지 못했습니다.</p>
          ) : (
            <>
              <p className="text-xs leading-relaxed text-zinc-400">
                {framesAreGuesses(frames)
                  ? '선택 화면을 알아보지 못해 풀영상 앞부분 장면을 그대로 보여 줍니다. 초상화 카드가 보이는 장면을 고르세요.'
                  : '그림을 누르면 그 칸만, 오른쪽 버튼은 그 장면의 세 칸을 모두 바꿉니다.'}
              </p>
              <ul className="flex flex-col gap-2" data-testid="portrait-frames">
                {frames.map((frame) => (
                  <li key={frame.t} className="flex items-center gap-2">
                    <span className="w-28 shrink-0 font-hud text-xs text-zinc-300">{frameLabel(frame)}</span>
                    <div className="grid flex-1 grid-cols-3 gap-2">
                      {PORTRAIT_SLOTS.map((slot) => (
                        <button
                          key={slot}
                          type="button"
                          title={`${SLOT_LABELS[slot]}을 이 그림으로`}
                          className={`${CARD} ${isPicked(draft[slot], frame.t) ? 'border-sky-400 ring-2 ring-sky-400/60' : 'border-zinc-700 hover:border-zinc-500'}`}
                          onClick={() => setDraft((d) => setSlot(d, slot, { kind: 'frame', t: frame.t }))}
                        >
                          <img src={frameImageUrl(gameKey, slot, frame.t)} alt="" loading="lazy" className="h-full w-full object-cover" />
                        </button>
                      ))}
                    </div>
                    <button
                      type="button"
                      className={`${SMALL_BUTTON} shrink-0 bg-zinc-700 hover:bg-zinc-600`}
                      onClick={() => setDraft(allFromFrame(frame.t))}
                    >
                      세 칸 모두
                    </button>
                  </li>
                ))}
              </ul>
            </>
          )}
        </section>

        <p className="text-xs leading-relaxed text-zinc-400">
          저장하면 고친 초상화로 고정됩니다. 다시 분석하거나 초상화를 다시 잘라도 바뀌지 않고, 이 게임의 클립에도 같은 초상화가 보입니다.
        </p>
        <div className="flex items-center justify-end gap-2">
          <button type="button" className="rounded-md px-4 py-1.5 text-sm text-zinc-300 transition hover:bg-zinc-700" onClick={onCancel}>
            취소
          </button>
          <button
            type="button"
            className="rounded-md bg-sky-600 px-4 py-1.5 text-sm transition hover:bg-sky-500 disabled:opacity-40"
            disabled={body === null}
            onClick={() => body && onSave(body)}
          >
            저장
          </button>
        </div>
      </div>
    </div>
  )
}
