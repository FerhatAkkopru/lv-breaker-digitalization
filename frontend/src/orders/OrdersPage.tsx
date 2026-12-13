import { useState } from 'react'
import { useNavigate } from 'react-router'
import { addIcons } from '@siemens/ix-icons'
import { iconPlus } from '@siemens/ix-icons/icons'
import { IxButton, IxEmptyState, IxInput, IxSpinner } from '@siemens/ix-react'
import ErrorBar from '../common/ErrorBar'
import PageHeader from '../common/PageHeader'
import NewOrderForm from './NewOrderForm'
import DeviceResults from './DeviceResults'
import OrderTable from './OrderTable'
import { useOrderList } from './queries'

addIcons({ iconPlus })

export default function OrdersPage() {
  const orders = useOrderList()
  const [creating, setCreating] = useState(false)
  const [search, setSearch] = useState('')
  const navigate = useNavigate()

  function done(createdOrderNo: string | null) {
    setCreating(false)
    if (createdOrderNo) navigate(`/orders/${createdOrderNo}`)
  }

  // Orders are few enough to filter here; breakers are searched on the server (DeviceResults).
  const needle = search.trim().toLowerCase()
  const shown = (orders.data ?? []).filter(
    (order) =>
      !needle ||
      [order.order_no, order.customer, order.cubicle_type].some((text) => text?.toLowerCase().includes(needle)),
  )

  return (
    <>
      <PageHeader
        title="Orders"
        actions={
          !creating && (
            <IxButton icon={iconPlus} onClick={() => setCreating(true)}>
              New order
            </IxButton>
          )
        }
      />

      <div className="page">
        {creating && <NewOrderForm onDone={done} />}

        {orders.isPending && <IxSpinner />}
        <ErrorBar error={orders.error} />

        {orders.data?.length === 0 && !creating && (
          <IxEmptyState
            header="No orders yet"
            description="Create the first order to start adding panels and devices."
            action="New order"
            onActionClick={() => setCreating(true)}
          />
        )}

        {orders.data && orders.data.length > 0 && (
          <>
            <IxInput
              className="search"
              placeholder="Search orders, or a breaker by ID / MLFB"
              aria-label="Search orders"
              value={search}
              onValueChange={(event) => setSearch(event.detail)}
            />
            {shown.length > 0 ? (
              <OrderTable orders={shown} />
            ) : (
              <p className="muted">No order matches “{search.trim()}”.</p>
            )}
            <DeviceResults text={search} />
          </>
        )}
      </div>
    </>
  )
}
