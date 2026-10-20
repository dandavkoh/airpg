import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useDeleteLocation, useEditLocation, useEditRegion, useLocation, useRegion } from '../../api/queries/map'
import { SelectField } from '../../design/forms/SelectField'
import { Button } from '../../design/primitives/Button'
import { Dialog } from '../../design/primitives/Dialog'
import { ErrorState } from '../../design/primitives/ErrorState'
import { Field } from '../../design/primitives/Field'
import { RefusalError } from '../../design/primitives/RefusalError'
import { Skeleton } from '../../design/primitives/Skeleton'
import { useToast } from '../../design/primitives/useToast'
import { fieldMessages } from '../../lib/fieldErrors'

interface Texts {
  name: string
  short_description: string
  description: string
}

interface TextFieldsProps {
  value: Texts
  onChange: (value: Texts) => void
  errors: Record<string, string>
  language: string
}

function TextFields({ value, onChange, errors, language }: TextFieldsProps) {
  const { t } = useTranslation()
  return (
    <>
      <Field label={t('map.edit.name')} value={value.name} onChange={(name) => onChange({ ...value, name })} lang={language} error={errors.name} />
      <Field
        label={t('map.edit.shortDescription')}
        value={value.short_description}
        onChange={(short_description) => onChange({ ...value, short_description })}
        lang={language}
        error={errors.short_description}
      />
      <Field
        label={t('map.edit.description')}
        value={value.description}
        onChange={(description) => onChange({ ...value, description })}
        lang={language}
        multiline
        error={errors.description}
      />
    </>
  )
}

interface EditorProps {
  campaignId: string
  id: string
  name: string
  language: string
}

/** FP-074 (game master mode): a place's name and texts. */
export function EditPlaceDialog({ campaignId, id, name, language }: EditorProps) {
  const { t } = useTranslation()
  const [open, setOpen] = useState(false)
  const place = useLocation(campaignId, open ? id : null)
  return (
    <Dialog
      open={open}
      onOpenChange={setOpen}
      trigger={
        <Button variant="ghost" aria-label={t('map.edit.editOf', { name })}>
          {t('map.edit.edit')}
        </Button>
      }
      title={t('map.edit.placeTitle', { name })}
      closeLabel={t('ui.cancel')}
    >
      {place.isPending ? (
        <Skeleton lines={3} />
      ) : place.isError ? (
        <ErrorState error={place.error} onRetry={() => void place.refetch()} />
      ) : (
        <PlaceForm campaignId={campaignId} id={id} initial={place.data} language={language} onDone={() => setOpen(false)} />
      )}
    </Dialog>
  )
}

interface PlaceFormProps {
  campaignId: string
  id: string
  initial: Texts
  language: string
  onDone: () => void
}

function PlaceForm({ campaignId, id, initial, language, onDone }: PlaceFormProps) {
  const { t } = useTranslation()
  const toast = useToast()
  const edit = useEditLocation(campaignId)
  const [texts, setTexts] = useState<Texts>({ name: initial.name, short_description: initial.short_description, description: initial.description })
  const errors = fieldMessages(edit.error, t)
  const save = () =>
    edit.mutate(
      { locationId: id, patch: texts },
      {
        onSuccess: () => {
          onDone()
          toast({ message: t('map.edit.saved', { name: texts.name }), tone: 'success' })
        },
      },
    )
  return (
    <div className="flex flex-col gap-4">
      <TextFields value={texts} onChange={setTexts} errors={errors} language={language} />
      {edit.isError && Object.keys(errors).length === 0 && <RefusalError error={edit.error} prefix="map.refused" />}
      <div>
        <Button disabled={edit.isPending || !texts.name.trim()} onClick={save}>
          {t('map.edit.save')}
        </Button>
      </div>
    </div>
  )
}

