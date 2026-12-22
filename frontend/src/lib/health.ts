export type SystemHealth = 'healthy' | 'database-down' | 'backend-down'

/**
 * Ask the backend whether it is ready.
 *
 * A failed check is a normal answer for a status page, so this returns a value
 * instead of throwing.
 */
export async function fetchHealth(): Promise<SystemHealth> {
  try {
    const response = await fetch('/api/health/ready', { signal: AbortSignal.timeout(10_000) })
    const body: unknown = await response.json()
    const database =
      typeof body === 'object' && body !== null && 'database' in body ? body.database : undefined

    if (response.ok && database === 'ok') return 'healthy'
    if (response.status === 503 && database === 'unavailable') return 'database-down'
    return 'backend-down'
  } catch {
    // Network error, timeout, or the dev proxy's non-JSON reply when the backend is stopped.
    return 'backend-down'
  }
}
