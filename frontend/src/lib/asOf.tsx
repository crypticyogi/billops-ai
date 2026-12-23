import { createContext, useContext, useState, type ReactNode } from 'react'

const DEMO_DATE = '2026-12-15' // the demo data ends here

type AsOf = { asOf: string; setAsOf: (date: string) => void }

const AsOfContext = createContext<AsOf>({ asOf: DEMO_DATE, setAsOf: () => {} })

/** The date for which all balances are calculated. It applies to every page. */
export function AsOfProvider({ children }: { children: ReactNode }) {
  const [asOf, setAsOf] = useState(DEMO_DATE)
  return <AsOfContext value={{ asOf, setAsOf }}>{children}</AsOfContext>
}

export const useAsOf = () => useContext(AsOfContext)
