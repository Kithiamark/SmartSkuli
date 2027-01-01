import {
  Award,
  BookOpen,
  Briefcase,
  Bus,
  CalendarClock,
  Check,
  ChevronsUpDown,
  CreditCard,
  FileBarChart2,
  Globe,
  Layers,
  LayoutDashboard,
  LogOut,
  Menu,
  MessageSquare,
  Trophy,
  Users,
  UtensilsCrossed,
  X,
} from 'lucide-react'
import { useEffect, useRef, useState, type ReactNode } from 'react'
import { NavLink, useLocation } from 'react-router-dom'

import { useAuth } from '../app/AuthContext'
import type { SchoolRole } from '../lib/types'
import { NotificationBell } from './NotificationBell'
import { StudentQuickSearch } from './StudentQuickSearch'

interface NavItem {
  to: string
  label: string
  icon: typeof Layers
}

interface NavGroup {
  title: string | null
  items: NavItem[]
}

function buildNavGroups(
  role: SchoolRole | undefined,
  department: string | null | undefined,
  isPlatformAdmin: boolean,
): NavGroup[] {
  if (role === 'guardian' && !isPlatformAdmin) {
    return [
      {
        title: null,
        items: [{ to: '/students', label: 'My children', icon: Users }],
      },
      {
        title: 'Learning',
        items: [
          { to: '/grading', label: 'Report cards', icon: Award },
          { to: '/learning', label: 'Notes & papers', icon: BookOpen },
          { to: '/timetables', label: 'Timetables', icon: CalendarClock },
        ],
      },
      {
        title: 'Money',
        items: [{ to: '/finance', label: 'Fees & statements', icon: CreditCard }],
      },
      {
        title: 'Operations',
        items: [
          { to: '/transport', label: 'Bus drop-off map', icon: Bus },
          { to: '/catering', label: 'Meal timetable', icon: UtensilsCrossed },
          { to: '/cocurricular', label: 'Games & events', icon: Trophy },
          { to: '/communications', label: 'Support', icon: MessageSquare },
        ],
      },
    ]
  }

  if (role === 'bom_chair' && !isPlatformAdmin) {
    return [
      {
        title: null,
        items: [{ to: '/dashboard', label: 'Overview', icon: LayoutDashboard }],
      },
      {
        title: 'Admin',
        items: [{ to: '/communications', label: 'BoM complaints', icon: MessageSquare }],
      },
    ]
  }

  if (role === 'bursar' && !isPlatformAdmin) {
    return [
      {
        title: null,
        items: [{ to: '/dashboard', label: 'Overview', icon: LayoutDashboard }],
      },
      {
        title: 'Money',
        items: [{ to: '/finance', label: 'Fees & M-Pesa', icon: CreditCard }],
      },
      {
        title: 'People',
        items: [
          { to: '/students', label: 'Students', icon: Users },
          { to: '/staff', label: 'Staff & leave', icon: Briefcase },
        ],
      },
      {
        title: 'Operations',
        items: [
          { to: '/catering', label: 'Food budget', icon: UtensilsCrossed },
          { to: '/transport', label: 'Transport', icon: Bus },
          { to: '/communications', label: 'Support & complaints', icon: MessageSquare },
        ],
      },
      {
        title: 'Admin',
        items: [{ to: '/reports', label: 'Reports & exports', icon: FileBarChart2 }],
      },
    ]
  }

  if (role === 'non_teaching_staff' && !isPlatformAdmin) {
    const dept = department ?? 'general'
    const opsItems: NavItem[] = []
    if (dept === 'catering' || dept === 'inventory') {
      opsItems.push({ to: '/catering', label: 'Food & catering', icon: UtensilsCrossed })
    }
    if (dept === 'transport') {
      opsItems.push({ to: '/transport', label: 'Transport & maps', icon: Bus })
    }
    if (dept === 'inventory') {
      opsItems.push({ to: '/cocurricular', label: 'Sports kits', icon: Trophy })
    }
    opsItems.push({ to: '/communications', label: 'Support & complaints', icon: MessageSquare })

    const peopleItems: NavItem[] = []
    if (
      dept === 'clinic' ||
      dept === 'transport' ||
      dept === 'administration' ||
      dept === 'boarding'
    ) {
      peopleItems.push({
        to: '/students',
        label: dept === 'boarding' ? 'Boarders & exeats' : 'Students',
        icon: Users,
      })
    }
    peopleItems.push({ to: '/staff', label: 'My duties & leave', icon: Briefcase })

    return [
      {
        title: null,
        items: [{ to: '/dashboard', label: 'Overview', icon: LayoutDashboard }],
      },
      { title: 'Operations', items: opsItems },
      { title: 'People', items: peopleItems },
    ]
  }

  if (role === 'teacher' && !isPlatformAdmin) {
    return [
      {
        title: null,
        items: [{ to: '/dashboard', label: 'Overview', icon: LayoutDashboard }],
      },
      {
        title: 'Learning',
        items: [
          { to: '/timetables', label: 'Timetables', icon: CalendarClock },
          { to: '/learning', label: 'Exams & notes', icon: BookOpen },
          { to: '/grading', label: 'Grading & reports', icon: Award },
        ],
      },
      {
        title: 'People',
        items: [
          { to: '/students', label: 'Students', icon: Users },
          { to: '/staff', label: 'Leave & rotas', icon: Briefcase },
        ],
      },
      {
        title: 'Operations',
        items: [
          { to: '/cocurricular', label: 'Games & kits', icon: Trophy },
          { to: '/communications', label: 'Support & complaints', icon: MessageSquare },
        ],
      },
    ]
  }

  if (role === 'senior_teacher' && !isPlatformAdmin) {
    return [
      {
        title: null,
        items: [{ to: '/dashboard', label: 'Overview', icon: LayoutDashboard }],
      },
      {
        title: 'Learning',
        items: [
          { to: '/academics', label: 'Academics', icon: Layers },
          { to: '/timetables', label: 'Timetables', icon: CalendarClock },
          { to: '/learning', label: 'Exams & notes', icon: BookOpen },
          { to: '/grading', label: 'Grading & reports', icon: Award },
        ],
      },
      {
        title: 'People',
        items: [
          { to: '/students', label: 'Students', icon: Users },
          { to: '/staff', label: 'Staff & rotas', icon: Briefcase },
        ],
      },
      {
        title: 'Operations',
        items: [
          { to: '/cocurricular', label: 'Games & kits', icon: Trophy },
          { to: '/communications', label: 'Support & complaints', icon: MessageSquare },
        ],
      },
      {
        title: 'Admin',
        items: [{ to: '/reports', label: 'Reports & exports', icon: FileBarChart2 }],
      },
    ]
  }

  // Principal, School Admin, Platform Admin
  return [
    {
      title: null,
      items: [{ to: '/dashboard', label: 'Overview', icon: LayoutDashboard }],
    },
    {
      title: 'Learning',
      items: [
        { to: '/academics', label: 'Academics', icon: Layers },
        { to: '/timetables', label: 'Timetables', icon: CalendarClock },
        { to: '/learning', label: 'Exams & notes', icon: BookOpen },
        { to: '/grading', label: 'Grading & reports', icon: Award },
      ],
    },
    {
      title: 'People',
      items: [
        { to: '/students', label: 'Students', icon: Users },
        { to: '/staff', label: 'Staff & rotas', icon: Briefcase },
      ],
    },
    {
      title: 'Operations',
      items: [
        { to: '/transport', label: 'Transport', icon: Bus },
        { to: '/catering', label: 'Food & catering', icon: UtensilsCrossed },
        { to: '/cocurricular', label: 'Games & kits', icon: Trophy },
        {
          to: '/communications',
          label: role === 'principal' ? 'Complaints & support' : 'Messages & support',
          icon: MessageSquare,
        },
      ],
    },
    {
      title: 'Money',
      items: [{ to: '/finance', label: 'Fees & M-Pesa', icon: CreditCard }],
    },
    {
      title: 'Admin',
      items: [
        { to: '/reports', label: 'Reports & exports', icon: FileBarChart2 },
        { to: '/site-settings', label: 'Public website', icon: Globe },
      ],
    },
  ]
}

