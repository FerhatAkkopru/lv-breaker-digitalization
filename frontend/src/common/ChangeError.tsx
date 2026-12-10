import { IxButton, IxMessageBar } from '@siemens/ix-react'
import { ApiError, type ConflictDetails } from '../api/client'
import ErrorBar from './ErrorBar'
import { localTime } from './format'

/**
 * The answer to a failed change. A 412 gets its own message with a reload button:
 * the screen was outdated, so the user must see the current state before deciding again.
 */
export default function ChangeError({ error, onReload }: { error: unknown; onReload: () => void }) {
  if (error instanceof ApiError && error.code === 'concurrent_modification') {
    const details = (error.details ?? {}) as Partial<ConflictDetails>
    const who = details.changed_by ?? 'Someone'
    const when = details.changed_at ? ` at ${localTime(details.changed_at)}` : ''
    return (
      <IxMessageBar type="warning">
        <div className="conflict">
          <span>
            {who} changed this order{when} while you were looking at it. Your change was not saved.
          </span>
          <IxButton variant="subtle-primary" onClick={onReload}>
            Show the current state
          </IxButton>
        </div>
      </IxMessageBar>
    )
  }
  return <ErrorBar error={error} />
}
