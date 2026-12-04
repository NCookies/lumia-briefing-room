import { useEffect, useState } from 'react'
import { useConfirm } from '../confirmContext'
import { LINK_COPIED_MESSAGE, expiryLabel, linkSizeLabel } from '../share'
import { deleteShareLink, getShareLinks, getShareStatus, type ShareLink, type ShareLinks } from '../shareApi'

export function ShareLinksPanel() {
  const ask = useConfirm()
  const [available, setAvailable] = useState(false)
  const [loaded, setLoaded] = useState<ShareLinks | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)

  useEffect(() => {
    getShareStatus()
      .then((status) => setAvailable(status.available))
      .catch(() => {})
  }, [])

  if (!available) return null

  const load = () => {
    setLoading(true)
    setError(null)
    getShareLinks()
      .then(setLoaded)
      .catch((e: Error) => setError(e.message))
      .finally(() => setLoading(false))
  }

  const copy = (link: ShareLink) => {
    void navigator.clipboard
      ?.writeText(link.pageUrl)
      .then(() => setNotice(LINK_COPIED_MESSAGE))
      .catch(() => {})
  }

  const remove = async (link: ShareLink) => {
    const answer = await ask({
      message: `이 링크를 지울까요?\n${link.pageUrl}\n\n지우면 링크가 바로 막히고 영상이 서버에서 지워집니다.`,
      confirmLabel: '삭제',
      danger: true,
    })
    if (!answer.ok) return
    setError(null)
    deleteShareLink(link.shareId)
      .then(() => setLoaded((prev) => (prev ? { ...prev, links: prev.links.filter((l) => l.shareId !== link.shareId) } : prev)))
      .catch((e: Error) => setError(e.message))
  }

  return (
    <section className="flex flex-col gap-2" data-testid="share-links">
      <h3 className="text-sm font-medium text-zinc-200">내가 공유한 링크</h3>
      <p className="text-xs text-zinc-500">클립 재생 화면의 '공유' 로 만든 링크입니다. 기간이 지나기 전에도 여기서 지울 수 있습니다.</p>
      <button
        type="button"
        className="w-fit rounded-md bg-zinc-700 px-3 py-1.5 text-sm transition hover:bg-zinc-600 disabled:opacity-40"
        disabled={loading}
        onClick={load}
      >
        내가 공유한 링크 보기
      </button>
      {error && <p className="text-xs text-rose-300">{error}</p>}
      {notice && (
        <p role="status" className="text-xs text-emerald-300">
          {notice}
        </p>
      )}
      {loaded?.source === 'local' && <p className="text-xs text-amber-300">서버에 연결하지 못해 이 PC 에 기억된 목록을 보여 줍니다</p>}
      {loaded && loaded.links.length === 0 && <p className="text-xs text-zinc-500">공유한 링크가 없습니다.</p>}
      {loaded && loaded.links.length > 0 && (
        <ul className="flex flex-col gap-1">
          {loaded.links.map((link) => (
            <li key={link.shareId} data-share={link.shareId} className="flex flex-wrap items-center gap-3 rounded-lg border border-zinc-700/60 bg-zinc-900/50 px-3 py-2 text-sm">
              <code className="select-all text-zinc-100">{link.pageUrl}</code>
              <button type="button" className="text-xs text-sky-300 hover:text-sky-200" onClick={() => copy(link)}>
                복사
              </button>
              <span className="text-xs text-zinc-400">{expiryLabel(link.expiresAt)}</span>
              <span className="text-xs text-zinc-400">{linkSizeLabel(link.sizeBytes)}</span>
              <button
                type="button"
                className="ml-auto rounded-md border border-rose-500/50 px-2 py-0.5 text-xs text-rose-300 transition hover:bg-rose-500/20"
                onClick={() => void remove(link)}
              >
                삭제
              </button>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
