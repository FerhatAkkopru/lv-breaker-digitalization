import { useState, type FormEvent } from 'react'
import { IxButton, IxInput } from '@siemens/ix-react'
import ErrorBar from '../common/ErrorBar'
import { useCreateOrder } from './queries'

const ORDER_NO = /^\d{10}$/ // the backend checks this too; here it only gives early feedback

export default function NewOrderForm({ onDone }: { onDone: (orderNo: string | null) => void }) {
  const createOrder = useCreateOrder()
  const [orderNo, setOrderNo] = useState('')
  const [customer, setCustomer] = useState('')
  const [cubicleType, setCubicleType] = useState('')

  const orderNoOk = ORDER_NO.test(orderNo.trim())

  function submit(event: FormEvent) {
    event.preventDefault()
    if (!orderNoOk) return
    createOrder.mutate(
      { order_no: orderNo.trim(), customer: customer.trim(), cubicle_type: cubicleType.trim() },
      { onSuccess: (created) => onDone(created.data.order_no) },
    )
  }

  return (
    <form className="inline-form new-order" onSubmit={submit}>
      <div className="new-order__fields">
        <IxInput
          label="Order number"
          value={orderNo}
          required
          placeholder="10 digits"
          helperText="10 digits, as on the panel label"
          invalidText="An order number has 10 digits."
          className={orderNo && !orderNoOk ? 'ix-invalid' : undefined}
          onValueChange={(event) => setOrderNo(event.detail)}
        />
        <IxInput label="Customer" value={customer} onValueChange={(event) => setCustomer(event.detail)} />
        <IxInput label="Cubicle type" value={cubicleType} onValueChange={(event) => setCubicleType(event.detail)} />
      </div>
      <ErrorBar error={createOrder.error} />
      <div className="inline-form__actions">
        <IxButton variant="subtle-primary" type="button" onClick={() => onDone(null)}>
          Cancel
        </IxButton>
        <IxButton type="submit" disabled={!orderNoOk || createOrder.isPending}>
          Create order
        </IxButton>
      </div>
    </form>
  )
}
