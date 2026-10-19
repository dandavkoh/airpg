import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { describe, expect, test } from 'vitest'
import { api, problem, renderApp, server } from '../../test/renderApp'

const PATH = '/campaigns/valley-days/lorebooks'
const book = { id: 'valley-lore', name: 'Valley Lore', enabled: true, entries: 2, tokens: 340 }
const json = (data: unknown, name = 'Valley Lore.json') => new File([JSON.stringify(data)], name, { type: 'application/json' })

describe('Lorebooks', () => {
  test('[FP-154] a SillyTavern file is imported as it is; the list shows size and state', async () => {
    const sent: unknown[] = []
    let books: (typeof book)[] = []
    server.use(
      http.get(api('/campaigns/:id/lorebooks'), () => HttpResponse.json(books)),
      http.post(api('/campaigns/:id/lorebooks'), async ({ request }) => {
        sent.push(await request.json())
        books = [book]
        return HttpResponse.json(book, { status: 201 })
      }),
    )
    const user = userEvent.setup()
    renderApp(PATH)
    expect(await screen.findByText('No lorebooks yet')).toBeInTheDocument()
    const data = { entries: { 0: { uid: 0, key: ['mill'], content: 'The mill is old.' } } }
    await user.upload(screen.getByLabelText('Lorebook file'), json(data))
    expect(await screen.findByText('Valley Lore imported with 2 entries.')).toBeInTheDocument()
    expect(sent).toEqual([{ name: 'Valley Lore', data, enabled: true }])
    const item = within(await screen.findByRole('list', { name: 'Lorebooks' })).getByRole('listitem', { name: 'Valley Lore' })
    expect(item).toHaveTextContent('On')
    expect(item).toHaveTextContent('2 entries, 340 tokens')
  })

  test('[FP-154] a file that is not JSON, and a lorebook the backend cannot read (422), are explained', async () => {
    server.use(
      http.get(api('/campaigns/:id/lorebooks'), () => HttpResponse.json([])),
      http.post(api('/campaigns/:id/lorebooks'), () => problem(422, 'validation_error', 'req-lore')),
    )
    const user = userEvent.setup()
    renderApp(PATH)
    const input = await screen.findByLabelText('Lorebook file')
    await user.upload(input, new File(['not json'], 'notes.json', { type: 'application/json' }))
    expect(await screen.findByText('This file is not a lorebook in JSON.')).toBeInTheDocument()
    await user.upload(input, json({ something: 'else' }))
    expect(await screen.findByText('Request ID: req-lore')).toBeInTheDocument()
  })

  test('[FP-154] a lorebook is switched off, read and removed', async () => {
    const calls: string[] = []
    server.use(
      http.get(api('/campaigns/:id/lorebooks'), () => HttpResponse.json([book])),
      http.get(api('/campaigns/:id/lorebooks/:lid'), () =>
        HttpResponse.json({ ...book, entries: [{ uid: 1, keys: ['mill', 'miller'], content: 'The mill is old.', constant: true }] }),
      ),
      http.put(api('/campaigns/:id/lorebooks/:lid/enabled'), async ({ request }) => {
        calls.push(`PUT ${JSON.stringify(await request.json())}`)
        return HttpResponse.json({ ...book, enabled: false })
      }),
      http.delete(api('/campaigns/:id/lorebooks/:lid'), ({ params }) => {
        calls.push(`DELETE ${String(params.lid)}`)
        return new HttpResponse(null, { status: 204 })
      }),
    )
    const user = userEvent.setup()
    renderApp(PATH)
    await user.click(await screen.findByRole('checkbox', { name: 'Use Valley Lore' }))
    await user.click(screen.getByRole('button', { name: 'Entries of Valley Lore' }))
    const dialog = await screen.findByRole('dialog', { name: 'Valley Lore' })
    expect(await within(dialog).findByText('The mill is old.')).toBeInTheDocument()
    expect(dialog).toHaveTextContent('Keys: mill, miller · always included')
    await user.click(within(dialog).getByRole('button', { name: 'Close' }))
    await user.click(screen.getByRole('button', { name: 'Remove Valley Lore' }))
    await user.click(within(await screen.findByRole('dialog', { name: 'Remove Valley Lore?' })).getByRole('button', { name: 'Remove' }))
    await screen.findByRole('list', { name: 'Lorebooks' })
    expect(calls).toEqual(['PUT {"enabled":false}', 'DELETE valley-lore'])
  })
})
