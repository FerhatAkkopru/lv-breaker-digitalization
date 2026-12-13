import { useState, type FormEvent } from 'react'
import { IxButton, IxInput } from '@siemens/ix-react'
import type { Order, OrderDetails } from '../api/client'

interface Props {
  order: Order
  busy: boolean
  onSave: (details: OrderDetails) => void
  onCancel: () => void
}

/**
 * Corrects the customer and the cubicle type. The order number is the order's identity (links, report file
 * names, history), so it is shown but not editable: an order with a wrong number is deleted and created again.
 */
export default function OrderDetailsForm({ order, busy, onSave, onCancel }: Props) {
  const [customer, setCustomer] = useState(order.customer)
  const [cubicleType, setCubicleType] = useState(order.cubicle_type)
  const changed = customer.trim() !== order.customer || cubicleType.trim() !== order.cubicle_type

  function submit(event: FormEvent) {
    event.preventDefault()
    if (changed) onSave({ customer: customer.trim(), cubicle_type: cubicleType.trim() })
    else onCancel()
  }

  return (
    <form className="inline-form new-order" onSubmit={submit}>
      <div className="new-order__fields">
        <IxInput
          label="Order number"
          value={order.order_no}
          readonly
          helperText="Cannot change; delete the order if the number is wrong"
        />
        <IxInput label="Customer" value={customer} maxLength={200} onValueChange={(e) => setCustomer(e.detail)} />
        <IxInput
          label="Cubicle type"
          value={cubicleType}
          maxLength={100}
          onValueChange={(e) => setCubicleType(e.detail)}
        />
      </div>
      <div className="inline-form__actions">
        <IxButton variant="subtle-primary" type="button" onClick={onCancel}>
          Cancel
        </IxButton>
        <IxButton type="submit" disabled={busy || !changed}>
          Save
        </IxButton>
      </div>
    </form>
  )
}