function SmartSkuliMark() {
  return (
    <svg width="24" height="24" viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <rect width="24" height="24" rx="6" fill="#EA580C" />
      <path d="M6.5 9.2L12 6.2L17.5 9.2L12 12.2L6.5 9.2Z" fill="#FFFFFF" />
      <path
        d="M6.5 13.4L12 16.4L17.5 13.4"
        stroke="#FFEDD5"
        strokeWidth="1.9"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  )
}

function getSectionLabel(pathname: string): string {
  if (pathname.startsWith('/academics')) return 'Academics'
  if (pathname.startsWith('/students/')) return 'Student profile'
  if (pathname.startsWith('/students')) return 'Students'
  if (pathname.startsWith('/timetables')) return 'Timetables'
  if (pathname.startsWith('/learning')) return 'Exams & notes'
  if (pathname.startsWith('/grading')) return 'Grading & reports'
  if (pathname.startsWith('/staff')) return 'Staff & rotas'
  if (pathname.startsWith('/finance')) return 'Fees & M-Pesa'
  if (pathname.startsWith('/transport')) return 'Transport'
  if (pathname.startsWith('/catering')) return 'Food & catering'
  if (pathname.startsWith('/cocurricular')) return 'Games & kits'
  if (pathname.startsWith('/communications')) return 'Messages & support'
  if (pathname.startsWith('/reports')) return 'Reports & exports'
  if (pathname.startsWith('/site-settings')) return 'Public website'
  return 'Overview'
}

