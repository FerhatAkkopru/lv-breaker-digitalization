import { Link } from 'react-router'
import { addIcons } from '@siemens/ix-icons'
import { iconChevronRightSmall } from '@siemens/ix-icons/icons'
import { IxIcon } from '@siemens/ix-react'
import type { OrderSummary } from '../api/client'
import { changedBy, localTime } from '../common/format'

addIcons({ iconChevronRightSmall })

/**
 * The orders as rows that open on a tap. On a wide screen the details sit in columns; on a phone the
 * same row folds into two lines.
 */
export default function OrderTable({ orders }: { orders: OrderSummary[] }) {
  return (
    <ul className="order-list" aria-label="Orders">
      {orders.map((order) => {
        const share = order.device_count ? order.approved_device_count / order.device_count : 0
        return (
          <li key={order.order_no}>
            <Link to={`/orders/${order.order_no}`} className="order-row">
              <span className="order-row__main">
                <span className="order-row__number mono">{order.order_no}</span>
                <span className="order-row__customer">
                  {[order.customer, order.cubicle_type].filter(Boolean).join(' · ') || (
                    <span className="muted">No customer</span>
                  )}
                </span>
              </span>
              <span className="order-row__progress">
                <span className="progress-line__bar">
                  <span style={{ width: `${share * 100}%` }} />
                </span>
                <span className="small">
                  {order.approved_device_count}/{order.device_count} devices · {order.panel_count} panel
                  {order.panel_count === 1 ? '' : 's'}
                </span>
              </span>
              <span className="order-row__changed muted small">
                {order.last_changed_by ? `${changedBy(order.last_changed_by)} · ` : ''}
                {localTime(order.last_changed_at)}
              </span>
              <IxIcon name={iconChevronRightSmall} size="16" className="order-row__chevron" />
            </Link>
          </li>
        )
      })}
    </ul>
  )
}
