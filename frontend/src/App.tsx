import type { ReactNode } from 'react'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'

import { AuthProvider, useAuth } from './app/AuthContext'
import { AppShell } from './components/AppShell'
import { AcademicsPage } from './features/academics/AcademicsPage'
import { LoginPage } from './features/auth/LoginPage'
import { CateringPage } from './features/catering/CateringPage'
import { CocurricularPage } from './features/cocurricular/CocurricularPage'
import { CommunicationsPage } from './features/communications/CommunicationsPage'
import { DashboardPage } from './features/dashboard/DashboardPage'
import { FinancePage } from './features/finance/FinancePage'
import { GradingPage } from './features/grading/GradingPage'
import { LearningPage } from './features/learning/LearningPage'
import { PublicSitePage } from './features/public_site/PublicSitePage'
import { SiteSettingsPage } from './features/public_site/SiteSettingsPage'
import { ReportsPage } from './features/reports/ReportsPage'
import { StaffPage } from './features/staff/StaffPage'
import { StudentProfilePage } from './features/students/StudentProfilePage'
import { StudentsPage } from './features/students/StudentsPage'
import { TimetablesPage } from './features/timetables/TimetablesPage'
import { TransportPage } from './features/transport/TransportPage'
import type { SchoolRole } from './lib/types'

const ACADEMIC_STAFF_ROLES: SchoolRole[] = [
  'school_admin',
  'principal',
  'senior_teacher',
  'teacher',
]
const FINANCE_ROLES: SchoolRole[] = ['school_admin', 'principal', 'bursar']
const REPORT_ROLES: SchoolRole[] = ['school_admin', 'principal', 'senior_teacher', 'bursar']
const ADMIN_PRINCIPAL_ROLES: SchoolRole[] = ['school_admin', 'principal']
const ALL_STAFF_ROLES: SchoolRole[] = [
  'school_admin',
  'principal',
  'bom_chair',
  'senior_teacher',
  'bursar',
  'librarian',
  'teacher',
  'non_teaching_staff',
]

function ProtectedRoute({
  children,
  allowedRoles,
}: {
  children: ReactNode
  allowedRoles?: SchoolRole[]
}) {
  const { user, activeMembership, isBootstrapping } = useAuth()

  if (isBootstrapping) {
    return (
      <div className="flex min-h-screen items-center justify-center text-sm text-slate-500">
        Loading SmartSkuli...
      </div>
    )
  }

  if (!user) {
    return <Navigate to="/login" replace />
  }

  if (
    allowedRoles &&
    !user.is_platform_admin &&
    activeMembership &&
    !allowedRoles.includes(activeMembership.role)
  ) {
    const fallback = activeMembership.role === 'guardian' ? '/students' : '/dashboard'
    return <Navigate to={fallback} replace />
  }

  return <AppShell>{children}</AppShell>
}

function GuestRoute({ children }: { children: ReactNode }) {
  const { user, isBootstrapping } = useAuth()
  if (isBootstrapping) {
    return null
  }
  if (user) {
    return <Navigate to="/dashboard" replace />
  }
  return <>{children}</>
}

export function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <Routes>
          <Route
            path="/login"
            element={
              <GuestRoute>
                <LoginPage />
              </GuestRoute>
            }
          />
          <Route
            path="/dashboard"
            element={
              <ProtectedRoute allowedRoles={ALL_STAFF_ROLES}>
                <DashboardPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/academics"
            element={
              <ProtectedRoute allowedRoles={ACADEMIC_STAFF_ROLES}>
                <AcademicsPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/students"
            element={
              <ProtectedRoute allowedRoles={[...ALL_STAFF_ROLES, 'guardian']}>
                <StudentsPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/students/:studentId"
            element={
              <ProtectedRoute allowedRoles={[...ALL_STAFF_ROLES, 'guardian']}>
                <StudentProfilePage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/timetables"
            element={
              <ProtectedRoute allowedRoles={[...ACADEMIC_STAFF_ROLES, 'guardian']}>
                <TimetablesPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/learning"
            element={
              <ProtectedRoute allowedRoles={[...ACADEMIC_STAFF_ROLES, 'guardian']}>
                <LearningPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/grading"
            element={
              <ProtectedRoute allowedRoles={[...ACADEMIC_STAFF_ROLES, 'guardian']}>
                <GradingPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/staff"
            element={
              <ProtectedRoute allowedRoles={ALL_STAFF_ROLES}>
                <StaffPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/finance"
            element={
              <ProtectedRoute allowedRoles={[...FINANCE_ROLES, 'guardian']}>
                <FinancePage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/transport"
            element={
              <ProtectedRoute allowedRoles={[...ALL_STAFF_ROLES, 'guardian']}>
                <TransportPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/catering"
            element={
              <ProtectedRoute allowedRoles={[...ALL_STAFF_ROLES, 'guardian']}>
                <CateringPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/cocurricular"
            element={
              <ProtectedRoute allowedRoles={[...ALL_STAFF_ROLES, 'guardian']}>
                <CocurricularPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/communications"
            element={
              <ProtectedRoute allowedRoles={[...ALL_STAFF_ROLES, 'guardian']}>
                <CommunicationsPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/reports"
            element={
              <ProtectedRoute allowedRoles={REPORT_ROLES}>
                <ReportsPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/site-settings"
            element={
              <ProtectedRoute allowedRoles={ADMIN_PRINCIPAL_ROLES}>
                <SiteSettingsPage />
              </ProtectedRoute>
            }
          />
          {/* Public School Marketing Front Page & Custom Dynamic Routes */}
          <Route path="/s/:schoolSlug" element={<PublicSitePage />} />
          <Route path="/s/:schoolSlug/:pageSlug" element={<PublicSitePage />} />
          <Route path="/admissions" element={<PublicSitePage forcedPageSlug="admissions" />} />
          <Route path="/events" element={<PublicSitePage forcedPageSlug="events" />} />
          <Route path="*" element={<Navigate to="/dashboard" replace />} />
        </Routes>
      </AuthProvider>
    </BrowserRouter>
  )
}

export default App
