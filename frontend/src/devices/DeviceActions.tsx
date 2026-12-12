import { IxButton } from '@siemens/ix-react'
import type { Device } from '../api/client'

interface Props {
  device: Device
  /** Photos of this device the reading worker has not finished yet. */
  waiting: number
  busy: boolean
  onApprove: () => void
  onReopen: () => void
}

/**
 * Approve a draft device, or reopen an approved one. The button says beforehand why approving is not
 * possible yet; the backend checks the same rules again (409), because the screen may be outdated.
 */
export default function DeviceActions({ device, waiting, busy, onApprove, onReopen }: Props) {
  if (device.status === 'approved') {
    return (
      <div className="device-actions">
        <IxButton variant="subtle-primary" disabled={busy} onClick={onReopen}>
          Reopen
        </IxButton>
      </div>
    )
  }

  const open = device.fields_needing_review.length
  const blocker =
    waiting > 0
      ? `Wait until ${waiting === 1 ? 'the photo is' : `all ${waiting} photos are`} read`
      : device.photos.length === 0
        ? 'Upload photos of the labels first'
        : open > 0
          ? `${open} ${open === 1 ? 'field needs' : 'fields need'} review`
          : null

  return (
    <div className="device-actions">
      {blocker && <span className="muted">{blocker}</span>}
      <IxButton disabled={busy || blocker !== null} onClick={onApprove}>
        Approve device
      </IxButton>
    </div>
  )
}
