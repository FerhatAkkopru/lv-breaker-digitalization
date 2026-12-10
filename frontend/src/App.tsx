import { addIcons } from '@siemens/ix-icons'
import { iconList } from '@siemens/ix-icons/icons'
import {
  IxApplication,
  IxApplicationHeader,
  IxAvatar,
  IxContent,
  IxContentHeader,
  IxDropdownItem,
  IxEmptyState,
  IxMenu,
  IxMenuItem,
} from '@siemens/ix-react'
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
        <IxContentHeader slot="header" headerTitle="Orders" />
        <IxEmptyState header="No orders yet" description="The order list comes in the next step." />
      </IxContent>
    </IxApplication>
  )
}
