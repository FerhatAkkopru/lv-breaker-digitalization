import { useState } from 'react'
import { useNavigate } from 'react-router'
import { addIcons } from '@siemens/ix-icons'
import { iconPlus } from '@siemens/ix-icons/icons'
import { IxButton, IxContentHeader, IxEmptyState, IxSpinner } from '@siemens/ix-react'
import ErrorBar from '../common/ErrorBar'
import NewOrderForm from './NewOrderForm'
import OrderTable from './OrderTable'
import { useOrderList } from './queries'

addIcons({ iconPlus })

export default function OrdersPage() {
  const orders = useOrderList()
  const [creating, setCreating] = useState(false)
  const navigate = useNavigate()

  function done(createdOrderNo: string | null) {
    setCreating(false)
    if (createdOrderNo) navigate(`/orders/${createdOrderNo}`)
  }

  return (
    <>
      <IxContentHeader slot="header" headerTitle="Orders">
        {!creating && (
          <IxButton icon={iconPlus} onClick={() => setCreating(true)}>
            New order
          </IxButton>
        )}
      </IxContentHeader>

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
        {orders.data && orders.data.length > 0 && <OrderTable orders={orders.data} />}
      </div>
    </>
  )
}
