import { IxContentHeader, IxEmptyState } from '@siemens/ix-react'

export default function NotFound() {
  return (
    <>
      <IxContentHeader slot="header" headerTitle="Not found" />
      <IxEmptyState header="This page does not exist" description="Use the menu to go back to the orders." />
    </>
  )
}
