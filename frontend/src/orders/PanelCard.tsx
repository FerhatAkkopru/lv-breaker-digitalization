import { useState } from 'react'
import { Link } from 'react-router'
import { iconPhotoCamera, iconPlus, iconTrashcan } from '@siemens/ix-icons/icons'
import { IxButton, IxIcon, IxIconButton } from '@siemens/ix-react'
import type { Device, DeviceType, Panel } from '../api/client'
import AuthImage from '../common/AuthImage'
import ConfirmRow from '../common/ConfirmRow'
import StatusChip from '../common/StatusChip'
import { deviceIdentity } from '../devices/identity'
import { panelRemoveBlocker } from '../devices/removable'
import { DEVICE_TYPE_LABEL, DEVICE_TYPES, deviceTitle } from './labels'

interface Props {
  orderNo: string
  panel: Panel
  busy: boolean
  onAddDevice: (type: DeviceType) => void
  onMarkEmpty: () => void
  /** Removes the panel with its devices; asked once more before it happens. */
  onRemove: () => void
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
export default function PanelCard({ orderNo, panel, busy, onAddDevice, onMarkEmpty, onRemove }: Props) {
  const [asking, setAsking] = useState(false)
  const blocker = panelRemoveBlocker(panel)
  const count = panel.devices.length
  const what = count === 0 ? '' : ` with its ${count === 1 ? 'device' : `${count} devices`}, their photos and readings`

  return (
    <section className="panel" id={`panel-${panel.number}`} aria-label={`Panel ${panel.number}`}>
      <header className="panel__header">
        <h2 className="panel__title">Panel {panel.number}</h2>
        {panelStatus(panel)}
        <span className="panel__aside">
          {!panel.no_devices && panel.devices.length === 0 && (
            <IxButton variant="subtle-tertiary" disabled={busy} onClick={onMarkEmpty}>
              Mark as having no devices
            </IxButton>
          )}
          <IxIconButton
            icon={iconTrashcan}
            variant="subtle-tertiary"
            aria-label={`Remove panel ${panel.number}`}
            title={blocker ?? `Remove panel ${panel.number}`}
            disabled={busy || blocker !== null}
            onClick={() => setAsking(true)}
          />
        </span>
      </header>

      {asking && (
        <ConfirmRow
          message={`Remove panel ${panel.number}${what}?`}
          confirmLabel="Remove panel"
          busy={busy}
          onCancel={() => setAsking(false)}
          onConfirm={() => {
            setAsking(false)
            onRemove()
          }}
        />
      )}

      {!panel.no_devices && (
        <ul className="device-grid">
          {panel.devices.map((device) => {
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
                      {deviceTitle(panel.devices, device)}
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
          {/* one tile with a button per device type, so a panel with many types stays one row shorter */}
          <li className="device-card device-card--add device-card--choices" aria-label="Add a device">
            {DEVICE_TYPES.map((type) => (
              <button key={type} type="button" className="add-choice" disabled={busy} onClick={() => onAddDevice(type)}>
                <IxIcon name={iconPlus} size="16" />
                {DEVICE_TYPE_LABEL[type]}
              </button>
            ))}
          </li>
        </ul>
      )}
    </section>
  )
}
