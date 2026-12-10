import { Link } from 'react-router'
import { IxButton, IxPill } from '@siemens/ix-react'
import type { Device, Panel } from '../api/client'
import { DEVICE_TYPE_LABEL } from './labels'

interface Props {
  orderNo: string
  panel: Panel
  busy: boolean
  onAddDevice: () => void
  onMarkEmpty: () => void
}

function panelStatus(panel: Panel) {
  if (panel.no_devices) return <IxPill variant="neutral">No devices</IxPill>
  if (panel.is_complete) return <IxPill variant="success">Complete</IxPill>
  return <IxPill variant="warning">Open</IxPill>
}

function deviceStatus(device: Device) {
  if (device.status === 'approved') return <IxPill variant="success">Approved by {device.approved_by}</IxPill>
  if (device.photos.length === 0) return <IxPill variant="neutral">No photos yet</IxPill>
  const reading = device.photos.filter((photo) => photo.status === 'pending').length
  if (reading > 0) return <IxPill variant="information">Reading {reading} photo{reading === 1 ? '' : 's'}…</IxPill>
  const failed = device.photos.filter((photo) => photo.status === 'failed').length
  if (failed > 0) return <IxPill variant="danger">{failed} photo{failed === 1 ? '' : 's'} not read</IxPill>
  const open = device.fields_needing_review.length
  return open > 0 ? (
    <IxPill variant="warning">{open} to review</IxPill>
  ) : (
    <IxPill variant="information">Ready to approve</IxPill>
  )
}

export default function PanelCard({ orderNo, panel, busy, onAddDevice, onMarkEmpty }: Props) {
  return (
    <section className="card panel" aria-label={`Panel ${panel.number}`}>
      <header className="panel__header">
        <h3 className="panel__title">Panel {panel.number}</h3>
        {panelStatus(panel)}
        <div className="panel__actions">
          {!panel.no_devices && (
            <IxButton variant="subtle-primary" disabled={busy} onClick={onAddDevice}>
              Add circuit breaker
            </IxButton>
          )}
          {!panel.no_devices && panel.devices.length === 0 && (
            <IxButton variant="subtle-primary" disabled={busy} onClick={onMarkEmpty}>
              No devices in this panel
            </IxButton>
          )}
        </div>
      </header>

      {panel.devices.length > 0 && (
        <ul className="device-list">
          {panel.devices.map((device, index) => (
            <li key={device.id} className="device-list__item">
              <Link to={`/orders/${orderNo}/devices/${device.id}`} className="device-list__link">
                {DEVICE_TYPE_LABEL[device.device_type]} {index + 1}
              </Link>
              <span className="muted">
                {device.photos.length} photo{device.photos.length === 1 ? '' : 's'}
              </span>
              {deviceStatus(device)}
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
