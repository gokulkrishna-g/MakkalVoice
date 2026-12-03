import React, { useEffect } from 'react'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { useAuthStore } from '@/store/authStore'
import { AppLayout } from '@/components/Layout'
import { LoginPage } from '@/pages/LoginPage'
import {
  PublicComplaintDetailPage,
  PublicComplaintsListPage,
  PublicHomePage,
  PublicNearbyMapPage,
  PublicNotificationsPage,
  PublicProfilePage,
  PublicReportPage,
} from '@/pages/PublicPages'
import {
  WorkerDashboardPage,
  WorkerInfrastructureMapPage,
  WorkerPerformancePage,
  WorkerTaskDetailPage,
  WorkerTaskListPage,
  WorkerUploadProofShortcutPage,
} from '@/pages/WorkerPages'
import {
  AdminBudgetSimulatorPage,
  AdminDatasetStatusPage,
  AdminDepartmentManagementPage,
  AdminDepartmentPerfPage,
  AdminDisputeResolverPage,
  AdminFraudEquityPage,
  AdminHeatmapPage,
  AdminOverviewPage,
  AdminOwnershipGraphPage,
  AdminPingPongPage,
  AdminPredictivePage,
  AdminRankedRepairsPage,
  AdminSuspiciousReviewPage,
  AdminVerificationDashPage,
  AdminWardManagementPage,
  AdminWorkerManagementPage,
} from '@/pages/AdminPages'

const queryClient = new QueryClient({
  defaultOptions: {
    queries: { retry: 1, refetchOnWindowFocus: false },
  },
})

function RequireRole({ role, children }: { role: 'PUBLIC' | 'WORKER' | 'ADMIN_OFFICER'; children: React.ReactNode }) {
  const { user, loading } = useAuthStore()
  if (loading) {
    return <div className="min-h-screen flex items-center justify-center text-sm text-slate-500">Loading MakkalVoice...</div>
  }
  if (!user) return <Navigate to="/login" replace />
  if (user.role !== role) {
    const dest = user.role === 'ADMIN_OFFICER' ? '/admin' : user.role === 'WORKER' ? '/worker' : '/public'
    return <Navigate to={dest} replace />
  }
  return <AppLayout>{children}</AppLayout>
}

function RootRedirect() {
  const { user, loading } = useAuthStore()
  if (loading) return <div className="min-h-screen flex items-center justify-center text-sm text-slate-500">Loading...</div>
  if (!user) return <Navigate to="/login" replace />
  if (user.role === 'ADMIN_OFFICER') return <Navigate to="/admin" replace />
  if (user.role === 'WORKER') return <Navigate to="/worker" replace />
  return <Navigate to="/public" replace />
}

export default function App() {
  const fetchMe = useAuthStore((s) => s.fetchMe)
  useEffect(() => {
    fetchMe()
  }, [fetchMe])

  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <Routes>
          <Route path="/" element={<RootRedirect />} />
          <Route path="/login" element={<LoginPage />} />

          {/* Public Citizen Application */}
          <Route path="/public" element={<RequireRole role="PUBLIC"><PublicHomePage /></RequireRole>} />
          <Route path="/public/report" element={<RequireRole role="PUBLIC"><PublicReportPage /></RequireRole>} />
          <Route path="/public/complaints" element={<RequireRole role="PUBLIC"><PublicComplaintsListPage /></RequireRole>} />
          <Route path="/public/complaints/:id" element={<RequireRole role="PUBLIC"><PublicComplaintDetailPage /></RequireRole>} />
          <Route path="/public/nearby" element={<RequireRole role="PUBLIC"><PublicNearbyMapPage /></RequireRole>} />
          <Route path="/public/verify" element={<RequireRole role="PUBLIC"><PublicComplaintsListPage onlyPendingVerify /></RequireRole>} />
          <Route path="/public/notifications" element={<RequireRole role="PUBLIC"><PublicNotificationsPage /></RequireRole>} />
          <Route path="/public/profile" element={<RequireRole role="PUBLIC"><PublicProfilePage /></RequireRole>} />

          {/* Field Worker Application */}
          <Route path="/worker" element={<RequireRole role="WORKER"><WorkerDashboardPage /></RequireRole>} />
          <Route path="/worker/tasks" element={<RequireRole role="WORKER"><WorkerTaskListPage /></RequireRole>} />
          <Route path="/worker/tasks/:id" element={<RequireRole role="WORKER"><WorkerTaskDetailPage /></RequireRole>} />
          <Route path="/worker/map" element={<RequireRole role="WORKER"><WorkerInfrastructureMapPage /></RequireRole>} />
          <Route path="/worker/upload-proof" element={<RequireRole role="WORKER"><WorkerUploadProofShortcutPage /></RequireRole>} />
          <Route path="/worker/history" element={<RequireRole role="WORKER"><WorkerTaskListPage onlyHistory /></RequireRole>} />
          <Route path="/worker/performance" element={<RequireRole role="WORKER"><WorkerPerformancePage /></RequireRole>} />

          {/* Admin Officer Application */}
          <Route path="/admin" element={<RequireRole role="ADMIN_OFFICER"><AdminOverviewPage /></RequireRole>} />
          <Route path="/admin/heatmap" element={<RequireRole role="ADMIN_OFFICER"><AdminHeatmapPage /></RequireRole>} />
          <Route path="/admin/departments-performance" element={<RequireRole role="ADMIN_OFFICER"><AdminDepartmentPerfPage /></RequireRole>} />
          <Route path="/admin/ownership-graph" element={<RequireRole role="ADMIN_OFFICER"><AdminOwnershipGraphPage /></RequireRole>} />
          <Route path="/admin/ping-pong" element={<RequireRole role="ADMIN_OFFICER"><AdminPingPongPage /></RequireRole>} />
          <Route path="/admin/disputes" element={<RequireRole role="ADMIN_OFFICER"><AdminDisputeResolverPage /></RequireRole>} />
          <Route path="/admin/suspicious" element={<RequireRole role="ADMIN_OFFICER"><AdminSuspiciousReviewPage /></RequireRole>} />
          <Route path="/admin/verification" element={<RequireRole role="ADMIN_OFFICER"><AdminVerificationDashPage /></RequireRole>} />
          <Route path="/admin/repairs" element={<RequireRole role="ADMIN_OFFICER"><AdminRankedRepairsPage /></RequireRole>} />
          <Route path="/admin/budget" element={<RequireRole role="ADMIN_OFFICER"><AdminBudgetSimulatorPage /></RequireRole>} />
          <Route path="/admin/predictive" element={<RequireRole role="ADMIN_OFFICER"><AdminPredictivePage /></RequireRole>} />
          <Route path="/admin/audit" element={<RequireRole role="ADMIN_OFFICER"><AdminFraudEquityPage /></RequireRole>} />
          <Route path="/admin/wards" element={<RequireRole role="ADMIN_OFFICER"><AdminWardManagementPage /></RequireRole>} />
          <Route path="/admin/departments" element={<RequireRole role="ADMIN_OFFICER"><AdminDepartmentManagementPage /></RequireRole>} />
          <Route path="/admin/workers" element={<RequireRole role="ADMIN_OFFICER"><AdminWorkerManagementPage /></RequireRole>} />
          <Route path="/admin/datasets" element={<RequireRole role="ADMIN_OFFICER"><AdminDatasetStatusPage /></RequireRole>} />

          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </BrowserRouter>
    </QueryClientProvider>
  )
}
