import { IxMessageBar } from '@siemens/ix-react'
import { ApiError } from '../api/client'

/** Shows an error from the API (or anything else) as a red bar with a readable sentence. */
export default function ErrorBar({ error }: { error: unknown }) {
  if (!error) return null
  const message =
    error instanceof ApiError ? error.message : error instanceof Error ? error.message : 'Something went wrong.'
  return <IxMessageBar type="danger">{message}</IxMessageBar>
}
