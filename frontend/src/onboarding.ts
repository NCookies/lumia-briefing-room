export type ResolutionKind = 'measured' | 'scaled' | 'unsupported_ratio'

export interface RecordingReport {
  root: string | null
  source: 'config' | 'auto' | null
  exists: boolean
  session: { name: string; width: number; height: number; codec: string | null } | null
  resolution: { kind: ResolutionKind; message: string; width: number; height: number } | null
}

export interface DiskReport {
  available: boolean
  path?: string
  freeGb?: number
  low?: boolean
  belowRecommended?: boolean
  message?: string | null
  recommendedGb: [number, number]
}

export interface FirstRunInfo {
  needed: boolean
  pendingItems: string[]
  answeredVersion: number
  currentVersion: number
  recording: RecordingReport
  ffmpegFound: boolean
  disk: DiskReport
}

export type RecordingState = 'ok' | 'no-root' | 'missing-folder' | 'no-session'

export function recordingState(report: RecordingReport): RecordingState {
  if (!report.root) return 'no-root'
  if (!report.exists) return 'missing-folder'
  if (!report.session) return 'no-session'
  return 'ok'
}

export const RECORDING_STATE_TEXT: Record<RecordingState, string> = {
  ok: '녹화 폴더를 찾았습니다.',
  'no-root': '스팀 녹화 폴더를 자동으로 찾지 못했습니다. 아래에서 직접 골라 주세요.',
  'missing-folder': '설정된 녹화 폴더를 찾을 수 없습니다. 아래에서 다시 골라 주세요.',
  'no-session':
    '폴더는 있지만 아직 녹화 기록이 없습니다. 스팀의 배경 녹화를 켜고 게임을 한 판 한 뒤 다시 확인하세요.',
}

export const RESOLUTION_TONE: Record<ResolutionKind, 'ok' | 'info' | 'warn'> = {
  measured: 'ok',
  scaled: 'info',
  unsupported_ratio: 'warn',
}

export const SOURCE_TEXT: Record<'config' | 'auto', string> = {
  config: '설정에서 지정한 폴더',
  auto: '스팀 설정에서 자동으로 찾은 폴더',
}

export function canOfferFirstBackfill(info: FirstRunInfo): boolean {
  return info.pendingItems.includes('setup') && info.ffmpegFound && recordingState(info.recording) === 'ok'
}

export interface CapSettings {
  autoCleanEnabled: boolean
  maxTotalGb: number | null
}

export function storageCapText(cap: CapSettings): string {
  if (!cap.autoCleanEnabled) {
    return '자동 정리가 꺼져 있어 아무것도 자동으로 지워지지 않습니다. 게임 하나에 2~5GB 가 저장됩니다.'
  }
  if (cap.maxTotalGb == null) {
    return '용량 한도가 없어 아무것도 자동으로 지워지지 않습니다. 게임 하나에 2~5GB 가 저장됩니다.'
  }
  return `최대 ${cap.maxTotalGb}GB까지 쓰고, 넘으면 오래된 것부터 자동으로 정리합니다.`
}

export function diskBelowCap(disk: DiskReport, cap: CapSettings): boolean {
  if (!disk.available || disk.freeGb === undefined || !cap.autoCleanEnabled || cap.maxTotalGb == null) return false
  return disk.freeGb < cap.maxTotalGb
}

export function diskBelowCapText(disk: DiskReport, cap: CapSettings): string {
  return `저장 폴더가 있는 드라이브의 여유 공간이 ${disk.freeGb}GB 라서 한도 ${cap.maxTotalGb}GB 를 다 쓰기 전에 가득 찰 수 있습니다.`
}

export function parseCapGb(text: string): number | null {
  const value = Number(text.trim())
  return text.trim() !== '' && Number.isFinite(value) && value > 0 ? value : null
}

export function resolutionLine(report: RecordingReport): { tone: 'info' | 'warn'; text: string } | null {
  const resolution = report.resolution
  if (!resolution || !report.session) return null
  const tone = RESOLUTION_TONE[resolution.kind]
  return tone === 'ok' ? null : { tone, text: resolution.message }
}

export function consentSummaryText(choices: Record<'update' | 'labels' | 'logs', boolean>, pending: string[]): string {
  const on = (['update', 'labels', 'logs'] as const).filter((k) => pending.includes(k) && choices[k]).length
  return on === 0 ? '선택 기능 (모두 꺼짐)' : `선택 기능 (${on}개 켜짐)`
}
