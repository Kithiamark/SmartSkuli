import { Eye, EyeOff } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'

import { useAuth } from '../../app/AuthContext'
import { ApiError } from '../../lib/api'

interface DemoProfile {
  label: string
  name: string
  identifier: string
  password: string
  group: 'Leadership & Governance' | 'Teaching & Finance' | 'School Operations' | 'Family'
}

const DEMO_PROFILES: DemoProfile[] = [
  {
    group: 'Leadership & Governance',
    label: 'Platform Admin',
    name: 'SmartSkuli SuperAdmin',
    identifier: 'admin@smartskuli.com',
    password: 'ChangeMe123!',
  },
  {
    group: 'Leadership & Governance',
    label: 'School Admin',
    name: 'Amina Ochieng',
    identifier: 'demo@smartskuli.com',
    password: 'DemoPass123!',
  },
  {
    group: 'Leadership & Governance',
    label: 'Principal',
    name: 'Dr. Joseph Kamau',
    identifier: 'principal@smartskuli.com',
    password: 'Principal123!',
  },
  {
    group: 'Leadership & Governance',
    label: 'BoM Chair',
    name: 'Hon. Francis Kariuki',
    identifier: 'bom@smartskuli.com',
    password: 'BomChair123!',
  },
  {
    group: 'Leadership & Governance',
    label: 'Senior Teacher / DoS',
    name: 'Beatrice Akinyi',
    identifier: 'senior@smartskuli.com',
    password: 'Senior123!',
  },
  {
    group: 'Teaching & Finance',
    label: 'Teacher',
    name: 'Peter Njoroge',
    identifier: 'teacher@smartskuli.com',
    password: 'Teacher123!',
  },
  {
    group: 'Teaching & Finance',
    label: 'Bursar',
    name: 'Charles Mutemi',
    identifier: 'bursar@smartskuli.com',
    password: 'Bursar123!',
  },
  {
    group: 'School Operations',
    label: 'Secretary',
    name: 'Mercy Nduta',
    identifier: 'secretary@smartskuli.com',
    password: 'Staff123!',
  },
  {
    group: 'School Operations',
    label: 'Matron / Boarding',
    name: 'Lucy Chepkoech',
    identifier: 'matron@smartskuli.com',
    password: 'Staff123!',
  },
  {
    group: 'School Operations',
    label: 'School Nurse',
    name: 'Faith Mutua',
    identifier: 'nurse@smartskuli.com',
    password: 'Staff123!',
  },
  {
    group: 'School Operations',
    label: 'Cateress',
    name: 'Esther Wanjiku',
    identifier: 'catering@smartskuli.com',
    password: 'Staff123!',
  },
  {
    group: 'School Operations',
    label: 'Storekeeper',
    name: 'James Omondi',
    identifier: 'storekeeper@smartskuli.com',
    password: 'Staff123!',
  },
  {
    group: 'School Operations',
    label: 'Transport Lead',
    name: 'Josephat Kiplagat',
    identifier: 'transport@smartskuli.com',
    password: 'Staff123!',
  },
  {
    group: 'School Operations',
    label: 'Support Staff',
    name: 'Daniel Mworia',
    identifier: 'support@smartskuli.com',
    password: 'Staff123!',
  },
  {
    group: 'Family',
    label: 'Parent (Phone)',
    name: 'Grace Mwangi',
    identifier: '+254712345678',
    password: 'Parent123!',
  },
]

const PROFILE_GROUPS: DemoProfile['group'][] = [
  'Leadership & Governance',
  'Teaching & Finance',
  'School Operations',
  'Family',
]

