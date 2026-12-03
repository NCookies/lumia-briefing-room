/** 시작 화면(index.html 의 #boot)을 그린다: 테두리·계기판·단계 상자·눈금. 순서·시간은 bootTimeline.ts. */
import { TIMING, TREE, boxVisual, cursorState, tickCount, treeLayout, type BootStepId } from './bootTimeline'

const NS = 'http://www.w3.org/2000/svg'
const TICKS = 31

function svgEl(tag: string, attrs: Record<string, string | number>, parent?: Element): SVGElement {
  const el = document.createElementNS(NS, tag)
  for (const k in attrs) el.setAttribute(k, String(attrs[k]))
  parent?.appendChild(el)
  return el
}

const vh = (v: number) => (v * innerHeight) / 100

export interface BootAction {
  label: string
  onClick: () => void
}

export interface BootScreen {
  step(id: BootStepId, level: number): void
  done(id: BootStepId, note: string): void
  fail(id: BootStepId, message: string, actions: BootAction[]): void
  setWaiting(on: boolean): void
  finish(): Promise<void>
  destroy(): void
}

interface Box {
  id: BootStepId
  label: string
  level: number
  el: HTMLDivElement
  conn: HTMLDivElement | null
  appear: number
  textW: number
  state: 'run' | 'done' | 'fail'
  msg: string | null
  msgAt: number
  note: string
}

function q<T extends Element>(root: ParentNode, sel: string): T {
  const el = root.querySelector<T>(sel)
  if (!el) throw new Error(`시작 화면 요소가 없다: ${sel}`)
  return el
}

