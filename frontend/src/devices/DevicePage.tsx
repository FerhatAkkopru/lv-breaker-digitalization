import { useEffect, useState } from 'react'
import { useNavigate, useParams, useSearchParams } from 'react-router'
import { iconTrashcan } from '@siemens/ix-icons/icons'
import { IxButton, IxEmptyState, IxIconButton, IxMessageBar, IxSpinner } from '@siemens/ix-react'
import { ApiError, type Device, type Field } from '../api/client'
import ChangeError from '../common/ChangeError'
import ConfirmRow from '../common/ConfirmRow'
import HistoryList from '../common/HistoryList'
import ErrorBar from '../common/ErrorBar'
import PageHeader from '../common/PageHeader'
import StatusChip from '../common/StatusChip'
import { useMediaQuery, WIDE } from '../common/useMediaQuery'
import { deviceTitle } from '../orders/labels'
import { useOrder, useOrderChange } from '../orders/queries'
import FieldList from './FieldList'
import DeviceWarnings from './DeviceWarnings'
import { deviceIdentity } from './identity'
import { removeBlocker } from './removable'
import FieldReview, { type Decision } from './FieldReview'
import PhotoStrip from './PhotoStrip'
import PhotoViewer from './PhotoViewer'
import SecondOpinionBar from './SecondOpinionBar'
import { useDelayedRemoval } from './useDelayedRemoval'

/** Why the device cannot be approved yet, in words; null when it can. The backend checks the same rules. */
function approveBlocker(device: Device, waiting: number, removing: number): string | null {
  const open = device.fields_needing_review.length
  if (removing > 0) return 'Wait until the removed photo is gone, or undo it'
  if (waiting > 0) return `Wait until ${waiting === 1 ? 'the photo is' : `all ${waiting} photos are`} read`
  if (device.photos.length === 0) return 'Add photos of the labels first'
  if (open > 0) return `${open} ${open === 1 ? 'field needs' : 'fields need'} your decision`
  return null
}

