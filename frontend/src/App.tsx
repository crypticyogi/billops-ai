import { Link, NavLink, Outlet, Route, Routes } from 'react-router'
import { inputClass } from './components/ui.tsx'
import { AsOfProvider, useAsOf } from './lib/asOf.tsx'
import { AssistantProvider } from './lib/assistant.tsx'
import { AssistantPage } from './pages/AssistantPage.tsx'
import { CustomerPage, CustomersPage } from './pages/CustomerPages.tsx'
import { InvoicePage, InvoicesPage } from './pages/InvoicePages.tsx'
import { OverviewPage } from './pages/OverviewPage.tsx'
import { ReportsPage } from './pages/ReportsPage.tsx'
import { StatusPage } from './pages/StatusPage.tsx'

const PAGES = [
  ['/', 'Overview'],
  ['/invoices', 'Invoices'],
  ['/customers', 'Customers'],
  ['/assistant', 'Assistant'],
  ['/reports', 'Reports'],
  ['/status', 'System status'],
]

function AsOfInput() {
  const { asOf, setAsOf } = useAsOf()
  return (
    <label className="flex items-center gap-2 text-sm text-slate-600">
      As of
      {/* While someone types a year, the browser reports dates like 0002-12-15. Skip those. */}
      <input
        type="date"
        defaultValue={asOf}
        onChange={(event) => {
          if (event.target.value >= '2000') setAsOf(event.target.value)
        }}
        onBlur={(event) => {
          event.target.value = asOf
        }}
        className={`text-slate-900 ${inputClass}`}
      />
    </label>
  )
}

function Layout() {
  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-x-8 gap-y-3 px-6 py-3">
          <span className="font-semibold">BillOps AI</span>
          <nav aria-label="Main" className="flex flex-wrap gap-x-5 gap-y-1">
            {PAGES.map(([path, name]) => (
              <NavLink
                key={path}
                to={path}
                end={path === '/'}
                className={({ isActive }) =>
                  `text-sm ${isActive ? 'font-medium text-blue-700' : 'text-slate-600 hover:text-slate-900'}`
                }
              >
                {name}
              </NavLink>
            ))}
          </nav>
          <div className="sm:ml-auto">
            <AsOfInput />
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-6xl px-6 py-8">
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
        Go to the overview
      </Link>
    </p>
  )
}

export default function App() {
  return (
    <AsOfProvider>
      <AssistantProvider>
        <Routes>
          <Route element={<Layout />}>
            <Route index element={<OverviewPage />} />
            <Route path="invoices" element={<InvoicesPage />} />
            <Route path="invoices/:number" element={<InvoicePage />} />
            <Route path="customers" element={<CustomersPage />} />
            <Route path="customers/:number" element={<CustomerPage />} />
            <Route path="assistant" element={<AssistantPage />} />
            <Route path="reports" element={<ReportsPage />} />
            <Route path="status" element={<StatusPage />} />
            <Route path="*" element={<NotFound />} />
          </Route>
        </Routes>
      </AssistantProvider>
    </AsOfProvider>
  )
}
