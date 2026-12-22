import { Link, NavLink, Outlet, Route, Routes } from 'react-router'
import { StatusPage } from './pages/StatusPage.tsx'

function Layout() {
  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-4xl items-center gap-8 px-6 py-4">
          <span className="font-semibold">BillOps AI</span>
          <nav>
            <NavLink to="/" className="text-sm text-slate-600 hover:text-slate-900">
              System status
            </NavLink>
          </nav>
        </div>
      </header>
      <main className="mx-auto max-w-4xl px-6 py-8">
        <Outlet />
      </main>
    </div>
  )
}

function NotFound() {
  return (
    <p>
      Page not found.{' '}
      <Link to="/" className="underline">
        Go to system status
      </Link>
    </p>
  )
}

export default function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<StatusPage />} />
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  )
}
