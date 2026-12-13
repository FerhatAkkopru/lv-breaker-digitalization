import { useEffect, useState } from 'react'
import { useLocation, useNavigate, useParams } from 'react-router'
import { iconPlus } from '@siemens/ix-icons/icons'
import { IxButton, IxEmptyState, IxNumberInput, IxSpinner } from '@siemens/ix-react'
import type { Order } from '../api/client'
import ChangeError from '../common/ChangeError'
import ErrorBar from '../common/ErrorBar'
import HistoryList from '../common/HistoryList'
import { changedBy, localTime } from '../common/format'
import PageHeader from '../common/PageHeader'
import StatusChip from '../common/StatusChip'
import { DEVICE_TYPE_LABEL } from './labels'
import PanelCard from './PanelCard'
import ReportMenu from './ReportMenu'
import { useOrder, useOrderChange } from './queries'

/** What each device of the order is called on screen, e.g. "Panel 1 · Circuit breaker 2". */
function deviceNames(order: Order): Map<string, string> {
  return new Map(
    order.panels.flatMap((panel) =>
      panel.devices.map(
        (device, index) =>
          [device.id, `Panel ${panel.number} · ${DEVICE_TYPE_LABEL[device.device_type]} ${index + 1}`] as const,
      ),
    ),
  )
}

export default function OrderPage() {
  const { orderNo = '' } = useParams()
  const { hash } = useLocation()
  const navigate = useNavigate()
  const order = useOrder(orderNo)

  const addPanel = useOrderChange(orderNo, (api, etag, number: number) => api.addPanel(orderNo, etag, number))
  const markEmpty = useOrderChange(orderNo, (api, etag, number: number) => api.markPanelEmpty(orderNo, etag, number))
  const addDevice = useOrderChange(orderNo, (api, etag, panel: number) =>
    api.addDevice(orderNo, etag, panel, 'circuit_breaker'),
  )
  const removePanel = useOrderChange(orderNo, (api, etag, number: number) => api.removePanel(orderNo, etag, number))
  const changes = [addPanel, markEmpty, addDevice, removePanel]
  const busy = changes.some((change) => change.isPending)
  const changeError = changes.find((change) => change.error)?.error

  const [addingPanel, setAddingPanel] = useState(false)
  const [reportError, setReportError] = useState<unknown>(null)
  const [panelNumber, setPanelNumber] = useState<number | undefined>(undefined)

  const data = order.data?.data

  // Coming back from a device (Panel 2 in its breadcrumb) scrolls to that panel.
  useEffect(() => {
    if (data && hash) document.getElementById(hash.slice(1))?.scrollIntoView({ block: 'start' })
  }, [data, hash])

  function start<Input>(change: { mutate: (input: Input, options?: { onSuccess?: () => void }) => void }, input: Input) {
    changes.forEach((other) => other.reset())
    change.mutate(input)
  }

  /** A new device goes straight to its own page, where its photos are taken. */
  function addDeviceTo(panel: number) {
    changes.forEach((other) => other.reset())
    addDevice.mutate(panel, { onSuccess: (result) => navigate(`/orders/${orderNo}/devices/${result.deviceId}`) })
  }

  function reload() {
    changes.forEach((change) => change.reset())
    void order.refetch()
  }

  const nextPanel = data ? Math.max(0, ...data.panels.map((panel) => panel.number)) + 1 : 1
  const devices = data?.panels.flatMap((panel) => panel.devices) ?? []
  const approved = devices.filter((device) => device.status === 'approved').length

  return (
    <>
      <PageHeader
        title={`Order ${orderNo}`}
        back="/orders"
        crumbs={[{ label: 'Orders', to: '/orders' }]}
        status={
          data &&
          (data.is_ready_for_report ? (
            <StatusChip tone="success">Ready for report</StatusChip>
          ) : data.panels.length > 0 ? (
            <StatusChip tone="neutral">
              {data.incomplete_panels.length} of {data.panels.length} panels open
            </StatusChip>
          ) : null)
        }
        subtitle={
          data && (
            <>
              {[data.customer, data.cubicle_type].filter(Boolean).join(' · ')}
              {devices.length > 0 && ` · ${approved}/${devices.length} devices approved`}
              {data.last_changed_at && (
                <span className="hide-narrow">
                  {' '}
                  · last change by {changedBy(data.last_changed_by)}, {localTime(data.last_changed_at)}
                </span>
              )}
            </>
          )
        }
        actions={
          data && (
            <>
              <ReportMenu order={data} onError={setReportError} />
              {!addingPanel && (
                <IxButton icon={iconPlus} variant="secondary" onClick={() => setAddingPanel(true)}>
                  Panel
                </IxButton>
              )}
            </>
          )
        }
      />

      <div className="page">
        {order.isPending && <IxSpinner />}
        <ErrorBar error={order.error} />
        <ChangeError error={changeError} onReload={reload} />
        <ErrorBar error={reportError} />

        {data && (
          <>
            {addingPanel && (
              <form
                className="inline-form"
                onSubmit={(event) => {
                  event.preventDefault()
                  changes.forEach((other) => other.reset())
                  addPanel.mutate(panelNumber ?? nextPanel, {
                    onSuccess: () => {
                      setAddingPanel(false)
                      setPanelNumber(undefined)
                    },
                  })
                }}
              >
                <IxNumberInput
                  label="Panel number"
                  min={1}
                  max={9999}
                  value={panelNumber ?? nextPanel}
                  onValueChange={(event) => setPanelNumber(event.detail ?? undefined)}
                />
                <div className="inline-form__actions">
                  <IxButton variant="subtle-primary" type="button" onClick={() => setAddingPanel(false)}>
                    Cancel
                  </IxButton>
                  <IxButton type="submit" disabled={busy}>
                    Add panel
                  </IxButton>
                </div>
              </form>
            )}

            {data.panels.length === 0 && !addingPanel && (
              <IxEmptyState
                header="No panels yet"
                description="Add the panels of this order, then their devices."
                action={`Add panel ${nextPanel}`}
                onActionClick={() => start(addPanel, nextPanel)}
              />
            )}

            {data.panels.map((panel) => (
              <PanelCard
                key={panel.number}
                orderNo={orderNo}
                panel={panel}
                busy={busy}
                onAddDevice={() => addDeviceTo(panel.number)}
                onMarkEmpty={() => start(markEmpty, panel.number)}
                onRemove={() => start(removePanel, panel.number)}
              />
            ))}
            <HistoryList orderNo={orderNo} version={data.version} devices={deviceNames(data)} />
          </>
        )}
      </div>
    </>
  )
}
