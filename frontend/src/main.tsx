import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import App from './App.tsx'
import { AppInfoProvider } from './components/AppInfoProvider.tsx'
import { LabelingProvider } from './components/LabelingProvider.tsx'
import { ConfirmProvider } from './components/ConfirmProvider.tsx'
import { UpdateProvider } from './components/UpdateProvider.tsx'
import { installClientLog } from './clientLog.ts'
import { startBoot } from './bootStartup.ts'

installClientLog()
startBoot()

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <AppInfoProvider>
      <LabelingProvider>
        <ConfirmProvider>
          <UpdateProvider>
            <App />
          </UpdateProvider>
        </ConfirmProvider>
      </LabelingProvider>
    </AppInfoProvider>
  </StrictMode>,
)
