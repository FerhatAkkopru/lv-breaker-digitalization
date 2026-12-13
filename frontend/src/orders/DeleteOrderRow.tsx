import { useState } from 'react'
import { IxButton, IxInput } from '@siemens/ix-react'
import type { Order } from '../api/client'

interface Props {
  order: Order
  busy: boolean
  onDelete: () => void
  onCancel: () => void
}

/**
 * Asks before an order is deleted, by having its number typed: a whole order, its photos and its history
 * cannot be brought back, so one click on the wrong order must not be enough.
 */
export default function DeleteOrderRow({ order, busy, onDelete, onCancel }: Props) {
  const [typed, setTyped] = useState('')
  const devices = order.panels.reduce((count, panel) => count + panel.devices.length, 0)
  const photos = order.panels.reduce(
    (count, panel) => count + panel.devices.reduce((sum, device) => sum + device.photos.length, 0),
    0,
  )
  const contents = [
    plural(order.panels.length, 'panel'),
    plural(devices, 'breaker'),
    plural(photos, 'photo'),
  ].filter(Boolean)

  return (
    <form
      className="confirm-row confirm-row--stacked"
      role="alert"
      onSubmit={(event) => {
        event.preventDefault()
        if (typed.trim() === order.order_no) onDelete()
      }}
    >
      <span>
        Delete order {order.order_no}
        {contents.length > 0 && ` with ${contents.join(', ')}`}? Its history goes too, and nothing can be brought
        back. Type the order number to confirm.
      </span>
      <IxInput
        label="Order number"
        value={typed}
        placeholder={order.order_no}
        onValueChange={(event) => setTyped(event.detail)}
      />
      <span className="confirm-row__actions">
        <IxButton variant="subtle-secondary" type="button" onClick={onCancel}>
          Cancel
        </IxButton>
        <IxButton variant="danger-primary" type="submit" disabled={busy || typed.trim() !== order.order_no}>
          Delete order
        </IxButton>
      </span>
    </form>
  )
}

function plural(count: number, noun: string): string | null {
  return count === 0 ? null : `${count} ${noun}${count === 1 ? '' : 's'}`
}
