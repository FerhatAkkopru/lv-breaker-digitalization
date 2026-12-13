import { Navigate, Route, Routes, useLocation, useNavigate } from 'react-router'
import { iconList, iconSearch } from '@siemens/ix-icons/icons'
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
import ThemeToggle from './common/ThemeToggle'
import { useTheme } from './common/theme'
import { useMediaQuery } from './common/useMediaQuery'
import DevicePage from './devices/DevicePage'
import OrderPage from './orders/OrderPage'
import OrdersPage from './orders/OrdersPage'
import SearchPage from './orders/SearchPage'
import SignIn from './session/SignIn'
import { useSession } from './session/session'

export default function App() {
  const { user, signOut } = useSession()
  const navigate = useNavigate()
  const { pathname } = useLocation()
  const { theme, toggle } = useTheme()
  // On a phone the header has room for the avatar only; the theme switch moves into its menu.
  const roomy = useMediaQuery('(min-width: 40rem)')

  if (!user) return <SignIn />

  return (
    // Phone: the menu hides behind the burger button. Tablet: a slim icon rail. Desktop: the full menu.
    <IxApplication breakpoints={['sm', 'md', 'lg']}>
      <IxApplicationHeader name="LV Breaker Digitalization">
        {roomy && <ThemeToggle />}
        <IxAvatar username={user}>
          {!roomy && (
            <IxDropdownItem label={theme === 'dark' ? 'Light theme' : 'Dark theme'} onClick={toggle} />
          )}
          <IxDropdownItem label="Sign out" onClick={signOut} />
        </IxAvatar>
      </IxApplicationHeader>
      <IxMenu>
        <IxMenuItem icon={iconList} active={pathname.startsWith('/orders')} onClick={() => navigate('/orders')}>
          Orders
        </IxMenuItem>
        <IxMenuItem icon={iconSearch} active={pathname.startsWith('/search')} onClick={() => navigate('/search')}>
          Search
        </IxMenuItem>
      </IxMenu>
      <IxContent>
        <Routes>
          <Route path="/" element={<Navigate to="/orders" replace />} />
          <Route path="/orders" element={<OrdersPage />} />
          <Route path="/search" element={<SearchPage />} />
          <Route path="/orders/:orderNo" element={<OrderPage />} />
          <Route path="/orders/:orderNo/devices/:deviceId" element={<DevicePage />} />
          <Route path="*" element={<NotFound />} />
        </Routes>
      </IxContent>
    </IxApplication>
  )
}