export function AppShell({ children }: { children: ReactNode }) {
  const { user, memberships, activeSchoolId, activeMembership, switchSchool, logout } = useAuth()
  const location = useLocation()

  const [switcherOpen, setSwitcherOpen] = useState(false)
  const [userMenuOpen, setUserMenuOpen] = useState(false)
  const [mobileNavOpen, setMobileNavOpen] = useState(false)

  const switcherRef = useRef<HTMLDivElement>(null)
  const userMenuRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const handleOutside = (e: MouseEvent) => {
      if (switcherRef.current && !switcherRef.current.contains(e.target as Node)) {
        setSwitcherOpen(false)
      }
      if (userMenuRef.current && !userMenuRef.current.contains(e.target as Node)) {
        setUserMenuOpen(false)
      }
    }
    const handleEsc = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setSwitcherOpen(false)
        setUserMenuOpen(false)
        setMobileNavOpen(false)
      }
    }
    document.addEventListener('mousedown', handleOutside)
    document.addEventListener('keydown', handleEsc)
    return () => {
      document.removeEventListener('mousedown', handleOutside)
      document.removeEventListener('keydown', handleEsc)
    }
  }, [])

  const userInitials = (user?.full_name ?? 'S')
    .split(' ')
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase())
    .join('')

  const schoolInitials = (activeMembership?.school_name ?? 'SK')
    .split(' ')
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase())
    .join('')

  const sectionLabel = getSectionLabel(location.pathname)
  const navGroups = buildNavGroups(
    activeMembership?.role,
    activeMembership?.department,
    Boolean(user?.is_platform_admin),
  )

  const sidebarBody = (
    <div className="flex h-full flex-col">
      {/* Brand Header */}
      <div className="flex h-14 items-center justify-between px-4">
        <div className="flex items-center gap-2.5">
          <SmartSkuliMark />
          <span className="text-[15px] font-bold tracking-tight text-[#1A1614]">SmartSkuli</span>
        </div>
        <button
          type="button"
          onClick={() => setMobileNavOpen(false)}
          aria-label="Close navigation"
          className="rounded-md p-1 text-[#706760] hover:bg-[#ECE6DF] md:hidden"
        >
          <X className="size-4" />
        </button>
      </div>

      {/* School Workspace Switcher */}
      {memberships.length > 0 && (
        <div ref={switcherRef} className="relative px-3 pb-3">
          <button
            type="button"
            onClick={() => setSwitcherOpen((prev) => !prev)}
            aria-expanded={switcherOpen}
            aria-haspopup="listbox"
            className={`flex w-full items-center justify-between gap-2 rounded-xl border px-2.5 py-2 text-left transition ${
              switcherOpen
                ? 'border-[#D9CFC3] bg-white shadow-xs'
                : 'border-[#E6DFD6] bg-white/80 hover:border-[#D9CFC3] hover:bg-white'
            }`}
          >
            <div className="flex min-w-0 items-center gap-2.5">
              <span className="flex size-7 shrink-0 items-center justify-center rounded-lg bg-[#EFEAE3] text-[11px] font-bold text-[#2E2824]">
                {schoolInitials}
              </span>
              <div className="min-w-0">
                <p className="truncate text-[13px] font-semibold leading-tight text-[#1A1614]">
                  {activeMembership?.school_name ?? 'Select school'}
                </p>
                <p className="mt-0.5 truncate text-[11px] capitalize text-[#8A7F76]">
                  {activeMembership?.role.replace(/_/g, ' ')}
                  {activeMembership?.department ? ` · ${activeMembership.department}` : ''}
                </p>
              </div>
            </div>
            <ChevronsUpDown className="size-3.5 shrink-0 text-[#9A9087]" aria-hidden="true" />
          </button>

          {switcherOpen && (
            <div
              role="listbox"
              aria-label="Switch school"
              className="absolute inset-x-3 z-30 mt-1.5 overflow-hidden rounded-xl border border-[#E6DFD6] bg-white p-1.5 shadow-[0_12px_28px_-8px_rgba(26,22,20,0.14)]"
            >
              <p className="px-2 py-1 text-[10px] font-semibold uppercase tracking-[0.08em] text-[#9A9087]">
                Your Schools
              </p>
              {memberships.map((m) => {
                const selected = m.school_id === activeSchoolId
                return (
                  <button
                    key={m.school_id}
                    type="button"
                    role="option"
                    aria-selected={selected}
                    onClick={() => {
                      switchSchool(m.school_id)
                      setSwitcherOpen(false)
                      setMobileNavOpen(false)
                    }}
                    className={`flex w-full items-center justify-between gap-2 rounded-lg px-2 py-2 text-left transition ${
                      selected ? 'bg-[#FFF4EC] text-[#C2410C]' : 'text-[#2E2824] hover:bg-[#F7F4F0]'
                    }`}
                  >
                    <div className="min-w-0">
                      <p className="truncate text-xs font-semibold">{m.school_name}</p>
                      <p className="truncate text-[11px] capitalize text-[#8A7F76]">
                        {m.role.replace(/_/g, ' ')} · {m.curriculum_preset.toUpperCase()}
                      </p>
                    </div>
                    {selected && <Check className="size-3.5 shrink-0 text-[#EA580C]" />}
                  </button>
                )
              })}
            </div>
          )}
        </div>
      )}

      {/* Grouped, Role-Scoped Navigation */}
      <nav className="flex-1 space-y-4 overflow-y-auto px-3 py-1" aria-label="Primary navigation">
        {navGroups.map((group, idx) => (
          <div key={group.title ?? `top-${idx}`}>
            {group.title && (
              <p className="mb-1 px-2.5 text-[11px] font-semibold text-[#9A9087]">{group.title}</p>
            )}
            <div className="space-y-0.5">
              {group.items.map(({ to, label, icon: Icon }) => (
                <NavLink
                  key={to}
                  to={to}
                  onClick={() => setMobileNavOpen(false)}
                  className={({ isActive }) =>
                    `group relative flex items-center gap-2.5 rounded-lg px-2.5 py-1.5 text-[13.5px] transition ${
                      isActive
                        ? 'bg-white font-semibold text-[#1A1614] shadow-[0_1px_2px_rgba(26,22,20,0.06)] ring-1 ring-[#EAE3DA]'
                        : 'font-medium text-[#5C534C] hover:bg-[#EFEAE3]/80 hover:text-[#1A1614]'
                    }`
                  }
                >
                  {({ isActive }) => (
                    <>
                      {isActive && (
                        <span
                          aria-hidden="true"
                          className="absolute inset-y-1.5 left-0 w-[3px] rounded-r-full bg-[#EA580C]"
                        />
                      )}
                      <Icon
                        className={`size-4 transition ${
                          isActive ? 'text-[#EA580C]' : 'text-[#8A7F76] group-hover:text-[#5C534C]'
                        }`}
                        aria-hidden="true"
                      />
                      {label}
                    </>
                  )}
                </NavLink>
              ))}
            </div>
          </div>
        ))}
      </nav>

      {/* Subtle Rail Footer */}
      <div className="border-t border-[#EAE3DA] px-4 py-3 text-[11px] text-[#8A7F76]">
        {activeMembership ? (
          <div className="flex items-center justify-between">
            <span>Curriculum</span>
            <span className="font-semibold uppercase text-[#2E2824]">
              {activeMembership.curriculum_preset}
            </span>
          </div>
        ) : (
          <span>{user?.is_platform_admin ? 'Platform SuperAdmin' : 'SmartSkuli'}</span>
        )}
      </div>
    </div>
  )

  return (
    <div className="flex min-h-screen bg-white text-[#1A1614]">
      {/* Desktop Warm-Stone Rail */}
      <aside className="no-print hidden w-60 shrink-0 border-r border-[#EBE5DD] bg-[#F7F4F0] md:block">
        <div className="sticky top-0 h-screen">{sidebarBody}</div>
      </aside>

      {/* Mobile Slide-Over Drawer */}
      {mobileNavOpen && (
        <div className="no-print fixed inset-0 z-40 flex md:hidden">
          <div
            className="fixed inset-0 bg-[#1A1614]/30 backdrop-blur-[1px]"
            onClick={() => setMobileNavOpen(false)}
          />
          <aside className="relative z-50 w-64 bg-[#F7F4F0] shadow-xl">{sidebarBody}</aside>
        </div>
      )}

      {/* Main Column */}
      <div className="flex min-w-0 flex-1 flex-col bg-white">
        {/* Top Bar */}
        <header className="no-print sticky top-0 z-20 flex h-14 items-center justify-between gap-4 border-b border-[#EBE5DD] bg-white/95 px-5 backdrop-blur-md sm:px-8">
          <div className="flex min-w-0 items-center gap-2.5">
            <button
              type="button"
              onClick={() => setMobileNavOpen(true)}
              aria-label="Open navigation"
              className="rounded-lg p-1.5 text-[#5C534C] hover:bg-[#F7F4F0] md:hidden"
            >
              <Menu className="size-4" />
            </button>

            <nav aria-label="Breadcrumb" className="flex min-w-0 items-center gap-2 text-[13px]">
              <span className="hidden truncate font-medium text-[#8A7F76] sm:inline">
                {activeMembership?.school_name ??
                  (user?.is_platform_admin ? 'Platform' : 'SmartSkuli')}
              </span>
              <span className="hidden text-[#D4CBC1] sm:inline" aria-hidden="true">
                /
              </span>
              <span className="truncate font-semibold text-[#1A1614]">{sectionLabel}</span>
            </nav>
          </div>

          <div className="flex items-center gap-2">
            <StudentQuickSearch />
            <NotificationBell />

            <div className="mx-1 h-4 w-px bg-[#EBE5DD]" aria-hidden="true" />

            <div ref={userMenuRef} className="relative">
              <button
                type="button"
                onClick={() => setUserMenuOpen((prev) => !prev)}
                aria-expanded={userMenuOpen}
                aria-haspopup="menu"
                className={`flex items-center gap-2 rounded-lg py-1 pr-2 pl-1 transition ${
                  userMenuOpen ? 'bg-[#F7F4F0]' : 'hover:bg-[#F7F4F0]'
                }`}
              >
                <span className="flex size-7 items-center justify-center rounded-full bg-[#1A1614] text-[11px] font-semibold text-white">
                  {userInitials}
                </span>
                <span className="hidden max-w-32 truncate text-xs font-semibold text-[#1A1614] sm:inline">
                  {user?.full_name}
                </span>
              </button>

              {userMenuOpen && (
                <div
                  role="menu"
                  className="absolute right-0 z-30 mt-2 w-56 overflow-hidden rounded-xl border border-[#E6DFD6] bg-white p-1.5 shadow-[0_12px_28px_-8px_rgba(26,22,20,0.14)]"
                >
                  <div className="border-b border-[#F2ECE5] px-2.5 py-2">
                    <p className="truncate text-xs font-semibold text-[#1A1614]">
                      {user?.full_name}
                    </p>
                    <p className="truncate text-[11px] text-[#8A7F76]">{user?.email}</p>
                  </div>
                  <button
                    type="button"
                    role="menuitem"
                    onClick={() => void logout()}
                    className="mt-1 flex w-full items-center gap-2 rounded-lg px-2.5 py-2 text-xs font-medium text-[#5C534C] transition hover:bg-[#F7F4F0] hover:text-[#1A1614]"
                  >
                    <LogOut className="size-3.5" aria-hidden="true" />
                    Sign out
                  </button>
                </div>
              )}
            </div>
          </div>
        </header>

        {/* Wider main container — eliminates narrow centered margins */}
        <main className="mx-auto w-full max-w-[1440px] flex-1 px-5 py-6 sm:px-8 sm:py-8">
          {children}
        </main>
      </div>
    </div>
  )
}
