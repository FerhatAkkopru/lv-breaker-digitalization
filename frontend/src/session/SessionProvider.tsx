import { useCallback, useMemo, useState, type ReactNode } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { createApi } from '../api/client'
import { SessionContext, type Session } from './session'

// Demo sign-in: only the name is remembered, in this browser tab's session storage.
// There is no password and no token; a real sign-in (e.g. company SSO) replaces this file
// and the backend's DemoAuthenticator, and nothing else.
const STORAGE_KEY = 'lv.user'

function storedUser(): string | null {
  try {
    return sessionStorage.getItem(STORAGE_KEY)
  } catch {
    return null
  }
}

export function SessionProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<string | null>(storedUser)
  const queryClient = useQueryClient()

  const signIn = useCallback(async (name: string) => {
    const me = await createApi(name.trim()).me() // throws ApiError(401) for an unknown name
    sessionStorage.setItem(STORAGE_KEY, me.name)
    setUser(me.name)
  }, [])

  const signOut = useCallback(() => {
    sessionStorage.removeItem(STORAGE_KEY)
    queryClient.clear() // the next person must not see the previous one's cached data
    setUser(null)
  }, [queryClient])

  const session = useMemo<Session>(
    () => ({ user, api: user ? createApi(user) : null, signIn, signOut }),
    [user, signIn, signOut],
  )

  return <SessionContext.Provider value={session}>{children}</SessionContext.Provider>
}
