import { Link } from 'react-router'
import { addIcons } from '@siemens/ix-icons'
import { iconPhotoCamera, iconPlus } from '@siemens/ix-icons/icons'
import { IxButton, IxIcon } from '@siemens/ix-react'
import type { Device, Panel } from '../api/client'
import AuthImage from '../common/AuthImage'
import StatusChip from '../common/StatusChip'
import { deviceIdentity } from '../devices/identity'
import { DEVICE_TYPE_LABEL } from './labels'

addIcons({ iconPhotoCamera, iconPlus })

interface Props {
  orderNo: string
  panel: Panel
  busy: boolean
  onAddDevice: () => void
  onMarkEmpty: () => void
}

function panelStatus(panel: Panel) {
  if (panel.no_devices) return <StatusChip tone="neutral">No devices</StatusChip>
  if (panel.is_complete) return <StatusChip tone="success">Complete</StatusChip>
  if (panel.devices.length === 0) return <StatusChip tone="neutral">Empty</StatusChip>
  const approved = panel.devices.filter((device) => device.status === 'approved').length
  return (
    <StatusChip tone="neutral">
      {approved}/{panel.devices.length} approved
    </StatusChip>
  )
}

/** One line on where a device stands; orange only when it waits for a person's decision. */
function deviceStatus(device: Device) {
  if (device.status === 'approved') return <StatusChip tone="success">Approved · {device.approved_by}</StatusChip>
  if (device.photos.length === 0) return <StatusChip tone="neutral">No photos yet</StatusChip>
  const reading = device.photos.filter((photo) => photo.status === 'pending').length
  if (reading > 0) return <StatusChip tone="information">Reading {reading} photo{reading === 1 ? '' : 's'}…</StatusChip>
  const failed = device.photos.filter((photo) => photo.status === 'failed').length
  if (failed > 0) return <StatusChip tone="danger">{failed} photo{failed === 1 ? '' : 's'} not read</StatusChip>
  const open = device.fields_needing_review.length
  return open > 0 ? (
    <StatusChip tone="warning">{open} to review</StatusChip>
  ) : (
    <StatusChip tone="information">Ready to approve</StatusChip>
  )
}

/** A panel and its devices. Each device is one card to tap; the last tile adds another device. */
export default function PanelCard({ orderNo, panel, busy, onAddDevice, onMarkEmpty }: Props) {
  return (
    <section className="panel" id={`panel-${panel.number}`} aria-label={`Panel ${panel.number}`}>
      <header className="panel__header">
        <h2 className="panel__title">Panel {panel.number}</h2>
        {panelStatus(panel)}
        {!panel.no_devices && panel.devices.length === 0 && (
          <IxButton variant="subtle-tertiary" className="panel__aside" disabled={busy} onClick={onMarkEmpty}>
            Mark as having no devices
          </IxButton>
        )}
      </header>

      {!panel.no_devices && (
        <ul className="device-grid">
          {panel.devices.map((device, index) => {
            const cover = device.photos.find((photo) => photo.status === 'read') ?? device.photos[0]
            return (
              <li key={device.id}>
                <Link to={`/orders/${orderNo}/devices/${device.id}`} className="device-card">
                  <span className="device-card__thumb">
                    {cover ? (
                      <AuthImage src={cover.url} alt="" className="device-card__image" />
                    ) : (
                      <IxIcon name={iconPhotoCamera} size="24" />
                    )}
                  </span>
                  <span className="device-card__text">
                    <span className="device-card__title">
                      {DEVICE_TYPE_LABEL[device.device_type]} {index + 1}
                    </span>
                    {deviceIdentity(device).length > 0 && (
                      <span className="device-card__identity mono">{deviceIdentity(device)[0]}</span>
                    )}
                    <span className="muted small">
                      {device.photos.length} photo{device.photos.length === 1 ? '' : 's'}
                    </span>
                    {deviceStatus(device)}
                  </span>
                </Link>
              </li>
            )
          })}
          <li>
            <button type="button" className="device-card device-card--add" disabled={busy} onClick={onAddDevice}>
              <IxIcon name={iconPlus} size="20" />
              Add circuit breaker
            </button>
          </li>
        </ul>
      )}
    </section>
  )
}