export function LoginPage() {
  const { login } = useAuth()
  const navigate = useNavigate()

  const [identifier, setIdentifier] = useState('')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [isSubmitting, setIsSubmitting] = useState(false)

  function fillProfile(profile: DemoProfile) {
    setIdentifier(profile.identifier)
    setPassword(profile.password)
    setError(null)
  }

  async function handleSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    setError(null)
    setIsSubmitting(true)
    try {
      await login(identifier.trim(), password)
      navigate('/dashboard', { replace: true })
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.detail)
      } else {
        setError('Could not connect to SmartSkuli. Please check that the server is running.')
      }
    } finally {
      setIsSubmitting(false)
    }
  }

  return (
    <main className="flex min-h-screen flex-col justify-between bg-[#FAF8F5] px-6 py-8">
      <header className="mx-auto flex w-full max-w-5xl items-center justify-between">
        <div className="flex items-center gap-2.5">
          <span className="flex size-7 items-center justify-center rounded-md bg-[#EA580C] text-xs font-bold text-white">
            S
          </span>
          <span className="text-base font-bold tracking-tight text-[#1A1614]">SmartSkuli</span>
        </div>
        <span className="text-xs text-[#8A7F76]">School Operations</span>
      </header>

      <div
        className={`mx-auto my-auto w-full py-10 ${
          import.meta.env.DEV
            ? 'grid max-w-5xl items-start gap-10 lg:grid-cols-[minmax(0,380px)_minmax(0,1fr)]'
            : 'max-w-sm'
        }`}
      >
        <section className="w-full">
          <h1 className="text-2xl font-bold text-[#1A1614]">Sign in</h1>
          <p className="mt-1 text-sm text-[#706760]">
            Staff and parents sign in with their school email or phone number.
          </p>

          {error && (
            <div
              role="alert"
              className="mt-5 rounded-lg border border-red-200 bg-red-50 px-3.5 py-2.5 text-sm text-red-700"
            >
              {error}
            </div>
          )}

          <form onSubmit={handleSubmit} className="mt-6 space-y-4">
            <div>
              <label
                htmlFor="identifier"
                className="mb-1.5 block text-xs font-semibold text-[#3D3631]"
              >
                Email or Phone Number
              </label>
              <input
                id="identifier"
                name="identifier"
                type="text"
                autoComplete="username"
                spellCheck={false}
                enterKeyHint="next"
                required
                value={identifier}
                onChange={(e) => setIdentifier(e.target.value)}
                placeholder="name@school.ac.ke or +254712345678"
                className="field-input sk-input w-full py-2.5"
              />
              <p className="field-error mt-1 text-xs text-red-600">
                Enter your email address or registered phone number.
              </p>
            </div>

            <div>
              <label
                htmlFor="password"
                className="mb-1.5 block text-xs font-semibold text-[#3D3631]"
              >
                Password
              </label>
              <div className="relative">
                <input
                  id="password"
                  name="password"
                  type={showPassword ? 'text' : 'password'}
                  autoComplete="current-password"
                  enterKeyHint="done"
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Your password"
                  className="field-input sk-input w-full py-2.5 pr-10"
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((prev) => !prev)}
                  aria-label={showPassword ? 'Hide password' : 'Show password'}
                  className="absolute inset-y-0 right-0 flex items-center px-3 text-[#8A7F76] hover:text-[#1A1614]"
                >
                  {showPassword ? (
                    <EyeOff className="size-4" aria-hidden="true" />
                  ) : (
                    <Eye className="size-4" aria-hidden="true" />
                  )}
                </button>
              </div>
            </div>

            <button
              type="submit"
              disabled={isSubmitting}
              className="sk-btn-primary mt-1 w-full py-2.5 text-sm"
            >
              {isSubmitting ? 'Signing in...' : 'Sign In'}
            </button>
          </form>
        </section>

        {import.meta.env.DEV && (
          <aside className="rounded-xl border border-[#E8E0D6] bg-white p-5">
            <div className="flex items-baseline justify-between gap-2 border-b border-[#F2ECE5] pb-3">
              <h2 className="text-sm font-bold text-[#1A1614]">Quick fill (15 demo profiles)</h2>
              <span className="text-[11px] text-[#8A7F76]">Dev only</span>
            </div>

            <div className="mt-4 space-y-4">
              {PROFILE_GROUPS.map((group) => {
                const items = DEMO_PROFILES.filter((p) => p.group === group)
                return (
                  <div key={group}>
                    <p className="mb-1.5 text-[11px] font-semibold text-[#706760]">{group}</p>
                    <div className="grid gap-1.5 sm:grid-cols-2">
                      {items.map((profile) => {
                        const isSelected = identifier === profile.identifier
                        return (
                          <button
                            key={profile.identifier}
                            type="button"
                            onClick={() => fillProfile(profile)}
                            className={`flex items-center justify-between gap-2 rounded-lg border px-2.5 py-2 text-left transition ${
                              isSelected
                                ? 'border-[#EA580C] bg-[#FFF4EC]'
                                : 'border-[#EBE5DD] bg-[#FAF8F5] hover:border-[#D6C9BB] hover:bg-white'
                            }`}
                          >
                            <div className="min-w-0">
                              <p className="truncate text-xs font-semibold text-[#1A1614]">
                                {profile.label}
                              </p>
                              <p className="truncate text-[11px] text-[#706760]">{profile.name}</p>
                            </div>
                            <span className="shrink-0 text-[10px] tabular-nums text-[#8A7F76]">
                              {profile.identifier.startsWith('+')
                                ? profile.identifier
                                : profile.identifier.split('@')[0]}
                            </span>
                          </button>
                        )
                      })}
                    </div>
                  </div>
                )
              })}
            </div>
          </aside>
        )}
      </div>

      <footer className="mx-auto w-full max-w-5xl text-xs text-[#9A9087]">
        SmartSkuli · Multi-School Platform
      </footer>
    </main>
  )
}
