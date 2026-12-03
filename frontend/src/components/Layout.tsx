import React, { useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import {
  Activity,
  AlertOctagon,
  BarChart3,
  Bell,
  Building2,
  Calculator,
  CheckSquare,
  CloudRain,
  Database,
  FileWarning,
  Flame,
  GitBranch,
  History,
  Home,
  Languages,
  ListChecks,
  LogOut,
  Map as MapIcon,
  MapPin,
  Menu,
  PlusCircle,
  Scale,
  ShieldCheck,
  Upload,
  User,
  Users,
  X,
} from 'lucide-react'
import { useAuthStore } from '@/store/authStore'
import { BrandLogo } from '@/components/DataComponents'

interface NavItem {
  to: string
  label: string
  icon: React.ReactNode
}

export function AppLayout({ children }: { children: React.ReactNode }) {
  const { t } = useTranslation()
  const { user, lang, setLang, logout } = useAuthStore()
  const location = useLocation()
  const navigate = useNavigate()
  const [mobileOpen, setMobileOpen] = useState(false)

  const toggleLang = () => setLang(lang === 'ta' ? 'en' : 'ta')

  const publicNav: NavItem[] = [
    { to: '/public', label: t('nav.home'), icon: <Home className="w-4 h-4" /> },
    { to: '/public/report', label: t('nav.report'), icon: <PlusCircle className="w-4 h-4" /> },
    { to: '/public/complaints', label: t('nav.myComplaints'), icon: <ListChecks className="w-4 h-4" /> },
    { to: '/public/nearby', label: t('nav.nearby'), icon: <MapIcon className="w-4 h-4" /> },
    { to: '/public/verify', label: t('nav.verify'), icon: <CheckSquare className="w-4 h-4" /> },
    { to: '/public/notifications', label: t('nav.notifications'), icon: <Bell className="w-4 h-4" /> },
    { to: '/public/profile', label: t('nav.profile'), icon: <User className="w-4 h-4" /> },
  ]

  const workerNav: NavItem[] = [
    { to: '/worker', label: t('nav.workerDash'), icon: <Home className="w-4 h-4" /> },
    { to: '/worker/tasks', label: t('nav.tasks'), icon: <ListChecks className="w-4 h-4" /> },
    { to: '/worker/map', label: t('nav.infraMap'), icon: <MapIcon className="w-4 h-4" /> },
    { to: '/worker/upload-proof', label: t('nav.uploadProof'), icon: <Upload className="w-4 h-4" /> },
    { to: '/worker/history', label: t('nav.history'), icon: <History className="w-4 h-4" /> },
    { to: '/worker/performance', label: t('nav.performance'), icon: <BarChart3 className="w-4 h-4" /> },
  ]

  const adminNav: NavItem[] = [
    { to: '/admin', label: t('nav.overview'), icon: <Home className="w-4 h-4" /> },
    { to: '/admin/heatmap', label: t('nav.heatmap'), icon: <Flame className="w-4 h-4" /> },
    { to: '/admin/departments-performance', label: t('nav.deptPerf'), icon: <BarChart3 className="w-4 h-4" /> },
    { to: '/admin/ownership-graph', label: t('nav.ownershipGraph'), icon: <GitBranch className="w-4 h-4" /> },
    { to: '/admin/ping-pong', label: t('nav.pingPong'), icon: <AlertOctagon className="w-4 h-4" /> },
    { to: '/admin/disputes', label: t('nav.disputes'), icon: <Scale className="w-4 h-4" /> },
    { to: '/admin/suspicious', label: t('nav.suspicious'), icon: <FileWarning className="w-4 h-4" /> },
    { to: '/admin/verification', label: t('nav.verification'), icon: <ShieldCheck className="w-4 h-4" /> },
    { to: '/admin/repairs', label: t('nav.repairs'), icon: <Activity className="w-4 h-4" /> },
    { to: '/admin/budget', label: t('nav.budget'), icon: <Calculator className="w-4 h-4" /> },
    { to: '/admin/predictive', label: t('nav.predictive'), icon: <CloudRain className="w-4 h-4" /> },
    { to: '/admin/audit', label: t('nav.audit'), icon: <ShieldCheck className="w-4 h-4" /> },
    { to: '/admin/wards', label: t('nav.wards'), icon: <MapPin className="w-4 h-4" /> },
    { to: '/admin/departments', label: t('nav.departments'), icon: <Building2 className="w-4 h-4" /> },
    { to: '/admin/workers', label: t('nav.workers'), icon: <Users className="w-4 h-4" /> },
    { to: '/admin/datasets', label: t('nav.datasets'), icon: <Database className="w-4 h-4" /> },
  ]

  const navItems = user?.role === 'ADMIN_OFFICER' ? adminNav : user?.role === 'WORKER' ? workerNav : publicNav

  const handleLogout = async () => {
    await logout()
    navigate('/login')
  }

  return (
    <div className="min-h-screen flex bg-[#F6F8FB]">
      {/* Sidebar Desktop */}
      <aside className="hidden lg:flex lg:flex-col lg:w-64 bg-[#0B2545] text-white shrink-0">
        <div className="p-4 border-b border-white/10">
          <BrandLogo />
          <div className="mt-2 text-[11px] text-teal-200/90 font-medium">{t('pilotCity')}</div>
        </div>
        <nav className="flex-1 overflow-y-auto p-3 space-y-1">
          {navItems.map((item) => {
            const active = location.pathname === item.to
            return (
              <Link
                key={item.to}
                to={item.to}
                className={`flex items-center gap-2.5 px-3 py-2 rounded-lg text-sm transition ${
                  active ? 'bg-[#13A89E] text-white font-semibold' : 'text-slate-200 hover:bg-white/10'
                }`}
              >
                {item.icon}
                <span className="truncate">{item.label}</span>
              </Link>
            )
          })}
        </nav>
        <div className="p-3 border-t border-white/10 text-xs space-y-2">
          {user && (
            <div className="px-2 py-1.5 rounded bg-white/5">
              <div className="font-semibold truncate">{user.full_name}</div>
              <div className="text-[11px] text-teal-200">{user.role} {user.is_synthetic ? '• DEMO' : ''}</div>
            </div>
          )}
          <button
            onClick={handleLogout}
            className="w-full flex items-center justify-center gap-2 px-3 py-2 rounded-lg bg-white/10 hover:bg-red-500/80 transition text-xs font-medium"
          >
            <LogOut className="w-4 h-4" />
            {t('common.logout')}
          </button>
        </div>
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <div className="w-64 bg-[#0B2545] text-white flex flex-col h-full">
            <div className="p-4 flex items-center justify-between border-b border-white/10">
              <BrandLogo />
              <button onClick={() => setMobileOpen(false)}><X className="w-5 h-5" /></button>
            </div>
            <nav className="flex-1 overflow-y-auto p-3 space-y-1">
              {navItems.map((item) => (
                <Link
                  key={item.to}
                  to={item.to}
                  onClick={() => setMobileOpen(false)}
                  className={`flex items-center gap-2.5 px-3 py-2 rounded-lg text-sm ${
                    location.pathname === item.to ? 'bg-[#13A89E] text-white font-semibold' : 'text-slate-200'
                  }`}
                >
                  {item.icon}
                  <span>{item.label}</span>
                </Link>
              ))}
            </nav>
            <div className="p-3 border-t border-white/10">
              <button onClick={handleLogout} className="w-full flex items-center justify-center gap-2 py-2 rounded bg-white/10 text-xs">
                <LogOut className="w-4 h-4" /> {t('common.logout')}
              </button>
            </div>
          </div>
          <div className="flex-1 bg-black/40" onClick={() => setMobileOpen(false)} />
        </div>
      )}

      {/* Main Content */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="h-14 bg-white border-b border-slate-200 px-4 md:px-6 flex items-center justify-between sticky top-0 z-30">
          <div className="flex items-center gap-3">
            <button onClick={() => setMobileOpen(true)} className="lg:hidden p-1.5 rounded-lg border border-slate-200">
              <Menu className="w-5 h-5 text-[#0B2545]" />
            </button>
            <div className="lg:hidden">
              <BrandLogo compact />
            </div>
            <div className="hidden sm:block text-xs text-slate-600">
              <span className="font-semibold text-[#0B2545]">{t('brand')}</span> • {t('tagline')}
            </div>
          </div>

          <div className="flex items-center gap-2.5">
            <button
              onClick={toggleLang}
              data-testid="lang-toggle"
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-[#13A89E] text-[#0B2545] hover:bg-[#13A89E]/10 text-xs font-semibold transition"
            >
              <Languages className="w-4 h-4 text-[#13A89E]" />
              <span>{lang === 'ta' ? 'தமிழ் → EN' : 'EN → தமிழ்'}</span>
            </button>
          </div>
        </header>

        <main className="flex-1 p-4 md:p-6 max-w-7xl w-full mx-auto">
          {children}
        </main>
      </div>
    </div>
  )
}
