import { addIcons } from '@siemens/ix-icons'
import { iconList } from '@siemens/ix-icons/icons'
import {
  IxApplication,
  IxApplicationHeader,
  IxContent,
  IxContentHeader,
  IxEmptyState,
  IxMenu,
  IxMenuItem,
} from '@siemens/ix-react'

addIcons({ iconList })

export default function App() {
  return (
    <IxApplication>
      <IxApplicationHeader name="LV Breaker Digitalization" />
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