export default function DevicePage() {
  const { orderNo = '', deviceId = '' } = useParams()
  const [searchParams, setSearchParams] = useSearchParams()
  const wide = useMediaQuery(WIDE)
  const order = useOrder(orderNo)
  const [progress, setProgress] = useState<number | null>(null)
  const [sending, setSending] = useState(0)
  const [rejected, setRejected] = useState<string | null>(null)
  const [viewing, setViewing] = useState<number | null>(null)
  const [askingRemove, setAskingRemove] = useState(false)
  const navigate = useNavigate()

  const upload = useOrderChange(orderNo, (api, etag, { files, turns }: { files: File[]; turns: number[] }) =>
    api.uploadPhotos(orderNo, etag, deviceId, files, setProgress, turns),
  )
  const retry = useOrderChange(orderNo, (api, etag, photoId: string) =>
    api.retryPhoto(orderNo, etag, deviceId, photoId),
  )
  const remove = useOrderChange(orderNo, (api, etag, photoId: string) =>
    api.removePhoto(orderNo, etag, deviceId, photoId),
  )
  const confirm = useOrderChange(orderNo, (api, etag, input: Decision & { field: string }) =>
    api.confirmField(orderNo, etag, deviceId, input.field, input.value, input.acceptInvalidFormat),
  )
  const undo = useOrderChange(orderNo, (api, etag, field: string) =>
    api.undoConfirmation(orderNo, etag, deviceId, field),
  )
  const approve = useOrderChange(orderNo, (api, etag) => api.approveDevice(orderNo, etag, deviceId))
  const reopen = useOrderChange(orderNo, (api, etag) => api.reopenDevice(orderNo, etag, deviceId))
  const askAgain = useOrderChange(orderNo, (api, etag) => api.askSecondOpinion(orderNo, etag, deviceId))
  const removeDevice = useOrderChange(orderNo, (api, etag) => api.removeDevice(orderNo, etag, deviceId))
  const changes = [upload, retry, remove, confirm, undo, approve, reopen, askAgain, removeDevice]
  const removal = useDelayedRemoval((photoId) => remove.mutateAsync(photoId))
  // A value refused for its format is answered inside the field's panel, and an approval refused because of
  // open fields gets its own message below; everything else is shown as the usual error bar.
  const changeError = changes
    .map((change) => change.error)
    .find(
      (error) =>
        error && !(error instanceof ApiError && ['invalid_format', 'fields_need_review'].includes(error.code)),
    )
  const resetAll = () => changes.forEach((change) => change.reset())

  // Closing the page while files are still being sent would lose them; reading continues on the server.
  useEffect(() => {
    if (!upload.isPending) return
    const warn = (event: BeforeUnloadEvent) => event.preventDefault()
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [upload.isPending])

  const data = order.data?.data
  const panel = data?.panels.find((candidate) => candidate.devices.some((device) => device.id === deviceId))
  const index = panel?.devices.findIndex((device) => device.id === deviceId) ?? -1
  const device = panel?.devices[index]

  const title = device && panel ? deviceTitle(panel.devices, device) : 'Device'
  const crumbs = [
    { label: 'Orders', to: '/orders' },
    { label: `Order ${orderNo}`, to: `/orders/${orderNo}` },
    ...(panel ? [{ label: `Panel ${panel.number}`, to: `/orders/${orderNo}#panel-${panel.number}` }] : []),
  ]
  const waiting = device?.photos.filter((photo) => photo.status === 'pending').length ?? 0
  const read = device?.photos.filter((photo) => photo.status === 'read').length ?? 0

  // The chosen field lives in the address (?field=...), so a reload or a shared link opens the same field.
  // On a wide screen the first field that waits for a person is open by default; on a phone nothing is,
  // so the list stays short until a field is tapped.
  const fields = device?.fields ?? []
  const chosen = fields.find((field) => field.name === searchParams.get('field'))
  const selectedField = chosen ?? (wide ? (fields.find((f) => f.status === 'needs_review') ?? fields[0]) : undefined)
  const selectField = (name: string) => {
    confirm.reset()
    // tapping the open field on a phone closes it again
    if (!wide && name === chosen?.name) setSearchParams({}, { replace: true })
    else setSearchParams({ field: name }, { replace: true })
  }
  const decided = fields.filter((field) => field.status !== 'needs_review').length

  /** Approval refused because fields wait for a person: name them by their labels and open the first one. */
  const refusedFields =
    approve.error instanceof ApiError && approve.error.code === 'fields_need_review'
      ? ((approve.error.details?.fields as string[] | undefined) ?? [])
      : []
  const refusedLabels = refusedFields.map((name) => fields.find((field) => field.name === name)?.label ?? name)

  const blocker = device ? approveBlocker(device, waiting, removal.waiting.length) : null
  const identity = device ? deviceIdentity(device) : []
  const busy = approve.isPending || reopen.isPending || confirm.isPending

  function startApprove() {
    resetAll()
    approve.mutate(undefined, {
      onError: (error) => {
        const first = error instanceof ApiError ? (error.details?.fields as string[] | undefined)?.[0] : undefined
        if (first) setSearchParams({ field: first }, { replace: true })
      },
    })
  }

  function startReopen() {
    resetAll()
    reopen.mutate(undefined)
  }

  /** Saves a decision; then goes on to the next field that still waits for a person, if there is one. */
  function decide(field: Field, decision: Decision) {
    resetAll()
    confirm.mutate(
      { field: field.name, ...decision },
      {
        onSuccess: (result) => {
          const updated = result.data.panels.flatMap((p) => p.devices).find((d) => d.id === deviceId)
          const all = updated?.fields ?? []
          const at = all.findIndex((candidate) => candidate.name === field.name)
          const next = [...all.slice(at + 1), ...all.slice(0, at)].find((f) => f.status === 'needs_review')
          if (next) setSearchParams({ field: next.name }, { replace: true })
          else if (!wide) setSearchParams({}, { replace: true })
        },
      },
    )
  }

  function startUpload(files: File[], turns: number[]) {
    resetAll()
    setRejected(null)
    setSending(files.length)
    setProgress(0)
    upload.mutate({ files, turns }, { onSettled: () => setProgress(null) })
  }

  const status = device && (
    <>
      {device.status === 'approved' ? (
        <StatusChip tone="success">Approved by {device.approved_by}</StatusChip>
      ) : waiting > 0 ? (
        <StatusChip tone="information">
          Reading photos {read}/{read + waiting}
        </StatusChip>
      ) : device.photos.length === 0 ? (
        <StatusChip tone="neutral">No photos yet</StatusChip>
      ) : blocker ? (
        <StatusChip tone="warning">{device.fields_needing_review.length} to review</StatusChip>
      ) : (
        <StatusChip tone="information">Ready to approve</StatusChip>
      )}
    </>
  )

  const cannotRemove = device ? removeBlocker(device) : null
  const action = device && (
    <>
      <IxIconButton
        icon={iconTrashcan}
        variant="subtle-tertiary"
        aria-label={`Remove ${title}`}
        title={cannotRemove ?? `Remove ${title}`}
        disabled={busy || removeDevice.isPending || cannotRemove !== null}
        onClick={() => setAskingRemove(true)}
      />
      {device.status === 'approved' ? (
        <IxButton variant="secondary" disabled={busy} onClick={startReopen}>
          Reopen
        </IxButton>
      ) : (
        <IxButton disabled={busy || blocker !== null} title={blocker ?? undefined} onClick={startApprove}>
          Approve
        </IxButton>
      )}
    </>
  )

  function startRemoveDevice() {
    resetAll()
    setAskingRemove(false)
    // The order page is where the person goes on; the panel the device was in is scrolled into view.
    removeDevice.mutate(undefined, { onSuccess: () => navigate(`/orders/${orderNo}#panel-${panel?.number ?? ''}`) })
  }

  const review = selectedField && device && (
    <FieldReview
      // a new start when the field's situation changes, e.g. a decision taken back or a photo removed
      key={`${selectedField.name}:${selectedField.status}:${selectedField.readings.length}`}
      field={selectedField}
      photos={device.photos}
      editable={device.status === 'draft'}
      busy={confirm.isPending || undo.isPending}
      error={confirm.error}
      onDecide={(decision) => decide(selectedField, decision)}
      onUndo={() => {
        resetAll()
        undo.mutate(selectedField.name)
      }}
      onDismiss={() => confirm.reset()}
      onOpenPhoto={setViewing}
    />
  )

  return (
    <>
      <PageHeader
        title={title}
        back={`/orders/${orderNo}`}
        crumbs={crumbs}
        status={status}
        subtitle={
          device &&
          device.photos.length > 0 && (
            <>
              {identity.length > 0 && <span className="identity mono">{identity.join(' · ')}</span>}
              <span className="progress-line">
              <span className="progress-line__bar">
                <span style={{ width: `${fields.length ? (decided / fields.length) * 100 : 0}%` }} />
              </span>
              {decided} of {fields.length} fields decided
              {device.status === 'draft' && blocker && device.fields_needing_review.length === 0 && (
                <span> · {blocker}</span>
              )}
              </span>
            </>
          )
        }
        actions={action}
      />

      <div className="page page--device">
        {order.isPending && <IxSpinner />}
        <ErrorBar error={order.error} />
        {data && !device && !removeDevice.isSuccess && (
          <IxEmptyState header="Device not found" description="It may have been removed. Go back to the order." />
        )}

        {device && (
          <>
            {askingRemove && (
              <ConfirmRow
                message={
                  device.photos.length === 0
                    ? `Remove ${title}?`
                    : `Remove ${title} with its ${device.photos.length === 1 ? 'photo' : `${device.photos.length} photos`} and everything read from them?`
                }
                confirmLabel="Remove device"
                busy={removeDevice.isPending}
                onCancel={() => setAskingRemove(false)}
                onConfirm={startRemoveDevice}
              />
            )}
            <SecondOpinionBar
              device={device}
              asking={askAgain.isPending}
              onAskAgain={() => {
                resetAll()
                askAgain.mutate(undefined)
              }}
            />
            <DeviceWarnings device={device} />
            {refusedLabels.length > 0 && (
              <IxMessageBar type="warning">
                Not approved: {refusedLabels.join(', ')} {refusedLabels.length === 1 ? 'still needs' : 'still need'} a
                decision.
              </IxMessageBar>
            )}
            <ChangeError
              error={changeError}
              onReload={() => {
                resetAll()
                void order.refetch()
              }}
            />
            {rejected && <ErrorBar error={new Error(rejected)} />}

            <PhotoStrip
              photos={device.photos}
              title={title}
              canAdd={device.status === 'draft'}
              progress={progress}
              sending={sending}
              onUpload={startUpload}
              onRejected={setRejected}
              onOpen={setViewing}
              removed={removal.waiting}
              onRemove={(photoId) => {
                resetAll()
                removal.remove(photoId)
              }}
              onUndoRemove={removal.undo}
            />

            {device.photos.length > 0 && (
              <>
                {waiting > 0 && <p className="muted small">Values can still change until every photo is read.</p>}
                <div className={wide ? 'review-layout' : undefined}>
                  <FieldList
                    fields={fields}
                    selected={selectedField?.name}
                    onSelect={selectField}
                    inlineReview={wide ? undefined : <div className="field-list__review">{review}</div>}
                  />
                  {wide && <div className="review-column">{review}</div>}
                </div>

              </>
            )}
            <HistoryList orderNo={orderNo} version={data?.version} deviceId={device.id} />
          </>
        )}
      </div>

      {device && viewing !== null && (
        <PhotoViewer
          photos={device.photos}
          index={viewing}
          busy={retry.isPending}
          editable={device.status === 'draft'}
          onIndex={setViewing}
          onClose={() => setViewing(null)}
          onRetry={(photoId) => {
            resetAll()
            retry.mutate(photoId)
          }}
        />
      )}
    </>
  )
}
