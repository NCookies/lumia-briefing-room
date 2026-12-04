export type PortraitSlot = 'me' | 'teammate1' | 'teammate2'

export const PORTRAIT_SLOTS: PortraitSlot[] = ['me', 'teammate1', 'teammate2']

export const SLOT_LABELS: Record<PortraitSlot, string> = { me: '내 캐릭터', teammate1: '팀원 1', teammate2: '팀원 2' }

export type SlotChoice = { kind: 'keep' } | { kind: 'clear' } | { kind: 'frame'; t: number }

export type PortraitDraft = Record<PortraitSlot, SlotChoice>

/** 풀영상 앞부분에서 고를 수 있는 장면. `page` 가 null 이면 선택 화면으로 알아보지 못한 장면(추정)이다. */
export interface PortraitFrame {
  t: number
  page: 'route_select' | 'character_select' | null
}

export type PortraitSave = Partial<Record<PortraitSlot, { t: number } | null>>

interface PortraitGame {
  portraits: Record<string, string | null>
  portraitsSource?: string | null
  portraitsEditedAt?: string | null
}

const BASE = '/api/games'

export const emptyDraft = (): PortraitDraft => ({ me: { kind: 'keep' }, teammate1: { kind: 'keep' }, teammate2: { kind: 'keep' } })

export const setSlot = (draft: PortraitDraft, slot: PortraitSlot, choice: SlotChoice): PortraitDraft => ({ ...draft, [slot]: choice })

export const allFromFrame = (t: number): PortraitDraft =>
  Object.fromEntries(PORTRAIT_SLOTS.map((slot) => [slot, { kind: 'frame', t }])) as PortraitDraft

/** 바뀐 칸만 보낸다(`{t}` 는 그 장면에서 다시 자르기, null 은 비우기). 바뀐 것이 없으면 null. */
export function buildPortraitSave(draft: PortraitDraft): PortraitSave | null {
  const body: PortraitSave = {}
  for (const slot of PORTRAIT_SLOTS) {
    const choice = draft[slot]
    if (choice.kind === 'clear') body[slot] = null
    if (choice.kind === 'frame') body[slot] = { t: choice.t }
  }
  return Object.keys(body).length > 0 ? body : null
}

export const isPicked = (choice: SlotChoice, t: number) => choice.kind === 'frame' && choice.t === t

const versioned = (url: string, version?: string | null) => (version ? `${url}?v=${encodeURIComponent(version)}` : url)

/** 게임 폴더의 초상화. 고친 그림은 같은 파일 이름으로 다시 쓰이므로 고친 시각을 붙여 브라우저가 옛 그림을 쓰지 않게 한다. */
export const gamePortraitUrl = (key: string, name: string, version?: string | null) =>
  versioned(`${BASE}/${key}/asset/${name}`, version)

export const clipPortraitUrl = (clipId: string, slot: PortraitSlot, version?: string | null) =>
  versioned(`/api/clips/${clipId}/character-portrait/${slot}`, version)

export const frameImageUrl = (key: string, slot: PortraitSlot, t: number) =>
  `${BASE}/${key}/portrait-frames/${slot}?t=${t}`

/** 대화상자에서 칸이 저장 뒤 보일 그림: 고른 장면 → 그 장면 그림, 비움 → null, 그대로 → 지금 그림. */
export function slotPreview(key: string, game: PortraitGame, draft: PortraitDraft, slot: PortraitSlot): string | null {
  const choice = draft[slot]
  if (choice.kind === 'clear') return null
  if (choice.kind === 'frame') return frameImageUrl(key, slot, choice.t)
  const name = game.portraits[slot]
  return name ? gamePortraitUrl(key, name, game.portraitsEditedAt) : null
}

/** 게임 행의 초상화 칸: 그림이 하나라도 있거나 사용자가 고친 게임이면 세 칸을 자리대로(빈 칸은 null), 아니면 그리지 않는다. */
export function rowPortraits(key: string, game: PortraitGame): { slot: PortraitSlot; url: string | null }[] {
  const any = PORTRAIT_SLOTS.some((slot) => game.portraits[slot])
  if (!any && game.portraitsSource !== 'manual') return []
  return PORTRAIT_SLOTS.map((slot) => {
    const name = game.portraits[slot]
    return { slot, url: name ? gamePortraitUrl(key, name, game.portraitsEditedAt) : null }
  })
}

const clock = (t: number) => {
  const s = Math.max(0, Math.floor(t))
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`
}

export function frameLabel(frame: PortraitFrame): string {
  const page = frame.page === 'route_select' ? '루트 선택' : frame.page === 'character_select' ? '캐릭터 선택' : null
  return page ? `${page} · ${clock(frame.t)}` : clock(frame.t)
}

export const framesAreGuesses = (frames: PortraitFrame[]) => frames.length > 0 && frames.every((f) => f.page === null)
