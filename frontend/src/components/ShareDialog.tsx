import { useEffect, useRef, useState } from 'react'
import { LINK_COPIED_MESSAGE, clipLength, stageLabel, tooLongMessage } from '../share'
import { getShareJob, startShare, type ShareJob, type ShareLink } from '../shareApi'

interface Props {
  clipId: string
  durationSec: number
  lifetimes: number[]
  maxDurationSec: number
  onClose: () => void
  onShared: (link: ShareLink) => void
}

const POLL_MS = 500

export function ShareDialog({ clipId, durationSec, lifetimes, maxDurationSec, onClose, onShared }: Props) {
  const [lifetime, setLifetime] = useState(lifetimes[0] ?? 30)
  const [jobId, setJobId] = useState<string | null>(null)
  const [job, setJob] = useState<ShareJob | null>(null)
  const [starting, setStarting] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [copied, setCopied] = useState(false)
  const sharedRef = useRef(onShared)
  useEffect(() => {
    sharedRef.current = onShared
  })
  const tooLong = tooLongMessage(durationSec, maxDurationSec)

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])

  useEffect(() => {
    if (!jobId) return
    let cancelled = false
    const timer = window.setInterval(() => {
      getShareJob(jobId)
        .then((next) => {
          if (cancelled) return
          setJob(next)
          if (next.state !== 'running') {
            window.clearInterval(timer)
            if (next.state === 'done' && next.link) sharedRef.current(next.link)
          }
        })
        .catch((e: Error) => {
          if (cancelled) return
          window.clearInterval(timer)
          setJob({ jobId, clipId, state: 'failed', stage: 'upload', progress: 0, message: e.message, link: null })
        })
    }, POLL_MS)
    return () => {
      cancelled = true
      window.clearInterval(timer)
    }
  }, [jobId, clipId])

  const start = () => {
    setStarting(true)
    setError(null)
    startShare(clipId, lifetime)
      .then((id) => {
        setJob(null)
        setJobId(id)
      })
      .catch((e: Error) => setError(e.message))
      .finally(() => setStarting(false))
  }

  const retry = () => {
    setJobId(null)
    setJob(null)
    setError(null)
  }

  const copy = (url: string) => {
    void navigator.clipboard
      ?.writeText(url)
      .then(() => setCopied(true))
      .catch(() => {})
  }

  const running = jobId !== null && (!job || job.state === 'running')
  const failed = job?.state === 'failed'
  const done = job?.state === 'done' && job.link
  const percent = Math.round((job?.progress ?? 0) * 100)

  return (
    <div className="fixed inset-0 z-[95] flex items-center justify-center bg-black/70 p-4" onClick={onClose}>
      <div
        role="dialog"
        aria-modal="true"
        aria-label="클립 공유"
        className="flex max-h-[90vh] w-full max-w-lg flex-col gap-4 overflow-y-auto rounded-xl border border-zinc-600/70 bg-zinc-800 p-5 text-zinc-100 shadow-xl"
        onClick={(e) => e.stopPropagation()}
      >
        <h2 className="text-base font-semibold">클립 공유 링크 만들기</h2>

        {done ? (
          <div className="flex flex-col gap-3">
            <p className="text-sm text-emerald-300">공유 링크를 만들었습니다. 디스코드에 붙여 넣으면 바로 재생됩니다.</p>
            <div className="flex items-center gap-2">
              <input
                readOnly
                aria-label="공유 링크"
                value={job.link?.pageUrl ?? ''}
                className="min-w-0 flex-1 select-all rounded-md border border-zinc-600/70 bg-zinc-900 px-2 py-1 text-sm text-zinc-100"
                onFocus={(e) => e.currentTarget.select()}
              />
              <button
                type="button"
                className="rounded-md bg-sky-600 px-3 py-1.5 text-sm transition hover:bg-sky-500"
                onClick={() => copy(job.link?.pageUrl ?? '')}
              >
                링크 복사
              </button>
            </div>
            {copied && (
              <p role="status" className="text-xs text-emerald-300">
                {LINK_COPIED_MESSAGE}
              </p>
            )}
            <div className="flex justify-end">
              <button type="button" className="rounded-md px-4 py-1.5 text-sm text-zinc-300 transition hover:bg-zinc-700" onClick={onClose}>
                닫기
              </button>
            </div>
          </div>
        ) : running ? (
          <div className="flex flex-col gap-3">
            <p className="text-sm" role="status">
              {job ? stageLabel(job) : '공유용 영상 만드는 중… 0%'}
            </p>
            <div className="h-2 w-full overflow-hidden rounded-full bg-zinc-700" role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={percent}>
              <div className="h-full bg-sky-500 transition-[width]" style={{ width: `${percent}%` }} />
            </div>
            <p className="text-xs text-zinc-500">창을 닫아도 올리기는 계속됩니다. 끝난 뒤 이 클립을 다시 열면 '링크 복사' 버튼이 보이고, 옵션 → 정보·진단의 '내가 공유한 링크'에도 나옵니다.</p>
            <div className="flex justify-end">
              <button type="button" className="rounded-md px-4 py-1.5 text-sm text-zinc-300 transition hover:bg-zinc-700" onClick={onClose}>
                닫기
              </button>
            </div>
          </div>
        ) : failed ? (
          <div className="flex flex-col gap-3">
            <p className="rounded-lg border border-rose-500/50 bg-rose-500/10 p-3 text-sm text-rose-200">{job.message || '공유하지 못했습니다'}</p>
            <div className="flex justify-end gap-2">
              <button type="button" className="rounded-md px-4 py-1.5 text-sm text-zinc-300 transition hover:bg-zinc-700" onClick={onClose}>
                닫기
              </button>
              <button type="button" className="rounded-md bg-sky-600 px-4 py-1.5 text-sm transition hover:bg-sky-500" onClick={retry}>
                다시 시도
              </button>
            </div>
          </div>
        ) : (
          <>
            <section className="flex flex-col gap-1 text-sm">
              <h3 className="font-medium text-zinc-200">올라가는 것</h3>
              <p className="text-zinc-300">
                이 클립의 영상(1080p 이하 H.264 로 다시 인코딩, 길이 {clipLength(durationSec)})과 영상의 한 장면(링크 미리보기 그림)
              </p>
            </section>
            <section className="flex flex-col gap-1 text-sm">
              <h3 className="font-medium text-zinc-200">올라가지 않는 것</h3>
              <p className="text-zinc-300">클립 제목·메모·게임 정보·닉네임 설정·파일 경로</p>
            </section>
            <ul className="flex flex-col gap-1 rounded-lg border border-amber-500/60 bg-amber-500/10 p-3 text-sm font-medium text-amber-200">
              <li>영상 속 다른 플레이어의 닉네임 등 화면에 보이는 것은 그대로 보입니다.</li>
              <li>링크를 아는 누구나 볼 수 있습니다.</li>
            </ul>
            <fieldset className="flex flex-col gap-1 text-sm">
              <legend className="mb-1 font-medium text-zinc-200">보관 기간</legend>
              <div className="flex gap-4">
                {lifetimes.map((days) => (
                  <label key={days} className="flex items-center gap-1.5">
                    <input type="radio" name="share-lifetime" checked={lifetime === days} onChange={() => setLifetime(days)} />
                    {days}일
                  </label>
                ))}
              </div>
              <p className="text-xs text-zinc-400">
                기간이 지나면 링크가 막히고 영상이 지워집니다. 그 전에도 '내가 공유한 링크'에서 지울 수 있습니다.
              </p>
            </fieldset>
            {tooLong && <p className="text-sm text-rose-300">{tooLong}</p>}
            {error && <p className="text-sm text-rose-300">{error}</p>}
            <div className="flex justify-end gap-2">
              <button type="button" className="rounded-md px-4 py-1.5 text-sm text-zinc-300 transition hover:bg-zinc-700" onClick={onClose}>
                취소
              </button>
              <button
                type="button"
                className="rounded-md bg-sky-600 px-4 py-1.5 text-sm transition hover:bg-sky-500 disabled:opacity-40"
                disabled={tooLong !== null || starting}
                onClick={start}
              >
                올리기
              </button>
            </div>
          </>
        )}
      </div>
    </div>
  )
}
