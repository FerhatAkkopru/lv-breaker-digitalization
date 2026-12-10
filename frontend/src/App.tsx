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
import OrdersPage from './orders/OrdersPage'
import SignIn from './session/SignIn'
import { useSession } from './session/session'

addIcons({ iconList })

export default function App() {
  const { user, signOut } = useSession()

  if (!user) return <SignIn />

  return (
    <IxApplication>
      <IxApplicationHeader name="LV Breaker Digitalization">
        <IxAvatar username={user}>
          <IxDropdownItem label="Sign out" onClick={signOut} />
        </IxAvatar>
      </IxApplicationHeader>
      <IxMenu>
        <IxMenuItem icon={iconList} active>
          Orders
        </IxMenuItem>
      </IxMenu>
      <IxContent>
        <OrdersPage />
      </IxContent>
    </IxApplication>
  )
}
