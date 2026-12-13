import { useSearchParams } from 'react-router'
import { IxInput, IxSelect, IxSelectItem } from '@siemens/ix-react'
import type { DeviceType } from '../api/client'
import PageHeader from '../common/PageHeader'
import DeviceResults from './DeviceResults'
import { DEVICE_TYPE_LABEL, DEVICE_TYPES } from './labels'
import OrderTable from './OrderTable'
import { asksForDevices, useOrder, useOrderList } from './queries'

/**
 * Finding saved data again (brief 4.5), down the hierarchy the data is kept in (4.4): an order, one of its
 * panels, a device type; and text in an ID number, MLFB, serial number or yellow label, in every order or the
 * chosen one. An order alone lists all its panels' devices with their values. A panel is chosen only within
 * its order: every order has its own panel 3. The criteria live in the address, so coming back from a device
 * shows the same results.
 */
export default function SearchPage() {
  const [params, setParams] = useSearchParams()
  const text = params.get('q') ?? ''
  const orderNo = params.get('order') ?? undefined
  const deviceType = (params.get('type') as DeviceType | null) ?? undefined
  const panelParam = Number(params.get('panel'))
  const panel = orderNo && Number.isInteger(panelParam) && panelParam > 0 ? panelParam : undefined
  const criteria = { text, orderNo, panel, deviceType }

  function change(values: Record<string, string | undefined>) {
    setParams(
      (current) => {
        const next = new URLSearchParams(current)
        Object.entries(values).forEach(([name, value]) => (value ? next.set(name, value) : next.delete(name)))
        return next
      },
      { replace: true }, // choosing is not a step to go back through
    )
  }

  const orders = useOrderList()
  const chosenOrder = useOrder(orderNo ?? '', orderNo !== undefined)
  const panels = chosenOrder.data?.data.panels.map((p) => p.number) ?? []

  const needle = text.trim().toLowerCase()
  const matchingOrders =
    needle && !orderNo
      ? (orders.data ?? []).filter((order) =>
          [order.order_no, order.customer, order.cubicle_type].some((field) => field?.toLowerCase().includes(needle)),
        )
      : []

  return (
    <>
      <PageHeader title="Search" />
      <div className="page">
        <div className="search-row">
          <IxSelect
            className="search-row__order"
            aria-label="Order"
            i18nPlaceholder="Any order"
            i18nSelectListHeader="Orders"
            i18nNoMatches="No such order"
            allowClear
            value={orderNo ?? ''}
            // another order has other panels: the panel chosen goes
            onValueChange={(event) => change({ order: (event.detail as string) || undefined, panel: undefined })}
          >
            {(orders.data ?? []).map((order) => (
              <IxSelectItem
                key={order.order_no}
                label={order.customer ? `${order.order_no} · ${order.customer}` : order.order_no}
                value={order.order_no}
              />
            ))}
          </IxSelect>
          {orderNo ? (
            <IxSelect
              key={orderNo} // a new list for another order's panels
              className="search-row__panel"
              aria-label="Panel of the order"
              i18nPlaceholder="Any panel"
              i18nSelectListHeader={`Panels of ${orderNo}`}
              allowClear
              value={panel === undefined ? '' : String(panel)}
              onValueChange={(event) => change({ panel: (event.detail as string) || undefined })}
            >
              {panels.map((number) => (
                <IxSelectItem key={number} label={`Panel ${number}`} value={String(number)} />
              ))}
            </IxSelect>
          ) : (
            // a panel number means something only within its order (every order has its own panel 3)
            <IxInput className="search-row__panel" aria-label="Panel" placeholder="Panel: choose an order" disabled />
          )}
          <IxSelect
            className="search-row__type"
            aria-label="Device type"
            i18nPlaceholder="Any device type"
            i18nSelectListHeader="Device types"
            allowClear
            value={deviceType ?? ''}
            onValueChange={(event) => change({ type: (event.detail as string) || undefined })}
          >
            {DEVICE_TYPES.map((type) => (
              <IxSelectItem key={type} label={DEVICE_TYPE_LABEL[type]} value={type} />
            ))}
          </IxSelect>
        </div>
        <IxInput
          className="search"
          placeholder={
            orderNo
              ? "In this order: a device's ID, MLFB, serial number or yellow label"
              : "Order number or customer, or a device's ID, MLFB, serial number or yellow label"
          }
          aria-label="Search"
          value={text}
          onValueChange={(event) => change({ q: event.detail })}
        />

        {!needle && !asksForDevices(criteria) && (
          <p className="muted">
            Choose an order to list all its panels and devices, then a panel or a device type to narrow them down.
            Or type part of a serial number, ID number, MLFB or yellow label to find a device in every order.
          </p>
        )}

        {matchingOrders.length > 0 && (
          <section aria-label="Orders found">
            <h2 className="section-title">Orders</h2>
            <OrderTable orders={matchingOrders} />
          </section>
        )}
        <DeviceResults criteria={criteria} />
      </div>
    </>
  )
}
