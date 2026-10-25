import { useId, useState, type DragEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { useScene } from '../../api/queries/adventure'
import { useSheet } from '../../api/queries/character'
import { useInstallModule, useRemoveModule } from '../../api/queries/items'
import type { components } from '../../api/schema'
import { Button } from '../../design/primitives/Button'
import { Dialog } from '../../design/primitives/Dialog'
import { RefusalError } from '../../design/primitives/RefusalError'
import { Skeleton } from '../../design/primitives/Skeleton'

type Thing = components['schemas']['Thing']

const DRAG_TYPE = 'text/plain'

interface WorkbenchDialogProps {
  campaignId: string
  baseId: string
  language: string
  onClose: () => void
}

/**
 * FP-180 (legacy `moduleWorkbenchModal`): the base item's slots with what is installed, and the loose
 * modules within reach. Modules that fit a free slot are highlighted and installed by button (click or
 * keyboard); dragging onto a free slot is an optional shortcut. The backend checks every install.
 */
export function WorkbenchDialog({ campaignId, baseId, language, onClose }: WorkbenchDialogProps) {
  const { t } = useTranslation()
  const sheet = useSheet(campaignId)
  const scene = useScene(campaignId).data
  const here = scene?.things ?? []
  const label = scene?.module_label
  const install = useInstallModule(campaignId)
  const remove = useRemoveModule(campaignId)
  const slotsId = useId()
  const [dragged, setDragged] = useState<string | null>(null)
  const things: Thing[] = [...(sheet.data?.inventory.map((line) => line.thing) ?? []), ...here.map((s) => s.thing)]
  const base = things.find((thing) => thing.id === baseId)
  const installedAnywhere = new Set(things.flatMap((thing) => thing.installed_module_ids ?? []))
  const loose = things.filter((thing) => thing.module_type && !installedAnywhere.has(thing.id) && thing.id !== baseId)
  const nameOf = (id: string) => things.find((thing) => thing.id === id)?.name ?? id
  // display only: installed modules in order, each shown in the first slot of its type
  const slots = (base?.module_slots ?? []).map((slot) => ({ ...slot, module: null as string | null }))
  for (const id of base?.installed_module_ids ?? []) {
    const type = things.find((thing) => thing.id === id)?.module_type
    const free = slots.find((slot) => slot.module === null && slot.type === type)
    if (free) free.module = id
  }
  const freeTypes = new Set(slots.filter((slot) => slot.module === null).map((slot) => slot.type))
  const busy = install.isPending || remove.isPending
  const put = (moduleId: string, slotType: string) => !busy && install.mutate({ baseId, moduleId, slotType })
  const dropOn = (slotType: string) => (event: DragEvent) => {
    event.preventDefault()
    const moduleId = event.dataTransfer.getData(DRAG_TYPE)
    const module = loose.find((thing) => thing.id === moduleId)
    if (module?.module_type === slotType) put(moduleId, slotType)
    setDragged(null)
  }
  const draggedType = loose.find((thing) => thing.id === dragged)?.module_type

  return (
    <Dialog
      open
      wide
      onOpenChange={(next) => !next && onClose()}
      title={
        base
          ? label
            ? t('items.workbench.titleOwn', { label, name: base.name })
            : t('items.workbench.title', { name: base.name })
          : (label ?? t('items.workbench.titleLoading'))
      }
      closeLabel={t('ui.close')}
    >
      {!base ? (
        <Skeleton lines={4} />
      ) : (
        <div className="flex flex-col gap-4 font-ui">
          {(install.isError || remove.isError) && <RefusalError error={(install.error ?? remove.error) as Error} />}
          <section aria-labelledby={slotsId} className="flex flex-col gap-2">
            <h3 id={slotsId} className="font-semibold">
              {t('items.workbench.slots')}
            </h3>
            <ul aria-labelledby={slotsId} className="flex flex-col gap-2">
              {slots.map((slot, index) => {
                const target = slot.module === null && draggedType === slot.type
                return (
                  <li
                    // ponytail: index keys; slots are a fixed list of the base item
                    key={index}
                    onDragOver={(event) => slot.module === null && event.preventDefault()}
                    onDrop={dropOn(slot.type)}
                    className={`flex min-h-11 flex-wrap items-center justify-between gap-2 rounded-md border p-2 ${
                      target ? 'border-accent-action bg-surface-sunken' : 'border-border-subtle'
                    }`}
                  >
                    <span>
                      <span className="text-sm text-text-muted">{slot.label || slot.type}</span>{' '}
                      {slot.module ? (
                        <span lang={language} className="font-semibold">
                          {nameOf(slot.module)}
                        </span>
                      ) : (
                        <span className="text-text-muted">{t('items.workbench.free')}</span>
                      )}
                    </span>
                    {slot.module && (
                      <Button
                        variant="ghost"
                        aria-label={t('items.workbench.removeOf', { name: nameOf(slot.module) })}
                        onClick={() => slot.module && !busy && remove.mutate({ baseId, moduleId: slot.module })}
                      >
                        {t('items.workbench.remove')}
                      </Button>
                    )}
                  </li>
                )
              })}
            </ul>
          </section>
          <section aria-label={t('items.workbench.available')} className="flex flex-col gap-2">
            <h3 className="font-semibold">{t('items.workbench.available')}</h3>
            <p className="text-sm text-text-muted">{t('items.workbench.hint')}</p>
            {loose.length === 0 ? (
              <p className="text-text-muted">{t('items.workbench.none')}</p>
            ) : (
              <ul className="flex flex-col gap-2">
                {loose.map((module) => {
                  const fits = module.module_type !== null && module.module_type !== undefined && freeTypes.has(module.module_type)
                  return (
                    <li
                      key={module.id}
                      draggable={fits}
                      onDragStart={(event) => {
                        event.dataTransfer.setData(DRAG_TYPE, module.id)
                        setDragged(module.id)
                      }}
                      onDragEnd={() => setDragged(null)}
                      className={`flex min-h-11 flex-wrap items-center justify-between gap-2 rounded-md border p-2 ${
                        fits ? 'border-accent-action' : 'border-border-subtle text-text-muted'
                      }`}
                    >
                      <span lang={language}>{module.name}</span>
                      {fits ? (
                        <Button
                          variant="secondary"
                          aria-label={t('items.workbench.installOf', { name: module.name })}
                          onClick={() => module.module_type && put(module.id, module.module_type)}
                        >
                          {t('items.workbench.install')}
                        </Button>
                      ) : (
                        <span className="text-sm">{t('items.workbench.noSlot', { type: module.module_type })}</span>
                      )}
                    </li>
                  )
                })}
              </ul>
            )}
          </section>
        </div>
      )}
    </Dialog>
  )
}
