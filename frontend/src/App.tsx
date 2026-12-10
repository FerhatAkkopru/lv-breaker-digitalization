import { Navigate, Route, Routes, useLocation, useNavigate } from 'react-router'
import { addIcons } from '@siemens/ix-icons'
import { iconList } from '@siemens/ix-icons/icons'
import {
  IxApplication,
  IxApplicationHeader,
  IxAvatar,
  IxContent,
  IxDropdownItem,
  IxMenu,
  IxMenuItem,
} from '@siemens/ix-react'
import NotFound from './common/NotFound'
import DevicePage from './devices/DevicePage'
import OrderPage from './orders/OrderPage'
import OrdersPage from './orders/OrdersPage'
import SignIn from './session/SignIn'
import { useSession } from './session/session'

addIcons({ iconList })

export default function App() {
  const { user, signOut } = useSession()
  const navigate = useNavigate()
  const { pathname } = useLocation()

  if (!user) return <SignIn />

  return (
    <IxApplication>
      <IxApplicationHeader name="LV Breaker Digitalization">
        <IxAvatar username={user}>
          <IxDropdownItem label="Sign out" onClick={signOut} />
        </IxAvatar>
      </IxApplicationHeader>
      <IxMenu>
        <IxMenuItem icon={iconList} active={pathname.startsWith('/orders')} onClick={() => navigate('/orders')}>
          Orders
        </IxMenuItem>
      </IxMenu>
      <IxContent>
        <Routes>
          <Route path="/" element={<Navigate to="/orders" replace />} />
          <Route path="/orders" element={<OrdersPage />} />
          <Route path="/orders/:orderNo" element={<OrderPage />} />
          <Route path="/orders/:orderNo/devices/:deviceId" element={<DevicePage />} />
          <Route path="*" element={<NotFound />} />
        </Routes>
      </IxContent>
    </IxApplication>
  )
}
