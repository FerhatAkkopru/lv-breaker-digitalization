import { QueryClient } from '@tanstack/react-query'
import { ApiError } from './api/client'

// Server data lives in TanStack Query's cache, not in component state:
// it handles loading and error states, and refreshes a list when the user comes back to the tab,
// so a change made by a colleague shows up without a manual reload.
export const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      // A 4xx answer will not change by asking again; only retry when the server or network failed.
      retry: (failures, error) => !(error instanceof ApiError && error.status >= 400 && error.status < 500) && failures < 2,
    },
  },
})
