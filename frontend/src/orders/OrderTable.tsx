import { Link, useNavigate } from 'react-router'
import type { OrderSummary } from '../api/client'
import { localTime } from '../common/format'

export default function OrderTable({ orders }: { orders: OrderSummary[] }) {
  const navigate = useNavigate()
  return (
    <table className="data-table">
      <thead>
        <tr>
          <th scope="col">Order</th>
          <th scope="col">Customer</th>
          <th scope="col">Cubicle type</th>
          <th scope="col" className="number">Panels</th>
          <th scope="col" className="number">Approved devices</th>
          <th scope="col">Last change</th>
        </tr>
      </thead>
      <tbody>
        {orders.map((order) => (
          <tr key={order.order_no} className="clickable" onClick={() => navigate(`/orders/${order.order_no}`)}>
            <td className="mono">
              {/* The link keeps the row reachable with the keyboard; the row click is a convenience. */}
              <Link to={`/orders/${order.order_no}`} onClick={(event) => event.stopPropagation()}>
                {order.order_no}
              </Link>
            </td>
            <td>{order.customer}</td>
            <td>{order.cubicle_type}</td>
            <td className="number">{order.panel_count}</td>
            <td className="number">
              {order.approved_device_count} / {order.device_count}
            </td>
            <td className="muted">
              {order.last_changed_by
                ? `${order.last_changed_by} · ${localTime(order.last_changed_at)}`
                : localTime(order.last_changed_at)}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}
