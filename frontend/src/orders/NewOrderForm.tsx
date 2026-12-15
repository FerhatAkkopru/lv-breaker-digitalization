import { useState, type FormEvent } from 'react'
import { IxButton, IxInput, IxMessageBar, IxNumberInput } from '@siemens/ix-react'
import type { LabelValue } from '../api/client'
import ErrorBar from '../common/ErrorBar'
import { useAddPanelToOrder, useCreateOrder, useOrderList } from './queries'
import ReadFromLabel from './ReadFromLabel'
import { readNote } from './readNote'

const ORDER_NO = /^\d{10}$/ // the backend checks this too; here it only gives early feedback

/**
 * A new order, typed or read from a panel label photo. When the order exists already (the label of its next
 * panel was read, say), the form offers to add the label's panel to that order instead of failing.
 */
export default function NewOrderForm({ onDone }: { onDone: (orderNo: string | null) => void }) {
  const createOrder = useCreateOrder()
  const addPanel = useAddPanelToOrder()
  const orders = useOrderList()
  const [orderNo, setOrderNo] = useState('')
  const [customer, setCustomer] = useState('')
  const [cubicleType, setCubicleType] = useState('')
  const [read, setRead] = useState<LabelValue | null>(null) // the order number read from a label photo
  // The panel whose label it is: added with the order, so the label photo is taken once.
  const [firstPanel, setFirstPanel] = useState<number | undefined>(undefined)
  const [readPanel, setReadPanel] = useState<LabelValue | null>(null)

  const orderNoOk = ORDER_NO.test(orderNo.trim())
  const note = readNote(read, orderNo)
  const keptAsRead = read !== null && read.value === orderNo.trim()
  const panelNote = readNote(readPanel, firstPanel === undefined ? '' : String(firstPanel))
  const panelKeptAsRead = readPanel !== null && readPanel.value === String(firstPanel)
  const existing = orderNoOk ? orders.data?.find((order) => order.order_no === orderNo.trim()) : undefined

  function submit(event: FormEvent) {
    event.preventDefault()
    if (!orderNoOk || existing) return
    createOrder.mutate(
      {
        order_no: orderNo.trim(),
        customer: customer.trim(),
        cubicle_type: cubicleType.trim(),
        from_label_photo: keptAsRead,
        first_panel: firstPanel ?? null,
        first_panel_from_label_photo: panelKeptAsRead,
      },
      { onSuccess: (created) => onDone(created.data.order_no) },
    )
  }

  function addToExisting(orderNo: string, number: number) {
    addPanel.mutate(
      { orderNo, number, fromLabelPhoto: panelKeptAsRead },
      { onSuccess: (changed) => onDone(changed.data.order_no) },
    )
  }

  return (
    <form className="inline-form new-order" onSubmit={submit}>
      <ReadFromLabel
        onRead={(label) => {
          setRead(label.order_no ?? null)
          if (label.order_no) setOrderNo(label.order_no.value)
          setReadPanel(label.panel_number ?? null)
          if (label.panel_number) setFirstPanel(Number(label.panel_number.value))
        }}
      />
      <div className="new-order__fields">
        <IxInput
          label="Order number"
          value={orderNo}
          required
          placeholder="10 digits"
          helperText="10 digits, as on the panel label"
          invalidText="An order number has 10 digits."
          {...note}
          className={orderNo && !orderNoOk ? 'ix-invalid' : note.className}
          onValueChange={(event) => setOrderNo(event.detail)}
        />
        <IxInput label="Customer" value={customer} onValueChange={(event) => setCustomer(event.detail)} />
        <IxInput label="Cubicle type" value={cubicleType} onValueChange={(event) => setCubicleType(event.detail)} />
        <IxNumberInput
          label="First panel"
          min={1}
          max={9999}
          value={firstPanel}
          helperText="Optional: the panel of this label, added with the order"
          {...panelNote}
          onValueChange={(event) => setFirstPanel(event.detail ?? undefined)}
        />
      </div>
      {existing && (
        <IxMessageBar type="information" persistent className="new-order__exists">
          Order {existing.order_no} exists already.{' '}
          {firstPanel === undefined
            ? 'Open it, or change the order number.'
            : `Add panel ${firstPanel} to it, or change the order number.`}
        </IxMessageBar>
      )}
      <ErrorBar error={createOrder.error ?? addPanel.error} />
      <div className="inline-form__actions">
        <IxButton variant="subtle-primary" type="button" onClick={() => onDone(null)}>
          Cancel
        </IxButton>
        {!existing && (
          <IxButton type="submit" disabled={!orderNoOk || createOrder.isPending}>
            Create order
          </IxButton>
        )}
        {existing && firstPanel === undefined && (
          <IxButton type="button" onClick={() => onDone(existing.order_no)}>
            Open order {existing.order_no}
          </IxButton>
        )}
        {existing && firstPanel !== undefined && (
          <IxButton
            type="button"
            disabled={addPanel.isPending}
            onClick={() => addToExisting(existing.order_no, firstPanel)}
          >
            Add panel {firstPanel} to {existing.order_no}
          </IxButton>
        )}
      </div>
    </form>
  )
}
