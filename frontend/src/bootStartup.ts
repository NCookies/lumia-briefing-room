/**
 * 시작 화면을 앱의 실제 시작 요청에 묶는다. 창을 새로 열면 시퀀스를 한 번 끝까지 보이고(클릭·아무 키로 바로 넘김),
 * 같은 탭을 새로 고치면(`sessionStorage`) 또는 동작 줄이기 설정이면 애니메이션 없이 준비될 때까지만 보인다.
 * 시작 화면 코드가 어디서든 실패하면 화면을 걷어 앱을 그대로 쓰게 한다.
 */
import { bootFrame, failText, playMode, type ReportedStepId, type StepOutcome, type StepOutcomes } from './bootTimeline'
import { mountBootScreen, type BootScreen } from './bootScreen'

const PLAYED_KEY = 'lumia.bootPlayed'
const WAIT_HINT_AFTER_MS = 8000

type Reported = { ok: true; note: string } | { ok: false; message: string }

interface Controller {
  report(id: ReportedStepId, outcome: Reported): void
}

let controller: Controller | null = null

function readPlayed(): boolean {
  try {
    return sessionStorage.getItem(PLAYED_KEY) === '1'
  } catch {
    return false
  }
}

function writePlayed(): void {
  try {
    sessionStorage.setItem(PLAYED_KEY, '1')
  } catch {
    // 기억하지 못하면 다음 새로 고침에도 한 번 더 보일 뿐이다
  }
}

function reducedMotion(): boolean {
  return typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches
}

function createController(root: HTMLElement): Controller {
  const app = document.getElementById('root')
  const animate = playMode({ reducedMotion: reducedMotion(), played: readPlayed() }) === 'animate'
  const t0 = performance.now()
  const outcomes: StepOutcomes = {}
  const shown = new Set<string>()
  let failedShown = false
  let closing = false
  let raf = 0
  let screen: BootScreen | null = null

  const cleanup = () => {
    cancelAnimationFrame(raf)
    removeEventListener('keydown', onKey, true)
    root.removeEventListener('click', onClick)
    if (app) app.inert = false
    controller = null
  }

  const abort = (e?: unknown) => {
    if (e) console.error('시작 화면을 그리지 못해 바로 앱을 연다', e)
    cleanup()
    try {
      screen?.destroy()
    } catch {
      // 이미 망가진 화면이다
    }
    root.remove()
  }

  const close = () => {
    if (closing) return
    closing = true
    writePlayed()
    if (app) app.inert = false
    const done = () => {
      cleanup()
      screen?.destroy()
      root.remove()
    }
    ;(screen ? screen.finish() : Promise.resolve()).then(done, () => abort())
  }

  const tick = () => {
    if (closing || !screen) return
    try {
      const elapsed = performance.now() - t0
      const frame = bootFrame(outcomes, elapsed, animate)
      for (const step of frame.steps) {
        if (!shown.has(step.id)) {
          shown.add(step.id)
          screen.step(step.id, step.level)
        }
        if (step.state === 'done') screen.done(step.id, step.note ?? '')
        if (step.state === 'fail' && !failedShown) {
          failedShown = true
          screen.setWaiting(false)
          screen.fail(step.id, step.message ?? '', [
            { label: '다시 시도', onClick: () => location.reload() },
            { label: '그대로 열기', onClick: close },
          ])
        }
      }
      if (frame.finishAt !== null && elapsed >= frame.finishAt) return close()
      if (!failedShown) screen.setWaiting(elapsed >= WAIT_HINT_AFTER_MS)
    } catch (e) {
      abort(e)
    }
  }

  const loop = () => {
    tick()
    if (!closing && controller) raf = requestAnimationFrame(loop)
  }

  function onClick() {
    if (!failedShown) close()
  }

  function onKey(e: KeyboardEvent) {
    if (closing) return
    if (failedShown) {
      if (e.key === 'Escape') close()
      return
    }
    e.preventDefault()
    e.stopPropagation()
    close()
  }

  const self: Controller = {
    report(id, outcome) {
      if (closing || outcomes[id]) return
      outcomes[id] = { ...outcome, at: performance.now() - t0 } as StepOutcome
      tick()
    },
  }

  if (app) app.inert = true
  addEventListener('keydown', onKey, true)
  root.addEventListener('click', onClick)
  screen = mountBootScreen(root, !animate, abort)
  raf = requestAnimationFrame(loop)
  return self
}

/** main.tsx 가 React 보다 먼저 부른다. */
export function startBoot(): void {
  const root = document.getElementById('boot')
  if (!root) return
  try {
    controller = createController(root)
  } catch (e) {
    console.error('시작 화면을 띄우지 못해 바로 앱을 연다', e)
    controller = null
    document.getElementById('root')?.removeAttribute('inert')
    root.remove()
  }
}

/** 시작 요청 하나를 시작 화면 단계에 묶는다. 첫 결과만 쓰고, 받은 promise 를 그대로 돌려준다. */
export function trackStartup<T>(id: ReportedStepId, promise: Promise<T>, note: (value: T) => string = () => ''): Promise<T> {
  promise.then(
    (value) => {
      let text = ''
      try {
        text = note(value)
      } catch {
        text = ''
      }
      controller?.report(id, { ok: true, note: text })
    },
    (error: unknown) => controller?.report(id, { ok: false, message: failText(error) }),
  )
  return promise
}
