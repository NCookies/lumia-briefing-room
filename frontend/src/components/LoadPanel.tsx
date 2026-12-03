import { useEffect, useLayoutEffect, useRef, useState, type CSSProperties } from 'react'
import { PANEL_TICKS, panelCursor, panelPercent, panelTicks, panelTyped } from '../loadPanel'

interface Props {
  title: string
  label: string
  /** 실제 진행률(0~1). 없으면 진행률을 모르는 불러오기라 막대만 오간다. */
  fraction?: number
  detail?: string
  right?: string
  state?: 'run' | 'done' | 'fail'
  width?: number | '100%'
  testId?: string
}

const reducedMotion = () => typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches

function framePaths(w: number, h: number): { line: string; accent: string }[] {
  return [[1, 1], [-1, 1], [1, -1], [-1, -1]].map(([sx, sy]) => {
    const X = (v: number) => (sx > 0 ? v : w - v)
    const Y = (v: number) => (sy > 0 ? v : h - v)
    return {
      line: `M${X(14)} ${Y(0)}H${X(w * 0.5 - 70)}`,
      accent: `M${X(0)} ${Y(10)}L${X(9)} ${Y(0)}H${X(16)}`,
    }
  })
}

/** 시작 화면과 같은 모양의 작은 진행 판. 진행률은 실제 값만 받는다(꾸며 낸 대기 없음). */
export function LoadPanel({ title, label, fraction, detail, right, state = 'run', width, testId }: Props) {
  const panelRef = useRef<HTMLDivElement>(null)
  const labRef = useRef<HTMLSpanElement>(null)
  const curRef = useRef<HTMLElement>(null)
  const [size, setSize] = useState({ w: 0, h: 0 })
  const text = label.toUpperCase()

  useLayoutEffect(() => {
    const el = panelRef.current
    if (!el) return
    const measure = () => setSize({ w: el.offsetWidth, h: el.offsetHeight })
    measure()
    const observer = new ResizeObserver(measure)
    observer.observe(el)
    return () => observer.disconnect()
  }, [])

  const stateRef = useRef(state)
  useEffect(() => {
    stateRef.current = state
  }, [state])
  useEffect(() => {
    const lab = labRef.current
    const cur = curRef.current
    if (!lab || !cur) return
    const reduced = reducedMotion()
    const start = performance.now()
    const labW = lab.getBoundingClientRect().width
    let raf = 0
    const tick = (now: number) => {
      const k = panelTyped(now - start, text.length, reduced)
      lab.style.setProperty('--w', `${labW * k}px`)
      cur.style.left = `${18 + (k < 1 ? -4 : labW + 4)}px`
      cur.style.opacity = panelCursor(k, reduced ? 0 : now, stateRef.current) === 'hidden' ? '0' : '1'
      raf = requestAnimationFrame(tick)
    }
    tick(start)
    return () => cancelAnimationFrame(raf)
  }, [text])

  const known = fraction !== undefined
  const value = state === 'done' ? 1 : (fraction ?? 0)
  const pct = panelPercent(value)
  const lit = known || state === 'done' ? panelTicks(value) : 0
  const classes = ['lbp', state === 'done' ? 'done' : '', state === 'fail' ? 'fail' : '', known || state !== 'run' ? '' : 'indeterminate']

  return (
    <div
      ref={panelRef}
      className={classes.filter(Boolean).join(' ')}
      style={width ? ({ '--pw': typeof width === 'number' ? `${width}px` : width } as CSSProperties) : undefined}
      role="status"
      aria-live="polite"
      data-testid={testId}
    >
      <svg className="fr" viewBox={`0 0 ${size.w || 1} ${size.h || 1}`} aria-hidden="true">
        <g fill="none" strokeWidth="2">
          {size.w > 0 &&
            framePaths(size.w, size.h).map((p, i) => (
              <g key={i}>
                <path d={p.line} stroke="var(--lb-line)" />
                <path d={p.accent} stroke="var(--lb-cyan)" />
              </g>
            ))}
        </g>
      </svg>
      <div className="hd" aria-hidden="true">
        <i />
        <b>{title.toUpperCase()}</b>
        <i />
      </div>
      <div className="bx" aria-hidden="true">
        <i className="mk" />
        <div className="body" />
        <i className="brk t" />
        <i className="brk b" />
        <i className="tri" />
        <div className="lab">
          <span ref={labRef}>{text}</span>
        </div>
        <i className="cur" ref={curRef} />
        <div className="pct">{state === 'fail' ? 'ERR' : known || state === 'done' ? `${pct}%` : ''}</div>
      </div>
      <div className="bar" aria-hidden="true">
        {known || state !== 'run' ? (
          <>
            <i className="f" style={{ width: `${pct}%` }} />
            <i className="h" style={{ left: `calc(${pct}% - 1px)` }} />
          </>
        ) : (
          <i className="sweep" />
        )}
      </div>
      <div className="tk" aria-hidden="true">
        {Array.from({ length: PANEL_TICKS }, (_, i) => (
          <i key={i} className={i < lit ? 'on' : undefined} />
        ))}
      </div>
      <div className="sub">
        <span className="a">{detail}</span>
        <span className="b">{right}</span>
      </div>
    </div>
  )
}