/** FP-074 (game master mode): confirmation; refused where anyone is, or while a way into a region starts there. */
export function DeletePlaceDialog({ campaignId, id, name }: Omit<EditorProps, 'language'>) {
  const { t } = useTranslation()
  const toast = useToast()
  const remove = useDeleteLocation(campaignId)
  const [open, setOpen] = useState(false)
  const changeOpen = (next: boolean) => {
    if (!next) remove.reset()
    setOpen(next)
  }
  return (
    <Dialog
      open={open}
      onOpenChange={changeOpen}
      trigger={
        <Button variant="danger" aria-label={t('map.edit.deleteOf', { name })}>
          {t('map.edit.delete')}
        </Button>
      }
      title={t('map.edit.deleteTitle', { name })}
      description={t('map.edit.deleteDescription')}
      closeLabel={t('ui.cancel')}
      actions={
        <Button
          variant="danger"
          disabled={remove.isPending}
          onClick={() =>
            remove.mutate(id, {
              onSuccess: () => {
                setOpen(false)
                toast({ message: t('map.edit.deleted', { name }), tone: 'success' })
              },
            })
          }
        >
          {t('map.edit.deleteConfirm')}
        </Button>
      }
    >
      {remove.isError && <RefusalError error={remove.error} prefix="map.refused" />}
    </Dialog>
  )
}

interface EditRegionProps extends EditorProps {
  /** Regions it may lie in (not itself). */
  regions: readonly { id: string; name: string }[]
}

/** FP-074, FP-061 (game master mode): a region's name, texts and the region it lies in. */
export function EditRegionDialog({ campaignId, id, name, language, regions }: EditRegionProps) {
  const { t } = useTranslation()
  const [open, setOpen] = useState(false)
  const region = useRegion(campaignId, open ? id : null)
  return (
    <Dialog
      open={open}
      onOpenChange={setOpen}
      trigger={
        <Button variant="secondary" aria-label={t('map.edit.editRegionOf', { name })}>
          {t('map.edit.editRegion')}
        </Button>
      }
      title={t('map.edit.regionTitle', { name })}
      closeLabel={t('ui.cancel')}
    >
      {region.isPending ? (
        <Skeleton lines={4} />
      ) : region.isError ? (
        <ErrorState error={region.error} onRetry={() => void region.refetch()} />
      ) : (
        <RegionForm
          campaignId={campaignId}
          id={id}
          initial={region.data.region}
          regions={regions}
          language={language}
          onDone={() => setOpen(false)}
        />
      )}
    </Dialog>
  )
}

interface RegionFormProps extends PlaceFormProps {
  initial: Texts & { parent_region_id?: string | null }
  regions: readonly { id: string; name: string }[]
}

function RegionForm({ campaignId, id, initial, regions, language, onDone }: RegionFormProps) {
  const { t } = useTranslation()
  const toast = useToast()
  const edit = useEditRegion(campaignId)
  const [texts, setTexts] = useState<Texts>({ name: initial.name, short_description: initial.short_description, description: initial.description })
  const [parent, setParent] = useState(initial.parent_region_id ?? '')
  const errors = fieldMessages(edit.error, t)
  const save = () =>
    edit.mutate(
      { regionId: id, patch: { ...texts, parent_region_id: parent || null } },
      {
        onSuccess: () => {
          onDone()
          toast({ message: t('map.edit.saved', { name: texts.name }), tone: 'success' })
        },
      },
    )
  return (
    <div className="flex flex-col gap-4">
      <TextFields value={texts} onChange={setTexts} errors={errors} language={language} />
      <SelectField
        label={t('map.edit.within')}
        value={parent}
        onChange={setParent}
        options={[{ value: '', label: t('map.edit.topLevel') }, ...regions.map((r) => ({ value: r.id, label: r.name }))]}
        lang={language}
        error={errors.parent_region_id}
      />
      {edit.isError && Object.keys(errors).length === 0 && <RefusalError error={edit.error} prefix="map.refused" />}
      <div>
        <Button disabled={edit.isPending || !texts.name.trim()} onClick={save}>
          {t('map.edit.save')}
        </Button>
      </div>
    </div>
  )
}
