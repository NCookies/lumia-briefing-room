export interface StructureLine {
  path: string
  note: string
}

const TRAILING = /[\\/]+$/

const trimEnd = (p: string) => p.replace(TRAILING, '')

export function parentPath(path: string): string {
  const trimmed = trimEnd(path)
  const cut = Math.max(trimmed.lastIndexOf('\\'), trimmed.lastIndexOf('/'))
  if (cut < 0) return ''
  const parent = trimmed.slice(0, cut)
  return /^[A-Za-z]:$/.test(parent) ? `${parent}\\` : parent
}

export function folderName(path: string): string {
  const trimmed = trimEnd(path)
  return trimmed.slice(Math.max(trimmed.lastIndexOf('\\'), trimmed.lastIndexOf('/')) + 1)
}

export function suggestedRootFromLegacy(legacyClips: string): string {
  return legacyClips ? parentPath(legacyClips) : ''
}

const normalize = (p: string) => trimEnd(p).replace(/\//g, '\\').toLowerCase()

export function samePath(a: string, b: string): boolean {
  return a !== '' && b !== '' && normalize(a) === normalize(b)
}

export function joinPath(base: string, name: string): string {
  const sep = base.includes('/') && !base.includes('\\') ? '/' : '\\'
  return `${trimEnd(base)}${sep}${name}`
}

export function structureLines(root: string, fullVideos: string | null): StructureLine[] {
  return [
    {
      path: joinPath(root, 'clips'),
      note: '클립. 보관함·내가 만든 카테고리 폴더의 클립은 자동으로 지워지지 않고, 탐색기에서 폴더를 만들어 마음대로 정리해도 됩니다. 앱이 자동으로 만든 클립은 자동 보관 폴더에 쌓이고 자동 정리 용량 한도에 들어갑니다.',
    },
    {
      path: fullVideos || joinPath(root, 'full_video'),
      note: '게임 전체 영상. 자동 정리(기본 켬)가 용량 한도(풀영상 + 자동 보관 클립, 기본 50GB)를 넘으면 오래된 것부터 자동으로 지워집니다.',
    },
  ]
}

export function recordingDiskWarning(flags: { clips: boolean; fullVideos: boolean } | undefined): string | null {
  if (!flags) return null
  const names = [flags.fullVideos && '풀영상', flags.clips && '클립'].filter(Boolean).join('·')
  if (!names) return null
  return (
    `${names} 폴더가 스팀 녹화와 같은 디스크에 있습니다. 게임 중 스팀 녹화가 끊기지 않도록 복사 속도를 줄여서 만들기 때문에 판이 끝난 뒤 ` +
    '풀영상·클립이 늦게 생깁니다. 녹화와 다른 디스크로 옮기는 것을 권합니다(한 하드디스크를 나눈 드라이브는 문자가 달라도 같은 디스크입니다). 스팀 녹화 폴더는 SSD 에 두는 것이 안전합니다.'
  )
}
