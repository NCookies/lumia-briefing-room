export type ClipTag =
  | 'kill'
  | 'assist'
  | 'death'
  | 'teammate_death'
  | 'team_wipe'
  | 'no_result'

export type UserLabel = 'pvp' | 'pve' | null

export interface MatchResult {
  matchType: 'rank' | 'normal' | 'rumble_out' | 'unknown'
  matchLabel: string
  placement: number | null
  total: number | null
  outcome: string | null
  nickname: string | null
  imagePath?: string | null
  tk?: number | null
  kills?: number | null
  deaths?: number | null
  assists?: number | null
}

export interface GameRecord {
  id: string
  sessionDir?: string | null
  matchStartUtc: string
  gameMode?: string | null
  matchResult: MatchResult
}

export interface Clip {
  id: string
  title: string
  source?: 'steam' | 'vod'
  sessionDir?: string
  sessionStartUtc?: string
  matchStartUtc?: string
  vodId?: string
  vodFile?: string
  streamer?: string | null
  vodGameIndex?: number
  gameStartOffsetSec?: number
  gameEndOffsetSec?: number
  gameMode: string
  sourceWidth: number
  sourceHeight: number
  segmentStart?: number
  segmentEnd?: number
  videoOffsetSec: number
  durationSec: number
  thumbnailPath: string | null
  sourceIncomplete: boolean
  audioStatus?: 'full' | 'partial' | 'none'
  combatStartOffsetSec: number
  combatEndOffsetSec: number
  prerollSource: string
  tags: ClipTag[]
  killDelta: number
  assistDelta: number
  died: boolean
  pvpScore: number | null
  pvpSignals: string[]
  teamWipe: string | null
  enemyRingMean: number | null
  ultimateDelta: number | null
  region: string | null
  userLabel: UserLabel
  labelNote?: string | null
  memo?: string | null
  labelSource?: 'user' | 'migrated' | null
  labelConflict?: boolean
  gameDay: number | null
  dayNight: 'day' | 'night' | null
  cobaltPhase: number | null
  phaseIndex: number | null
  reviveCost: 'free' | 'credit' | null
  myCharacter: string | null
  teamCharacters: string[]
  myCharacterPortraitPath?: string | null
  teammatePortraitPaths?: (string | null)[]
  portraitsEditedAt?: string | null
  matchResultSource?: 'manual' | null
  pinned: boolean
  matchKills: number | null
  matchAssists: number | null
  matchTeamKills: number | null
  detectorConfidence: number
  sizeBytes?: number
  trimmed?: boolean
  splitFrom?: string
  originalDurationSec?: number
  matchResult?: MatchResult | null
}
