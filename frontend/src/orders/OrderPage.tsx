import { useState } from 'react'
import { useNavigate, useParams } from 'react-router'
import { IxButton, IxContentHeader, IxEmptyState, IxNumberInput, IxPill, IxSpinner } from '@siemens/ix-react'
import ChangeError from '../common/ChangeError'
import ErrorBar from '../common/ErrorBar'
import { localTime } from '../common/format'
import PanelCard from './PanelCard'
import { useOrder, useOrderChange } from './queries'

export default function OrderPage() {
  const { orderNo = '' } = useParams()
  const navigate = useNavigate()
  const order = useOrder(orderNo)

  const addPanel = useOrderChange(orderNo, (api, etag, number: number) => api.addPanel(orderNo, etag, number))
  const markEmpty = useOrderChange(orderNo, (api, etag, number: number) => api.markPanelEmpty(orderNo, etag, number))
  const addDevice = useOrderChange(orderNo, (api, etag, panel: number) =>
    api.addDevice(orderNo, etag, panel, 'circuit_breaker'),
  )
  const changes = [addPanel, markEmpty, addDevice]
  const busy = changes.some((change) => change.isPending)
  const changeError = changes.find((change) => change.error)?.error

  const [panelNumber, setPanelNumber] = useState<number | undefined>(undefined)

  /** Start a change; an older error message is cleared so only the latest one shows. */
  function start<Input>(change: { mutate: (input: Input) => void }, input: Input) {
    changes.forEach((other) => other.reset())
    change.mutate(input)
  }

  /** A new device goes straight to its own page, where its photos are uploaded. */
  function addDeviceTo(panel: number) {
    changes.forEach((other) => other.reset())
    addDevice.mutate(panel, { onSuccess: (result) => navigate(`/orders/${orderNo}/devices/${result.deviceId}`) })
  }

  function reload() {
    changes.forEach((change) => change.reset())
    void order.refetch()
  }

  const data = order.data?.data
  const nextPanel = data ? Math.max(0, ...data.panels.map((panel) => panel.number)) + 1 : 1
  const subtitle = data ? [data.customer, data.cubicle_type].filter(Boolean).join(' · ') : undefined

  return (
    <>
      <IxContentHeader
        slot="header"
        headerTitle={`Order ${orderNo}`}
        headerSubtitle={subtitle}
        hasBackButton
        onBackButtonClick={() => navigate('/orders')}
      />

      <div className="page">
        {order.isPending && <IxSpinner />}
        <ErrorBar error={order.error} />
        <ChangeError error={changeError} onReload={reload} />

        {data && (
          <>
            <div className="order-summary">
              {data.is_ready_for_report ? (
                <IxPill variant="success">Ready for report</IxPill>
              ) : data.panels.length > 0 ? (
                <IxPill variant="warning">Open panels: {data.incomplete_panels.join(', ')}</IxPill>
              ) : null}
              {data.last_changed_at && (
                <span className="muted">
                  Last change: {data.last_changed_by ?? 'unknown'} · {localTime(data.last_changed_at)}
                </span>
              )}
            </div>

            <form
              className="card add-panel"
              onSubmit={(event) => {
                event.preventDefault()
                start(addPanel, panelNumber ?? nextPanel)
              }}
            >
              <IxNumberInput
                label="Panel number"
                min={1}
                max={9999}
                value={panelNumber ?? nextPanel}
                onValueChange={(event) => setPanelNumber(event.detail ?? undefined)}
              />
              <IxButton type="submit" disabled={busy}>
                Add panel
              </IxButton>
            </form>

            {data.panels.length === 0 && (
              <IxEmptyState header="No panels yet" description="Add the panels of this order, then their devices." />
            )}

            {data.panels.map((panel) => (
              <PanelCard
                key={panel.number}
                orderNo={orderNo}
                panel={panel}
                busy={busy}
                onAddDevice={() => addDeviceTo(panel.number)}
                onMarkEmpty={() => start(markEmpty, panel.number)}
              />
            ))}
          </>
        )}
      </div>
    </>
  )
}
