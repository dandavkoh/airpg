import { useEffect, useRef } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'
import type { NewCampaignResult } from '../../api/queries/campaigns'
import { buttonClass } from '../../design/primitives/Button'
import { Panel } from '../../design/primitives/Panel'

/** The new campaign's intro (FP-027). The adventure view follows in F4; until then the way leads to the list. */
export function GameStarted({ result, language }: { result: NewCampaignResult; language: string }) {
  const { t } = useTranslation()
  const heading = useRef<HTMLHeadingElement>(null)
  useEffect(() => heading.current?.focus(), [])
  return (
    <section aria-labelledby="started-title" className="flex flex-col gap-5">
      <h2 id="started-title" ref={heading} tabIndex={-1} className="text-2xl">
        {t('newGame.started.title', { name: result.campaign.name })}
      </h2>
      <Panel variant="reading" as="article" lang={language} className="max-w-prose whitespace-pre-line">
        {result.intro}
      </Panel>
      <div>
        <Link to="/" className={buttonClass()}>
          {t('newGame.started.toCampaigns')}
        </Link>
      </div>
    </section>
  )
}
