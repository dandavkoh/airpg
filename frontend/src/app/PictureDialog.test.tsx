import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { describe, expect, test } from 'vitest'
import { api, problem, renderApp, server, sheet } from '../test/renderApp'

const PATH = '/campaigns/valley-days/character'
const POLL_WAIT = { timeout: 4000 }
const job = (status: string, extra: object = {}) => ({ id: 'job-1', campaign_id: 'valley-days', kind: 'actor', target_id: 'player', status, created_at: '2026-10-19T10:00:00Z', ...extra })
const png = (bytes = 8) => new File([new Uint8Array(bytes)], 'ash.png', { type: 'image/png' })
const images = (enabled: boolean) => server.use(http.get(api('/images/status'), () => HttpResponse.json({ enabled })))

async function openPortrait(user: ReturnType<typeof userEvent.setup>) {
  await user.click(await screen.findByRole('button', { name: 'Picture of Ash' }))
  return screen.findByRole('dialog', { name: 'Picture: Ash' })
}

describe('Pictures', () => {
  test('[FP-130] without a picture a designed placeholder shows', async () => {
    renderApp(PATH)
    expect(await screen.findByRole('img', { name: 'No picture of Ash yet' })).toBeInTheDocument()
  })

  test('[FP-130] [FP-156] the picture dialog is the lightbox; without an image provider only uploading is offered', async () => {
    const user = userEvent.setup()
    server.use(http.get(api('/campaigns/:id/player/sheet'), () => HttpResponse.json(sheet({ player: { ...sheet().player, image_id: 'img-ash' } }))))
    renderApp(PATH)
    const dialog = await openPortrait(user)
    expect(within(dialog).getByRole('img', { name: 'Picture of Ash' })).toHaveAttribute('src', '/api/v1/images/img-ash')
    expect(within(dialog).queryByRole('button', { name: /Paint/ })).not.toBeInTheDocument()
    expect(dialog).toHaveTextContent('Painting needs an image provider')
    await user.keyboard('{Escape}')
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
  })

  test('[FP-130] [FP-133] a requested picture is painted: the job is followed until the picture shows', async () => {
    images(true)
    const asked: unknown[] = []
    let polls = 0
    server.use(
      http.post(api('/campaigns/:id/images/requests'), async ({ request }) => {
        asked.push(await request.json())
        return HttpResponse.json(job('queued'), { status: 202 })
      }),
      http.get(api('/campaigns/:id/images/jobs/:jid'), () => {
        polls += 1
        return HttpResponse.json(polls < 2 ? job('running') : job('done', { image_id: 'img-new' }))
      }),
    )
    const user = userEvent.setup()
    renderApp(PATH)
    const dialog = await openPortrait(user)
    await user.click(within(dialog).getByRole('button', { name: 'Paint a picture' }))
    expect(await within(dialog).findByText('Painting: in progress')).toBeInTheDocument()
    expect(await within(dialog).findByRole('img', { name: 'Picture of Ash' }, POLL_WAIT)).toHaveAttribute('src', '/api/v1/images/img-new')
    expect(asked).toEqual([{ kind: 'actor', id: 'player' }])
  })

  test('[FP-133] a job that failed (here: interrupted by a restart) says so and can be asked again', async () => {
    images(true)
    server.use(
      http.post(api('/campaigns/:id/images/requests'), () => HttpResponse.json(job('queued'), { status: 202 })),
      http.get(api('/campaigns/:id/images/jobs/:jid'), () => HttpResponse.json(job('failed', { error: 'interrupted' }))),
    )
    const user = userEvent.setup()
    renderApp(PATH)
    const dialog = await openPortrait(user)
    await user.click(within(dialog).getByRole('button', { name: 'Paint a picture' }))
    expect(await within(dialog).findByText('Interrupted when the server stopped; ask again.')).toBeInTheDocument()
    expect(within(dialog).getByRole('button', { name: 'Try again' })).toBeInTheDocument()
  })

  test('[FP-131] an upload goes up as the raw file and shows at once', async () => {
    const sent: { type: string | null; kind: string | null; size: number }[] = []
    server.use(
      http.post(api('/campaigns/:id/images/upload'), async ({ request }) => {
        const url = new URL(request.url)
        sent.push({ type: request.headers.get('Content-Type'), kind: `${url.searchParams.get('kind')}:${url.searchParams.get('id')}`, size: (await request.arrayBuffer()).byteLength })
        return HttpResponse.json({ image_id: 'img-up' }, { status: 201 })
      }),
    )
    const user = userEvent.setup()
    renderApp(PATH)
    const dialog = await openPortrait(user)
    await user.upload(within(dialog).getByLabelText('Upload a picture'), png())
    expect(await within(dialog).findByRole('img', { name: 'Picture of Ash' })).toHaveAttribute('src', '/api/v1/images/img-up')
    expect(sent).toEqual([{ type: 'image/png', kind: 'actor:player', size: 8 }])
  })

  test('[FP-131] refused uploads are explained: too large before sending, a damaged file by the backend (415)', async () => {
    let requests = 0
    server.use(
      http.post(api('/campaigns/:id/images/upload'), () => {
        requests += 1
        return problem(415, 'unsupported_media', 'req-up')
      }),
    )
    const user = userEvent.setup({ applyAccept: false })
    renderApp(PATH)
    const dialog = await openPortrait(user)
    const input = within(dialog).getByLabelText('Upload a picture')
    await user.upload(input, png(10 * 1024 * 1024 + 1))
    expect(await within(dialog).findByText('The picture is too large (at most 10 MiB).')).toBeInTheDocument()
    await user.upload(input, new File(['%PDF'], 'notes.pdf', { type: 'application/pdf' }))
    expect(await within(dialog).findByText(/not a picture the game accepts/)).toBeInTheDocument()
    expect(requests).toBe(0)
    await user.upload(input, png())
    expect(await within(dialog).findByText('Request ID: req-up')).toBeInTheDocument()
    expect(requests).toBe(1)
  })
})
