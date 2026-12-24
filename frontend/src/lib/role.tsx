import { createContext, useContext, useState, type ReactNode } from 'react'
import type { Role } from './api.ts'

export const ROLE_NAMES: Record<Role, string> = { clerk: 'Clerk', team_lead: 'Team lead' }

type CurrentRole = { role: Role; setRole: (role: Role) => void }

const RoleContext = createContext<CurrentRole>({ role: 'clerk', setRole: () => {} })

/** The demo role. This is not a login: the backend checks permissions, but trusts this choice. */
export function RoleProvider({ children }: { children: ReactNode }) {
  const [role, setRole] = useState<Role>('clerk')
  return <RoleContext value={{ role, setRole }}>{children}</RoleContext>
}

export const useRole = () => useContext(RoleContext)
