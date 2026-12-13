import { Link } from 'react-router'
import { iconChevronRightSmall } from '@siemens/ix-icons/icons'
import { IxIcon, IxSpinner } from '@siemens/ix-react'
import type { DeviceCriteria, DeviceMatch } from '../api/client'
import ErrorBar from '../common/ErrorBar'
import StatusChip from '../common/StatusChip'
import { DEVICE_TYPE_LABEL } from './labels'
import { asksForDevices, useDeviceSearch } from './queries'

/**
 * Devices that fit the criteria (brief 4.5): text in an ID number, MLFB, serial number or yellow label (from
 * 3 characters on), an order, a panel of it, a device type. Each shows where it is and what it says, e.g. to
 * find which panel holds a breaker someone asks about, or every device of an order's panel 3.
 */
export default function DeviceResults({ criteria }: { criteria: DeviceCriteria }) {
  const search = useDeviceSearch(criteria)
  if (!asksForDevices(criteria)) return null

  return (
    <section className="device-results" aria-label="Devices found">
      <h2 className="section-title">Devices</h2>
      {search.isPending && <IxSpinner size="xs" />}
      <ErrorBar error={search.error} />
      {search.data?.length === 0 && <p className="muted small">No device fits {describe(criteria)}.</p>}
      {search.data && search.data.length > 0 && (
        <ul className="order-list">
          {search.data.map((match) => (
            <li key={match.device_id}>
              <Link to={`/orders/${match.order_no}/devices/${match.device_id}`} className="order-row device-result">
                <span className="order-row__main">
                  <span className="order-row__number">
                    {DEVICE_TYPE_LABEL[match.device_type]} {match.device_number}
                    <span className="muted"> · Order {match.order_no} · Panel {match.panel_number}</span>
                  </span>
                  <span className="order-row__customer device-result__values">{values(match)}</span>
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

/** The device's values, the one the text was found in marked. */
function values(match: DeviceMatch) {
  if (match.values.length === 0) return <span className="muted">no values yet</span>
  return match.values.map((value, index) => (
    <span key={value.name}>
      {index > 0 && ' · '}
      {value.label}:{' '}
      <span className={value.name === match.field ? 'mono device-result__hit' : 'mono'}>{value.value}</span>
    </span>
  ))
}

function describe(criteria: DeviceCriteria): string {
  const parts = []
  if (criteria.deviceType) parts.push(DEVICE_TYPE_LABEL[criteria.deviceType].toLowerCase())
  if (criteria.orderNo) parts.push(`order ${criteria.orderNo}`)
  if (criteria.panel !== undefined) parts.push(`panel ${criteria.panel}`)
  if (criteria.text.trim().length >= 3) parts.push(`“${criteria.text.trim()}”`)
  return parts.join(', ')
}
