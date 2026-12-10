import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import '@siemens/ix/dist/siemens-ix/siemens-ix-reset.css'
import '@siemens/ix/dist/siemens-ix/siemens-ix.css'
import '@siemens/ix/dist/siemens-ix/theme/community-dark.css'
import './main.css'
import App from './App.tsx'
import { SessionProvider } from './session/SessionProvider.tsx'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <SessionProvider>
      <App />
    </SessionProvider>
  </StrictMode>,
)