export function mountBootScreen(root: HTMLElement, reduced: boolean, onError: (e: unknown) => void): BootScreen {
  const frame = q<SVGSVGElement>(root, '.frame')
  const title = q<HTMLElement>(root, '.title')
  const tree = q<HTMLDivElement>(root, '.tree')
  const ticks = q<HTMLDivElement>(root, '.ticks')
  const instR = q<SVGSVGElement>(root, '.instR')
  const disposers: (() => void)[] = []
  let alive = true

  function drawFrame() {
    const W = innerWidth
    const H = innerHeight
    const u = H / 1440
    const sw = Math.max(1.5, 4.3 * u)
    frame.setAttribute('viewBox', `0 0 ${W} ${H}`)
    frame.innerHTML = ''
    const g = svgEl('g', { fill: 'none', 'stroke-linecap': 'butt', 'stroke-linejoin': 'miter' }, frame)
    const x0 = 36 * u, y0 = 56 * u, xb = 103 * u, yr = 96 * u, xc = 144 * u, ystep = 26 * u, sdx = 41 * u
    const tl = title.getBoundingClientRect().left
    const xe = Math.min(W * 0.397, tl - 96 * u)
    const xs = Math.min(W * 0.3, xe - 247 * u)
    for (const [sx, sy] of [[1, 1], [-1, 1], [1, -1], [-1, -1]]) {
      const X = (v: number) => (sx > 0 ? v : W - v)
      const Y = (v: number) => (sy > 0 ? v : H - v)
      svgEl('path', { d: `M${X(xc)} ${Y(yr)}H${X(xs)}`, stroke: 'var(--lb-line)', 'stroke-width': sw }, g)
      svgEl('path', { d: `M${X(xs)} ${Y(yr)}H${X(xs + 37 * u)}L${X(xs + 37 * u + sdx)} ${Y(yr + ystep)}H${X(xs + 71 * u + sdx)}`, stroke: 'var(--lb-line-hi)', 'stroke-width': sw }, g)
      svgEl('path', { d: `M${X(xs + 71 * u + sdx)} ${Y(yr + ystep)}H${X(xe)}`, stroke: 'var(--lb-line)', 'stroke-width': sw }, g)
      svgEl('path', { d: `M${X(x0)} ${Y(y0)}L${X(xb)} ${Y(yr)}H${X(xc)}`, stroke: 'var(--lb-cyan)', 'stroke-width': sw, style: `filter:drop-shadow(0 0 ${3 * u}px rgba(10,168,230,.45))` }, g)
    }
  }

  for (let i = 0; i < TICKS; i++) ticks.appendChild(document.createElement('i'))
  const tickEls = [...ticks.children]
  const setTicks = (p: number) => {
    const n = tickCount(p, TICKS)
    tickEls.forEach((t, i) => t.classList.toggle('on', i < n))
  }

  const gA = q<SVGPolylineElement>(root, '.gA')
  const gB = q<SVGPolylineElement>(root, '.gB')
  const baseA = [[12, 690], [44, 880], [94, 800], [126, 860], [192, 735], [262, 858], [322, 795], [350, 870], [382, 850]]
  const baseB = [[12, 815], [62, 825], [94, 795], [150, 825], [224, 760], [284, 830], [322, 800], [362, 838], [382, 790]]
  const bars = q(instR, '.bars')
  const barStart = [140, 182, 105, 182]
  const barFills = barStart.map((s, i) => {
    const y = 8 + i * 36
    svgEl('rect', { x: 15, y, width: 300, height: 22, stroke: 'var(--lb-dec)', 'stroke-width': 2 }, bars)
    return svgEl('rect', { x: 15 + s, y: y + 2, width: 300 - s - 2, height: 18, fill: 'url(#lbBarG)' }, bars)
  })
  const dots = q(instR, '.dots')
  const dotRows = [0, 1, 2, 3].map((r) =>
    [0, 1, 2].map((c) => svgEl('rect', { x: 356 + c * 18, y: 19 + r * 36, width: 11, height: 11, fill: '#0f2c3d', stroke: '#164259', 'stroke-width': 1.5 }, dots)),
  )
  const lit = [1, 1, 2, 0]
  const segs = q(instR, '.segs')
  const segEls = [0, 1, 2, 3, 4, 5, 6].map((i) => svgEl('rect', { x: 20 + i * 14, y: 195, width: 9, height: 25, fill: '#0c2a3b', stroke: '#1a4a63', 'stroke-width': 1.8 }, segs))
  const rows = q(instR, '.rows')
  for (let i = 0; i < 7; i++) {
    const y = 560 + i * 13
    svgEl('rect', { x: 24, y, width: 5, height: 5, fill: '#1d4a5d' }, rows)
    svgEl('rect', { x: 34, y, width: 42, height: 5, fill: '#163a4a' }, rows)
    svgEl('rect', { x: 82, y: y - 1, width: 30, height: 8, fill: i === 1 ? '#5a4a22' : '#1e4430', opacity: 0.85 }, rows)
  }
  const blips = q(instR, '.blips')
  for (const [x, y] of [[300, 410], [188, 520], [312, 560], [214, 430], [338, 500]]) svgEl('rect', { x: x - 4, y: y - 4, width: 8, height: 8 }, blips)
  const net = q(instR, '.net')
  const nodes = [[93, 871], [132, 776], [275, 770], [342, 842], [200, 880]]
  const edges = [[0, 1], [1, 2], [1, 4], [4, 2], [2, 3], [1, 3], [0, 3]]
  const edgeEls = edges.map(() => svgEl('line', {}, net))
  const haloEls = nodes.map((_, i) => (i === 0 || i === 3 ? svgEl('rect', { fill: 'rgba(26,86,119,.18)', stroke: '#163f57', 'stroke-width': 2 }, net) : null))
  const nodeEls = nodes.map((_, i) => svgEl('rect', { fill: i === 0 || i === 3 ? '#1a5677' : '#164a66', stroke: 'none' }, net))
  const iso = [...root.querySelectorAll('.isoL')]
  const isoTop = q(root, '.isoTop')
  const sweep = q(root, '.sweep')
  const hatch = q(root, '.hatch')
  const targetDots = [...root.querySelectorAll('.tdots circle')]

  function drawInstruments(t: number) {
    const s = t / 1000
    const jitter = (i: number, k: number) => Math.sin(s * 1.3 + i * 1.7 + k) * 6 * (i % 2 ? 1 : -1)
    gA.setAttribute('points', baseA.map(([x, y], i) => `${x},${y + (i && i < 8 ? jitter(i, 0) : 0)}`).join(' '))
    gB.setAttribute('points', baseB.map(([x, y], i) => `${x},${y + (i && i < 8 ? jitter(i, 2) : 0)}`).join(' '))
    barFills.forEach((r, i) => {
      const st = barStart[i] + Math.sin(s * 0.9 + i * 1.9) * 14
      r.setAttribute('x', String(15 + st))
      r.setAttribute('width', String(298 - st))
    })
    const step = Math.floor(s * 1.6)
    dotRows.forEach((row, r) =>
      row.forEach((d, c) => {
        const on = (lit[r] + Math.floor((step + r * 3) / 5)) % 3 === c
        d.setAttribute('fill', on ? 'rgba(0,183,253,.55)' : '#0f2c3d')
      }),
    )
    const nseg = Math.floor(s * 2.2) % 10
    segEls.forEach((e, i) => e.setAttribute('opacity', i < nseg ? '1' : '0'))
    iso.forEach((p, i) => p.setAttribute('transform', `translate(0 ${Math.sin(s * 1.1 + i * 0.8) * 3})`))
    isoTop.setAttribute('transform', `translate(0 ${Math.sin(s * 0.8) * 4 - 2})`)
    sweep.setAttribute('transform', `rotate(${(s * 48) % 360} 250 470)`)
    hatch.setAttribute('x', String(-80 + ((s * 12) % 65)))
    targetDots.forEach((c, i) => c.setAttribute('fill', i === Math.floor(s * 1.4) % 4 ? '#1f6a90' : 'var(--lb-dec)'))
    const P = nodes.map(([x, y], i) => [x + Math.sin(s * 0.7 + i * 2.1) * 3, y + Math.cos(s * 0.6 + i * 1.3) * 3])
    edges.forEach(([a, b], i) => {
      const e = edgeEls[i]
      e.setAttribute('x1', String(P[a][0]))
      e.setAttribute('y1', String(P[a][1]))
      e.setAttribute('x2', String(P[b][0]))
      e.setAttribute('y2', String(P[b][1]))
    })
    const sq = (n: SVGElement, i: number, z: number) => {
      n.setAttribute('x', String(P[i][0] - z))
      n.setAttribute('y', String(P[i][1] - z))
      n.setAttribute('width', String(z * 2))
      n.setAttribute('height', String(z * 2))
    }
    nodeEls.forEach((n, i) => sq(n, i, i === 0 || i === 3 ? 6 : 5))
    haloEls.forEach((n, i) => n && sq(n, i, 12))
  }

  let boxes: Box[] = []
  const byId = new Map<BootStepId, Box>()
  let lastAppear = -1e9
  let fast = false
  let exiting = false
  let finished: Promise<void> | null = null

  function makeBox(id: BootStepId, level: number): Box {
    const el = document.createElement('div')
    el.className = 'box'
    el.dataset.step = id
    el.innerHTML = `<div class="body"></div><i class="lside"></i><i class="brk t"></i><i class="brk b"></i>${level === 0 ? '<i class="brk t r"></i><i class="brk b r"></i><i class="marker"></i>' : ''}<i class="tri"></i><div class="txt"><span></span></div><i class="cur"></i><div class="st"></div>`
    const label = id.toUpperCase()
    q(el, '.txt span').textContent = label
    let conn: HTMLDivElement | null = null
    if (boxes.length) {
      conn = document.createElement('div')
      conn.className = 'conn'
      conn.innerHTML = '<i></i>'
      tree.appendChild(conn)
    }
    tree.appendChild(el)
    const now = performance.now()
    const appear = reduced || fast ? now - 2000 : Math.max(now, lastAppear + TIMING.gap)
    lastAppear = appear
    const b: Box = { id, label, level, el, conn, appear, textW: 0, state: 'run', msg: null, msgAt: 0, note: '' }
    b.textW = q(el, '.txt span').getBoundingClientRect().width
    boxes.push(b)
    byId.set(id, b)
    layout()
    return b
  }

  function layout(resize = false) {
    const placed = treeLayout(boxes.map((b) => ({ level: b.level, failed: b.msg !== null })))
    boxes.forEach((b, i) => {
      const { x, y, w } = placed.boxes[i]
      b.el.style.left = `${x}vh`
      b.el.style.top = `${y}vh`
      b.el.style.width = `${w}vh`
      b.el.dataset.w = String(w)
      if (b.conn) {
        b.conn.style.left = `${x - TREE.diamondDx}vh`
        b.conn.style.top = `${y - 0.75}vh`
        b.conn.style.width = `${TREE.diamondDx - 0.7}vh`
        b.conn.style.height = `${0.75 + TREE.h / 2}vh`
      }
      if (resize) b.textW = q(b.el, '.txt span').getBoundingClientRect().width
    })
    tree.style.transform = `translate(-32.35vh, ${-placed.height / 2}vh)`
  }

  function renderTree(now: number) {
    const last = boxes[boxes.length - 1]
    for (const b of boxes) {
      const e = now - b.appear
      const el = b.el
      if (e < 0) {
        el.style.opacity = '0'
        if (b.conn) b.conn.style.opacity = '0'
        continue
      }
      const v = boxVisual(e, b.label.length)
      el.style.opacity = String(v.opacity)
      el.style.width = `${Number(el.dataset.w) * v.widthFactor}vh`
      if (b.conn) b.conn.style.opacity = String(v.connOpacity)
      q<HTMLElement>(el, '.txt span').style.setProperty('--w', `${b.textW * v.typed}px`)
      const cur = q<HTMLElement>(el, '.cur')
      const txtLeft = vh(3.8)
      const cs = cursorState(e, b.label.length, b === last)
      if (cs === 'start') cur.style.left = `${txtLeft - vh(0.45)}px`
      if (cs === 'end' || (cs === 'hidden' && v.typed >= 1)) cur.style.left = `${txtLeft + b.textW + vh(0.25)}px`
      cur.style.opacity = cs === 'hidden' || (b === last && exiting) || reduced ? '0' : '1'
      const typed = v.typed >= 1
      const typeStart = TIMING.ghost + TIMING.typeDelay
      el.classList.toggle('done', typed && b.state === 'done')
      el.classList.toggle('fail', b.state === 'fail' && e > typeStart)
      const st = q<HTMLElement>(el, '.st')
      st.textContent = b.state === 'fail' ? 'ERR' : b.state === 'done' ? b.note || 'OK' : ''
      st.style.opacity = typed && b.state !== 'run' ? '1' : '0'
      if (b.msg) {
        const m = q<HTMLElement>(el, '.msg span')
        const dur = b.label.length * TIMING.msPerChar
        const mp = reduced ? 1 : Math.max(0, Math.min(1, (now - Math.max(b.msgAt, b.appear + typeStart + dur)) / (b.msg.length * TIMING.msPerChar * 0.8)))
        m.style.setProperty('--w', `${m.getBoundingClientRect().width > 0 ? m.scrollWidth * mp : 0}px`)
        const acts = el.querySelector<HTMLElement>('.acts')
        if (acts) {
          acts.style.visibility = mp >= 1 ? 'visible' : 'hidden'
          if (mp >= 1 && !acts.dataset.focused) {
            acts.dataset.focused = '1'
            acts.querySelector('button')?.focus()
          }
        }
      }
    }
    const resolved = boxes.filter((b) => b.state !== 'run').length
    setTicks(exiting ? 1 : boxes.length ? resolved / Math.max(5, boxes.length) : 0)
  }

  const t0 = performance.now()
  let raf = 0
  const loop = (now: number) => {
    if (!alive) return
    try {
      renderTree(now)
      if (!reduced) drawInstruments(now - t0)
    } catch (e) {
      onError(e)
      return
    }
    raf = requestAnimationFrame(loop)
  }

  drawFrame()
  drawInstruments(reduced ? 0 : 1)
  const onResize = () => {
    drawFrame()
    layout(true)
  }
  addEventListener('resize', onResize)
  disposers.push(() => removeEventListener('resize', onResize))
  document.fonts?.ready.then(() => alive && onResize()).catch(() => {})
  raf = requestAnimationFrame(loop)
  disposers.push(() => cancelAnimationFrame(raf))

  const titleText = q<HTMLElement>(title, '.t')
  if (reduced) titleText.style.setProperty('--rev', '100%')
  else {
    const s = performance.now()
    const reveal = (n: number) => {
      const k = Math.max(0, Math.min(1, (n - s - 60) / 320))
      titleText.style.setProperty('--rev', `${k * 100}%`)
      if (k < 1 && alive) requestAnimationFrame(reveal)
    }
    reveal(s)
    root.classList.add('intro')
  }
  root.classList.add('live')

  const ensure = (id: BootStepId, level: number) => byId.get(id) ?? makeBox(id, level)

  return {
    step(id, level) {
      if (!exiting) ensure(id, level)
    },
    done(id, note) {
      const b = byId.get(id)
      if (!b) return
      b.state = 'done'
      b.note = note.toUpperCase()
    },
    fail(id, message, actions) {
      const b = byId.get(id)
      if (!b) return
      b.state = 'fail'
      b.msg = message.toUpperCase()
      b.msgAt = performance.now()
      if (!b.el.querySelector('.msg')) {
        const m = document.createElement('div')
        m.className = 'msg'
        m.setAttribute('role', 'alert')
        m.innerHTML = '<span></span>'
        b.el.appendChild(m)
      }
      q(b.el, '.msg span').textContent = b.msg
      b.el.querySelector('.acts')?.remove()
      if (actions.length) {
        const acts = document.createElement('div')
        acts.className = 'acts'
        for (const a of actions) {
          const btn = document.createElement('button')
          btn.type = 'button'
          btn.textContent = a.label
          btn.addEventListener('click', (ev) => {
            ev.stopPropagation()
            a.onClick()
          })
          acts.appendChild(btn)
        }
        b.el.appendChild(acts)
      }
      layout()
    },
    setWaiting(on) {
      root.classList.toggle('waiting', on)
    },
    finish() {
      if (finished) return finished
      fast = true
      exiting = true
      const now = performance.now()
      boxes.forEach((b) => {
        b.appear = Math.min(b.appear, now - 5000)
        if (b.state === 'run') b.state = 'done'
      })
      try {
        renderTree(now)
      } catch {
        // 그리지 못해도 닫는다
      }
      root.setAttribute('aria-busy', 'false')
      finished = new Promise<void>((resolve) => {
        if (reduced) {
          root.classList.add('exit')
          root.style.opacity = '0'
          setTimeout(resolve, 0)
          return
        }
        requestAnimationFrame(() => {
          root.classList.add('exit')
          tree.style.transform += ' translateY(-6vh)'
        })
        setTimeout(() => {
          root.style.transition = 'opacity .12s linear'
          root.style.opacity = '0'
        }, TIMING.exitMs - 120)
        setTimeout(resolve, TIMING.exitMs)
      })
      return finished
    },
    destroy() {
      alive = false
      disposers.forEach((d) => d())
      boxes = []
    },
  }
}
