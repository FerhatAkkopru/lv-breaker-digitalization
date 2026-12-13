import { Link } from 'react-router'
import { iconChevronRightSmall } from '@siemens/ix-icons/icons'
import { IxIcon, IxSpinner } from '@siemens/ix-react'
import ErrorBar from '../common/ErrorBar'
import StatusChip from '../common/StatusChip'
import { DEVICE_TYPE_LABEL } from './labels'
import { useDeviceSearch } from './queries'

// short names of the searchable fields; another field is shown by its name
const FIELD_LABEL: Record<string, string> = {
  id_no: 'ID',
  mlfb: 'MLFB',
  serial_no: 'Serial number',
  yellow_label: 'Yellow label',
}

/**
 * Devices in every order whose ID number, MLFB, serial number or yellow label contains the searched text, e.g. to find
 * which panel holds a breaker someone asks about. Shown under the matching orders, from 3 characters on.
 */
export default function DeviceResults({ text }: { text: string }) {
  const search = useDeviceSearch(text)
  if (text.trim().length < 3) return null

  return (
    <section className="device-results" aria-label="Devices found">
      <h2 className="section-title">Devices</h2>
      {search.isPending && <IxSpinner size="xs" />}
      <ErrorBar error={search.error} />
      {search.data?.length === 0 && <p className="muted small">No device has “{text.trim()}” in its ID, MLFB, serial number or yellow label.</p>}
      {search.data && search.data.length > 0 && (
        <ul className="order-list">
          {search.data.map((match) => (
            <li key={match.device_id}>
              <Link to={`/orders/${match.order_no}/devices/${match.device_id}`} className="order-row device-result">
                <span className="order-row__main">
                  <span className="order-row__number mono">{match.value}</span>
                  <span className="order-row__customer">
                    {FIELD_LABEL[match.field] ?? match.field} · Order {match.order_no} · Panel {match.panel_number} ·{' '}
                    {DEVICE_TYPE_LABEL[match.device_type]} {match.device_number}
                  </span>
                </span>
                <StatusChip tone={match.approved ? 'success' : 'neutral'}>{match.approved ? 'Approved' : 'Draft'}</StatusChip>
                <IxIcon name={iconChevronRightSmall} size="16" className="order-row__chevron" />
              </Link>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
