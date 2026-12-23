import { cleanup, screen } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import { renderApp } from '../test/renderApp.tsx'

const renderWithFetch = (fetchMock: typeof fetch) => renderApp('/status', fetchMock)

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

test('shows a loading state while the check runs', () => {
  renderWithFetch(() => new Promise(() => {}))
  expect(screen.getByRole('status').textContent).toBe('Checking...')
})

test('shows a healthy state', async () => {
  renderWithFetch(async () => Response.json({ status: 'ok', database: 'ok' }))
  await screen.findByText('All systems are working.')
  expect(screen.getAllByText('Working')).toHaveLength(2)
})

test('shows an error when the database is down', async () => {
  renderWithFetch(async () =>
    Response.json({ status: 'unavailable', database: 'unavailable' }, { status: 503 }),
  )
  expect((await screen.findByRole('alert')).textContent).toContain('database is not reachable')
  expect(screen.getByText('Working')).toBeTruthy()
  expect(screen.getByText('Unavailable')).toBeTruthy()
})

test('shows an error when the proxy cannot reach the backend', async () => {
  renderWithFetch(async () => new Response('', { status: 500 }))
  expect((await screen.findByRole('alert')).textContent).toContain('backend is not reachable')
})

test('shows an error when the network request fails', async () => {
  renderWithFetch(() => Promise.reject(new TypeError('Failed to fetch')))
  expect((await screen.findByRole('alert')).textContent).toContain('backend is not reachable')
})
