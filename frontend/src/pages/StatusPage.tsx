import { useQuery } from '@tanstack/react-query'
import { fetchHealth, type SystemHealth } from '../lib/health.ts'

type State = 'ok' | 'down' | 'unknown'

const VIEWS: Record<SystemHealth, { message: string; backend: State; database: State }> = {
  healthy: { message: 'All systems are working.', backend: 'ok', database: 'ok' },
  'database-down': {
    message: 'The database is not reachable. Start it with "docker compose up -d".',
    backend: 'ok',
    database: 'down',
  },
  'backend-down': {
    message: 'The backend is not reachable. Check that it is running on port 8000.',
    backend: 'down',
    database: 'unknown',
  },
}

const BADGES: Record<State, { label: string; className: string }> = {
  ok: { label: 'Working', className: 'bg-green-100 text-green-800' },
  down: { label: 'Unavailable', className: 'bg-red-100 text-red-800' },
  unknown: { label: 'Unknown', className: 'bg-slate-200 text-slate-700' },
}

function Row({ name, state }: { name: string; state: State }) {
  const badge = BADGES[state]
  return (
    <li className="flex items-center justify-between px-4 py-3">
      <span>{name}</span>
      <span className={`rounded-full px-3 py-1 text-sm ${badge.className}`}>{badge.label}</span>
    </li>
  )
}

export function StatusPage() {
  const { data } = useQuery({
    queryKey: ['health'],
    queryFn: fetchHealth,
    refetchInterval: 5_000,
    networkMode: 'always', // the backend is local, so check even without internet
  })
  const view = data && VIEWS[data]

  return (
    <section>
      <h1 className="text-2xl font-semibold">System status</h1>
      {view ? (
        <>
          <p role={data === 'healthy' ? 'status' : 'alert'} className="mt-2 text-slate-700">
            {view.message}
          </p>
          <ul className="mt-6 divide-y divide-slate-200 rounded-lg border border-slate-200 bg-white">
            <Row name="Backend" state={view.backend} />
            <Row name="Database" state={view.database} />
          </ul>
        </>
      ) : (
        <p role="status" className="mt-2 text-slate-700">
          Checking...
        </p>
      )}
    </section>
  )
}
