import { useEffect, useState } from 'react'
import { useConfirm } from '../confirmContext'
import { acceptCleanupRule, getCleanupRule, type CleanupRule } from '../exportApi'
import { describeCleanup, ruleNoticeText } from '../retention'

interface Props {
  /** 화면 위 배너면 옵션으로 가는 버튼을 단다. */
  onOpenOptions?: () => void
  onAccepted?: () => void
}

/** 이전 버전에서 자동 정리를 켜 두었던 사용자에게 바뀐 규칙과 그 결과를 보이고 확인을 받는다(`GET/POST /api/cleanup/rule`). */
export function CleanupRuleNotice({ onOpenOptions, onAccepted }: Props) {
  const ask = useConfirm()
  const [rule, setRule] = useState<CleanupRule | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    getCleanupRule()
      .then(setRule)
      .catch(() => {})
  }, [])

  if (!rule?.pending) return null

  const accept = async () => {
    const confirmed = await ask({
      message: `새 규칙을 적용합니다. ${rule.preview ? describeCleanup(rule.preview) : ''}`,
      confirmLabel: '새 규칙 적용',
      danger: true,
    })
    if (!confirmed.ok) return
    try {
      setRule(await acceptCleanupRule())
      onAccepted?.()
    } catch (e) {
      setError((e as Error).message)
    }
  }

  return (
    <div
      className="flex flex-wrap items-center gap-3 border-b border-amber-900/60 bg-amber-950/40 px-6 py-2 text-sm text-amber-200"
      role="alert"
      data-testid="cleanup-rule-notice"
    >
      <span className="font-semibold text-amber-300">자동 정리 규칙이 바뀌었습니다</span>
      <span>{ruleNoticeText(rule)}</span>
      <span className="ml-auto flex gap-2">
        {onOpenOptions && (
          <button
            type="button"
            className="rounded-md border border-amber-600 px-3 py-0.5 text-xs transition hover:bg-amber-800/50"
            onClick={onOpenOptions}
          >
            옵션에서 한도 바꾸기
          </button>
        )}
        <button
          type="button"
          className="rounded-md bg-amber-700 px-3 py-0.5 text-xs text-white transition hover:bg-amber-600"
          onClick={() => void accept()}
        >
          새 규칙 적용
        </button>
      </span>
      {error && <span className="basis-full text-xs text-rose-300">{error}</span>}
    </div>
  )
}
