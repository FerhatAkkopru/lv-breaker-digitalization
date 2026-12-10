import { createContext, useContext } from 'react'
import type { Api } from '../api/client'

export interface Session {
  /** The signed-in user's name as the backend lists it, or null when nobody is signed in. */
  user: string | null
  /** An API client that sends this user's sign-in header; null when nobody is signed in. */
  api: Api | null
  signIn: (name: string) => Promise<void>
  signOut: () => void
}

export const SessionContext = createContext<Session | null>(null)

export function useSession(): Session {
  const session = useContext(SessionContext)
  if (!session) throw new Error('useSession must be used inside <SessionProvider>')
  return session
}
