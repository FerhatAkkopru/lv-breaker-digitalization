import { StrictMode } from 'react'
import { QueryClientProvider } from '@tanstack/react-query'
import { createRoot } from 'react-dom/client'
import { BrowserRouter } from 'react-router'
import '@siemens/ix/dist/siemens-ix/siemens-ix-reset.css'
import '@siemens/ix/dist/siemens-ix/siemens-ix.css'
import '@siemens/ix/dist/siemens-ix/theme/community-dark.css'
import '@siemens/ix/dist/siemens-ix/theme/community-light.css'
import './main.css'
import App from './App.tsx'
import { queryClient } from './queryClient.ts'
import { SessionProvider } from './session/SessionProvider.tsx'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <SessionProvider>
        <BrowserRouter>
          <App />
        </BrowserRouter>
      </SessionProvider>
    </QueryClientProvider>
  </StrictMode>,
)
