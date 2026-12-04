import type { ReactNode } from 'react'

interface Props {
  tag: string
  title: string
  children?: ReactNode
  testId?: string
}

/** 목록이 비었을 때의 안내 판. 진행 판(`LoadPanel`)과 같은 틀을 쓴다. */
export function EmptyPanel({ tag, title, children, testId }: Props) {
  return (
    <div className="flex min-h-[50vh] items-center justify-center px-4" data-testid={testId}>
      <div className="lb-empty lb-ticks flex w-full max-w-xl flex-col items-center gap-3 px-8 py-8 text-center">
        <div className="hd">
          <i />
          <b>{tag}</b>
          <i />
        </div>
        <p className="text-base font-semibold text-zinc-100">{title}</p>
        {children}
      </div>
    </div>
  )
}
