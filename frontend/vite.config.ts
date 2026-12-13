import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// In development the browser talks only to Vite (port 5173). Vite passes /api on to the
// backend, so the page and the API share one origin and the backend needs no CORS setup.
export default defineConfig({
  plugins: [react()],
  build: {
    // The iX file alone is ~900 kB (210 kB compressed): the whole component library. It is in its own file,
    // cached across releases, so the warning for it says nothing new.
    chunkSizeWarningLimit: 1000,
    rolldownOptions: {
      output: {
        // The Siemens iX components are most of the code and change only with an iX update: in their own
        // file, the browser keeps them while the app's own code changes from release to release.
        codeSplitting: {
          groups: [
            { name: 'ix', test: /node_modules[\\/]@(siemens|stencil)[\\/]/ },
            { name: 'vendor', test: /node_modules[\\/]/ },
          ],
        },
      },
    },
  },
  server: {
    proxy: {
      '/api': 'http://127.0.0.1:8000',
    },
  },
})
