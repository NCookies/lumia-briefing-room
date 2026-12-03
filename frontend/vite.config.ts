import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { readFileSync } from 'node:fs'
import { defineConfig, type Plugin } from 'vite'

function appVersion(): string {
  try {
    const src = readFileSync(new URL('../src/lumia_briefing_room/__init__.py', import.meta.url), 'utf8')
    return /__version__\s*=\s*"([^"]+)"/.exec(src)?.[1] ?? ''
  } catch {
    return ''
  }
}

function bootVersion(): Plugin {
  const version = appVersion()
  return {
    name: 'lumia-boot-version',
    transformIndexHtml: (html) => html.replace('%LBR_VERSION_SUFFIX%', version ? ` · V${version}` : ''),
  }
}

// https://vite.dev/config/
export default defineConfig({
  plugins: [react(), tailwindcss(), bootVersion()],
  server: {
    proxy: {
      '/api': 'http://127.0.0.1:8000',
    },
  },
})
