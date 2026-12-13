import { useState } from 'react'
import { iconChevronDownSmall, iconChevronRightSmall } from '@siemens/ix-icons/icons'
import { Link } from 'react-router'
import { IxIcon, IxSpinner } from '@siemens/ix-react'
import type { HistoryEntry } from '../api/client'
import { useHistory } from '../orders/queries'
import ErrorBar from './ErrorBar'
import { localTime, READER } from './format'

/** What each kind of line says; the entry's detail (a value, a photo number, a file type) follows it. */
const SAID: Record<HistoryEntry['action'], (panel: string) => string> = {
  order_created: () => 'created the order',
  order_edited: () => 'corrected the order',
  panel_added: (panel) => `added ${panel}`,
  panel_marked_empty: (panel) => `marked ${panel} as having no devices`,
  panel_removed: (panel) => `removed ${panel}`,
  device_added: (panel) => `added a breaker to ${panel}`,
  device_removed: (panel) => `removed a breaker from ${panel}`,
  photos_uploaded: () => 'uploaded photos',
  photo_read: () => 'finished',
  photo_failed: () => 'gave up on',
  photo_retried: () => 'asked to read a photo again',
  photo_removed: () => 'removed a photo',
  second_opinion: () => 'asked the LLM',
  field_confirmed: () => 'confirmed',
  field_undone: () => 'took back the decision on',
  device_approved: () => 'approved a breaker',
  device_reopened: () => 'reopened a breaker',
  report_downloaded: () => 'downloaded the report',
}

function sentence(entry: HistoryEntry): string {
  const panel = entry.panel_number ? `panel ${entry.panel_number}` : 'a panel'
  const said = SAID[entry.action]?.(panel) ?? entry.action
  return entry.detail ? `${said}: ${entry.detail}` : said
}

interface Props {
  orderNo: string
  /** The version of the order on screen: a new version asks for the history again. */
  version: number | undefined
  deviceId?: string
  /**
   * On the order's history: the name of each device still in the order, by id, so every line about a device
   * says which one. Lines about a device that was removed since say so.
   */
  devices?: Map<string, string>
}

/** Who did what, newest first, behind a toggle so it stays out of the way until someone asks. */
export default function HistoryList({ orderNo, version, deviceId, devices }: Props) {
  const [open, setOpen] = useState(false)
  const history = useHistory(orderNo, version, deviceId, open)

  return (
    <section className="history" aria-label="History">
      <button type="button" className="history__toggle" aria-expanded={open} onClick={() => setOpen(!open)}>
        <IxIcon name={open ? iconChevronDownSmall : iconChevronRightSmall} size="16" />
        History
      </button>
      {open && (
        <>
          {history.isPending && <IxSpinner size="xs" />}
          <ErrorBar error={history.error} />
          {history.data?.length === 0 && <p className="muted small">Nothing recorded yet.</p>}
          {history.data && history.data.length > 0 && (
            <ol className="history__list">
              {history.data.map((entry, index) => (
                <li key={`${entry.at}-${index}`} className="history__item">
                  <time className="history__time muted" dateTime={entry.at}>
                    {localTime(entry.at)}
                  </time>
                  <span>
                    <strong>{entry.user === READER ? 'Automatic reading' : entry.user}</strong> {sentence(entry)}
                  </span>
                  {devices && entry.device_id && (
                    <Where orderNo={orderNo} deviceId={entry.device_id} devices={devices} />
                  )}
                </li>
              ))}
            </ol>
          )}
        </>
      )}
    </section>
  )
}

function Where({ orderNo, deviceId, devices }: { orderNo: string; deviceId: string; devices: Map<string, string> }) {
  const name = devices.get(deviceId)
  if (!name) return <span className="history__where muted">removed breaker</span>
  return (
    <Link className="history__where" to={`/orders/${orderNo}/devices/${deviceId}`}>
      {name}
    </Link>
  )
}
