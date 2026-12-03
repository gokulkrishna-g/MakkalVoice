import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { Languages, Shield, UserCheck, Wrench, KeyRound, PhoneCall } from 'lucide-react'
import { apiFetch } from '@/lib/api'
import { AuthUser, useAuthStore } from '@/store/authStore'
import { BrandLogo, OriginBadge } from '@/components/DataComponents'

export function LoginPage() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const { lang, setLang, setAuth } = useAuthStore()

  const [tab, setTab] = useState<'PUBLIC' | 'WORKER' | 'ADMIN'>('PUBLIC')
  const [isRegister, setIsRegister] = useState(false)
  const [error, setError] = useState('')
  const [info, setInfo] = useState('')
  const [busy, setBusy] = useState(false)

  // Public state
  const [phone, setPhone] = useState('+919842200001')
  const [fullName, setFullName] = useState('')
  const [otpCode, setOtpCode] = useState('')
  const [otpPreview, setOtpPreview] = useState('')

  // Worker state
  const [workerCode, setWorkerCode] = useState('WRK-RDS-01')
  const [workerPass, setWorkerPass] = useState('Worker@2026')

  // Admin state
  const [adminEmail, setAdminEmail] = useState('admin@makkalvoice.ccmc.gov.in')
  const [adminPass, setAdminPass] = useState('Admin@2026')
  const [adminStep2, setAdminStep2] = useState(false)
  const [adminOtp, setAdminOtp] = useState('')

  const handleRequestPublicOtp = async () => {
    setError(''); setInfo(''); setBusy(true)
    try {
      const res = await apiFetch('/api/auth/otp/request', {
        method: 'POST',
        body: JSON.stringify({ identifier: phone, purpose: 'PUBLIC_LOGIN' }),
      })
      if (res.demo_otp_preview) {
        setOtpPreview(res.demo_otp_preview)
        setOtpCode(res.demo_otp_preview)
      }
      setInfo('OTP generated (valid 10 mins).')
    } catch (e: any) {
      setError(e.message)
    } finally {
      setBusy(false)
    }
  }

  const handlePublicSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError(''); setBusy(true)
    try {
      const endpoint = isRegister ? '/api/auth/public/register' : '/api/auth/public/login'
      const payload = isRegister
        ? { full_name: fullName, phone, otp_code: otpCode, preferred_lang: lang }
        : { phone, otp_code: otpCode }
      const res = await apiFetch<{ access_token: string; user: AuthUser }>(endpoint, {
        method: 'POST',
        body: JSON.stringify(payload),
      })
      setAuth(res.user, res.access_token)
      navigate('/public')
    } catch (e: any) {
      setError(e.message)
    } finally {
      setBusy(false)
    }
  }

  const handleWorkerLogin = async (e: React.FormEvent) => {
    e.preventDefault()
    setError(''); setBusy(true)
    try {
      const res = await apiFetch<{ access_token: string; user: AuthUser }>('/api/auth/worker/login', {
        method: 'POST',
        body: JSON.stringify({ worker_code: workerCode, password: workerPass }),
      })
      setAuth(res.user, res.access_token)
      navigate('/worker')
    } catch (e: any) {
      setError(e.message)
    } finally {
      setBusy(false)
    }
  }

  const handleAdminStep1 = async (e: React.FormEvent) => {
    e.preventDefault()
    setError(''); setInfo(''); setBusy(true)
    try {
      const res = await apiFetch<any>('/api/auth/admin/login-step1', {
        method: 'POST',
        body: JSON.stringify({ email: adminEmail, password: adminPass }),
      })
      setAdminStep2(true)
      if (res.demo_otp_preview) {
        setOtpPreview(res.demo_otp_preview)
        setAdminOtp(res.demo_otp_preview)
      }
      setInfo('Step 1 verified. Enter 2nd-step verification code.')
    } catch (e: any) {
      setError(e.message)
    } finally {
      setBusy(false)
    }
  }

  const handleAdminStep2 = async (e: React.FormEvent) => {
    e.preventDefault()
    setError(''); setBusy(true)
    try {
      const res = await apiFetch<{ access_token: string; user: AuthUser }>('/api/auth/admin/login-step2', {
        method: 'POST',
        body: JSON.stringify({ email: adminEmail, otp_code: adminOtp }),
      })
      setAuth(res.user, res.access_token)
      navigate('/admin')
    } catch (e: any) {
      setError(e.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="min-h-screen bg-[#0B2545] flex flex-col justify-between p-4 md:p-8">
      <div className="max-w-5xl w-full mx-auto flex items-center justify-between text-white">
        <BrandLogo />
        <button
          onClick={() => setLang(lang === 'ta' ? 'en' : 'ta')}
          data-testid="lang-toggle"
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-white/10 hover:bg-white/20 text-xs font-semibold border border-white/20"
        >
          <Languages className="w-4 h-4 text-[#13A89E]" />
          <span>{lang === 'ta' ? 'தமிழ் → EN' : 'EN → தமிழ்'}</span>
        </button>
      </div>

      <div className="max-w-5xl w-full mx-auto my-8 grid md:grid-cols-2 gap-6 items-center">
        <div className="text-white space-y-4">
          <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-[#13A89E]/20 border border-[#13A89E]/40 text-teal-200 text-xs font-medium">
            {t('pilotCity')}
          </div>
          <h1 className="text-3xl md:text-4xl font-bold leading-tight">
            MakkalVoice <span className="text-[#13A89E]">மக்கள் குரல்</span>
          </h1>
          <p className="text-slate-200 text-sm md:text-base">{t('tagline')} — {t('taglineEn')}</p>
          <div className="grid grid-cols-2 gap-3 pt-2 text-xs">
            <div className="p-3 rounded-xl bg-white/5 border border-white/10">
              <div className="font-semibold text-teal-300">100 CCMC Wards</div>
              <div className="text-slate-300 mt-0.5">PostGIS ward boundaries & 35k+ OSM roads</div>
            </div>
            <div className="p-3 rounded-xl bg-white/5 border border-white/10">
              <div className="font-semibold text-teal-300">Ownership Intelligence</div>
              <div className="text-slate-300 mt-0.5">Ping-pong detection & AI dispute resolution</div>
            </div>
            <div className="p-3 rounded-xl bg-white/5 border border-white/10">
              <div className="font-semibold text-teal-300">TN PWD 2025-26 SOR</div>
              <div className="text-slate-300 mt-0.5">+10% Coimbatore Corp rate budget engine</div>
            </div>
            <div className="p-3 rounded-xl bg-white/5 border border-white/10">
              <div className="font-semibold text-teal-300">Image Forensics</div>
              <div className="text-slate-300 mt-0.5">pHash duplicates, EXIF & SSIM verification</div>
            </div>
          </div>
        </div>

        <div className="bg-white rounded-2xl shadow-xl p-6 space-y-5">
          <div className="grid grid-cols-3 gap-1.5 p-1 bg-slate-100 rounded-xl text-xs font-semibold">
            <button
              type="button"
              onClick={() => { setTab('PUBLIC'); setError(''); setInfo('') }}
              className={`py-2 px-2 rounded-lg flex items-center justify-center gap-1.5 ${tab === 'PUBLIC' ? 'bg-[#0B2545] text-white' : 'text-slate-600'}`}
            >
              <UserCheck className="w-3.5 h-3.5" /> {t('auth.publicTab')}
            </button>
            <button
              type="button"
              onClick={() => { setTab('WORKER'); setError(''); setInfo('') }}
              className={`py-2 px-2 rounded-lg flex items-center justify-center gap-1.5 ${tab === 'WORKER' ? 'bg-[#0B2545] text-white' : 'text-slate-600'}`}
            >
              <Wrench className="w-3.5 h-3.5" /> {t('auth.workerTab')}
            </button>
            <button
              type="button"
              onClick={() => { setTab('ADMIN'); setError(''); setInfo('') }}
              className={`py-2 px-2 rounded-lg flex items-center justify-center gap-1.5 ${tab === 'ADMIN' ? 'bg-[#0B2545] text-white' : 'text-slate-600'}`}
            >
              <Shield className="w-3.5 h-3.5" /> {t('auth.adminTab')}
            </button>
          </div>

          {error && <div className="p-3 rounded-lg bg-red-50 border border-red-200 text-red-700 text-xs">{error}</div>}
          {info && <div className="p-3 rounded-lg bg-teal-50 border border-teal-200 text-teal-800 text-xs">{info} {otpPreview && <strong className="ml-1">Demo OTP: {otpPreview}</strong>}</div>}

          {tab === 'PUBLIC' && (
            <form onSubmit={handlePublicSubmit} className="space-y-3.5">
              <div className="flex justify-between items-center text-xs">
                <span className="font-semibold text-[#0B2545]">{isRegister ? t('auth.registerTitle') : t('auth.publicTab')}</span>
                <button type="button" onClick={() => setIsRegister(!isRegister)} className="text-[#13A89E] font-semibold hover:underline">
                  {isRegister ? 'Existing citizen? Login' : 'New citizen? Register'}
                </button>
              </div>
              {isRegister && (
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">Full Name</label>
                  <input value={fullName} onChange={(e) => setFullName(e.target.value)} required className="w-full px-3 py-2 border rounded-lg text-sm" placeholder="Kavitha S" />
                </div>
              )}
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">{t('auth.phoneLabel')}</label>
                <div className="flex gap-2">
                  <input value={phone} onChange={(e) => setPhone(e.target.value)} required className="flex-1 px-3 py-2 border rounded-lg text-sm" placeholder="+919842200001" />
                  <button type="button" onClick={handleRequestPublicOtp} disabled={busy} className="px-3 py-2 rounded-lg bg-[#13A89E] text-white text-xs font-semibold flex items-center gap-1">
                    <PhoneCall className="w-3.5 h-3.5" /> {t('auth.requestOtp')}
                  </button>
                </div>
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">{t('auth.otpLabel')}</label>
                <input value={otpCode} onChange={(e) => setOtpCode(e.target.value)} required className="w-full px-3 py-2 border rounded-lg text-sm" placeholder="6-digit OTP" />
              </div>
              <button type="submit" disabled={busy} className="w-full py-2.5 rounded-lg bg-[#0B2545] hover:bg-[#0B2545]/90 text-white text-sm font-semibold">
                {t('auth.verifyLogin')}
              </button>
              <div className="pt-2 border-t flex items-center justify-between text-[11px] text-slate-500">
                <span>Demo Citizen: +919842200001</span>
                <OriginBadge origin="SYNTHETIC" />
              </div>
            </form>
          )}

          {tab === 'WORKER' && (
            <form onSubmit={handleWorkerLogin} className="space-y-3.5">
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">{t('auth.workerId')}</label>
                <input value={workerCode} onChange={(e) => setWorkerCode(e.target.value)} required className="w-full px-3 py-2 border rounded-lg text-sm" />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">{t('auth.password')}</label>
                <input type="password" value={workerPass} onChange={(e) => setWorkerPass(e.target.value)} required className="w-full px-3 py-2 border rounded-lg text-sm" />
              </div>
              <button type="submit" disabled={busy} className="w-full py-2.5 rounded-lg bg-[#0B2545] text-white text-sm font-semibold">
                {t('common.login')}
              </button>
              <div className="pt-2 border-t flex items-center justify-between text-[11px] text-slate-500">
                <span>Demo: WRK-RDS-01 / WRK-SWD-01 (Worker@2026)</span>
                <OriginBadge origin="SYNTHETIC" />
              </div>
            </form>
          )}

          {tab === 'ADMIN' && (
            <form onSubmit={adminStep2 ? handleAdminStep2 : handleAdminStep1} className="space-y-3.5">
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">{t('auth.email')}</label>
                <input type="email" value={adminEmail} onChange={(e) => setAdminEmail(e.target.value)} required disabled={adminStep2} className="w-full px-3 py-2 border rounded-lg text-sm" />
              </div>
              {!adminStep2 ? (
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">{t('auth.password')}</label>
                  <input type="password" value={adminPass} onChange={(e) => setAdminPass(e.target.value)} required className="w-full px-3 py-2 border rounded-lg text-sm" />
                </div>
              ) : (
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">2FA Verification Code</label>
                  <input value={adminOtp} onChange={(e) => setAdminOtp(e.target.value)} required className="w-full px-3 py-2 border rounded-lg text-sm" placeholder="Enter 2FA OTP" />
                </div>
              )}
              <button type="submit" disabled={busy} className="w-full py-2.5 rounded-lg bg-[#0B2545] text-white text-sm font-semibold flex items-center justify-center gap-2">
                <KeyRound className="w-4 h-4" />
                {adminStep2 ? t('auth.verifyLogin') : 'Step 1: Verify Password & Issue 2FA'}
              </button>
              <div className="pt-2 border-t flex items-center justify-between text-[11px] text-slate-500">
                <span>Demo Officer: admin@makkalvoice.ccmc.gov.in / Admin@2026</span>
                <OriginBadge origin="SYNTHETIC" />
              </div>
            </form>
          )}
        </div>
      </div>

      <div className="max-w-5xl w-full mx-auto text-center text-xs text-slate-400">
        MakkalVoice (மக்கள் குரல்) • Coimbatore City Municipal Corporation Civic Intelligence Pilot
      </div>
    </div>
  )
}
