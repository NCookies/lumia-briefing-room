/** 분석 진행을 화면 두 곳(빈 목록의 큰 판·헤더 아래 얇은 띠)에 어떻게 보일지 정한다. 그리기는 GameList·ActivityBar. */
import type { ActivityTask } from './activity'
import { describeProgress, isBackfillActive, type BackfillStatus } from './backfill'

export const AUTO_REFRESH_HINT = '끝나면 목록이 자동으로 갱신됩니다'

export interface AnalysisPanelView {
  title: string
  label: string
  fraction?: number
  detail: string
  hint: string
}

export interface StripItem {
  key: string
  tag: string
  text: string
  fraction?: number
}

const TASK_TAGS: Record<string, string> = {
  watch: 'MATCH_ANALYSIS',
  reprocess: 'REANALYZE',
  'rebuild-full-video': 'FULL_VIDEO',
}

const clamp = (v: number) => Math.max(0, Math.min(1, v))

function backfillFraction(status: BackfillStatus): number {
  return clamp(Number.isFinite(status.fraction) ? (status.fraction as number) : 0)
}

export function analysisPanel(tasks: ActivityTask[], backfill: BackfillStatus): AnalysisPanelView | null {
  if (isBackfillActive(backfill.state)) {
    return {
      title: 'Analysis',
      label: 'PAST_RECORDINGS',
      fraction: backfillFraction(backfill),
      detail: describeProgress(backfill),
      hint: AUTO_REFRESH_HINT,
    }
  }
  const watch = tasks.find((t) => t.kind === 'watch')
  if (watch) return { title: 'Analysis', label: 'MATCH_ANALYSIS', detail: watch.label, hint: AUTO_REFRESH_HINT }
  return null
}

export function stripItems(tasks: ActivityTask[], backfill: BackfillStatus): StripItem[] {
  const items: StripItem[] = tasks.map((t) => ({ key: `task-${t.id}`, tag: TASK_TAGS[t.kind] ?? 'TASK', text: t.label }))
  if (isBackfillActive(backfill.state)) {
    items.push({ key: 'backfill', tag: 'PAST_RECORDINGS', text: '과거 녹화 분석 중', fraction: backfillFraction(backfill) })
  }
  return items
}
