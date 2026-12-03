import { useState } from 'react'
import { Link, useParams, useNavigate } from 'react-router-dom'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { CheckCircle2, Clock, MapPin, Mic, Upload, AlertTriangle } from 'lucide-react'
import { apiFetch } from '@/lib/api'
import { useAuthStore } from '@/store/authStore'
import { DataPanel, OriginBadge, StatusBadge } from '@/components/DataComponents'
import { LeafletMap } from '@/components/LeafletMap'

const CATEGORIES = [
  'Pothole / Road Damage',
  'Drainage Overflow / Flooding',
  'Water Supply / Pipe Leak',
  'Solid Waste / Garbage',
  'Street Light Failure',
  'Public Toilet / Sanitation',
]

export function PublicHomePage() {
  const { t } = useTranslation()
  const { user } = useAuthStore()
  const { data: wards, isLoading: wardsLoading } = useQuery({ queryKey: ['wards'], queryFn: () => apiFetch('/api/gis/wards') })
  const { data: myComplaints, isLoading: compLoading } = useQuery({ queryKey: ['my-complaints'], queryFn: () => apiFetch('/api/complaints?mine=true') })
  const { data: nearby } = useQuery({ queryKey: ['nearby'], queryFn: () => apiFetch('/api/complaints/nearby') })

  const mine = myComplaints || []
  const closed = mine.filter((c: any) => c.status === 'VERIFIED_CLOSED').length
  const pendingVerify = mine.filter((c: any) => c.status === 'REPAIR_UPLOADED').length

  return (
    <div className="space-y-6">
      <div className="bg-[#0B2545] text-white rounded-2xl p-6 flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-xl md:text-2xl font-bold">{t('brand')} — {user?.full_name}</h1>
          <p className="text-sm text-teal-200 mt-1">{t('pilotCity')} • {t('tagline')}</p>
        </div>
        <Link to="/public/report" className="px-4 py-2.5 rounded-xl bg-[#13A89E] hover:bg-[#13A89E]/90 text-white text-sm font-semibold">
          + {t('nav.report')}
        </Link>
      </div>

      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <div className="bg-white p-4 rounded-xl border border-slate-200">
          <div className="text-xs text-slate-500">My Complaints</div>
          <div className="text-2xl font-bold text-[#0B2545] mt-1">{mine.length}</div>
        </div>
        <div className="bg-white p-4 rounded-xl border border-slate-200">
          <div className="text-xs text-slate-500">Awaiting My Confirmation</div>
          <div className="text-2xl font-bold text-amber-600 mt-1">{pendingVerify}</div>
        </div>
        <div className="bg-white p-4 rounded-xl border border-slate-200">
          <div className="text-xs text-slate-500">Verified Closed</div>
          <div className="text-2xl font-bold text-emerald-600 mt-1">{closed}</div>
        </div>
        <div className="bg-white p-4 rounded-xl border border-slate-200">
          <div className="text-xs text-slate-500">Coimbatore Wards</div>
          <div className="text-2xl font-bold text-[#13A89E] mt-1">{wards?.features?.length || 100}</div>
        </div>
      </div>

      <DataPanel
        title="Coimbatore Ward Boundaries & Nearby Issues"
        origin="REAL"
        source="CCMC Ward Boundary KML (100 wards) + Live Complaints"
        units="WGS84 Coordinates"
        loading={wardsLoading || compLoading}
      >
        <LeafletMap
          wardsGeoJson={wards}
          markers={(nearby || []).map((c: any) => ({
            id: c.id,
            lat: c.latitude,
            lon: c.longitude,
            title: `${c.ticket_number}: ${c.title}`,
            subtitle: `${c.category} • ${c.status}`,
            status: c.status,
            is_synthetic: c.is_synthetic,
          }))}
          height="380px"
        />
      </DataPanel>
    </div>
  )
}

export function PublicReportPage() {
  const navigate = useNavigate()
  const qc = useQueryClient()
  const { lang } = useAuthStore()
  const { data: wards } = useQuery({ queryKey: ['wards'], queryFn: () => apiFetch('/api/gis/wards') })

  const [category, setCategory] = useState(CATEGORIES[0])
  const [title, setTitle] = useState('')
  const [description, setDescription] = useState('')
  const [severity, setSeverity] = useState('HIGH')
  const [lat, setLat] = useState(11.0168)
  const [lon, setLon] = useState(76.9558)
  const [addressText, setAddressText] = useState('Gandhipuram, Coimbatore')
  const [privacyBlur, setPrivacyBlur] = useState(false)
  const [consentGiven, setConsentGiven] = useState(true)
  const [photo, setPhoto] = useState<File | null>(null)
  const [voice, setVoice] = useState<File | null>(null)
  const [video, setVideo] = useState<File | null>(null)
  const [err, setErr] = useState('')

  const { data: ownershipPreview } = useQuery({
    queryKey: ['ownership-preview', lat, lon, category, title],
    queryFn: () =>
      apiFetch(
        `/api/gis/ownership-preview?lat=${lat}&lon=${lon}&category=${encodeURIComponent(category)}&title=${encodeURIComponent(title || category)}`
      ),
  })

  const submitMut = useMutation({
    mutationFn: async () => {
      const fd = new FormData()
      fd.append('category', category)
      fd.append('title', title)
      fd.append('description', description)
      fd.append('severity', severity)
      fd.append('language', lang)
      fd.append('latitude', String(lat))
      fd.append('longitude', String(lon))
      fd.append('address_text', addressText)
      fd.append('privacy_location_blurred', String(privacyBlur))
      fd.append('consent_given', String(consentGiven))
      if (photo) fd.append('photo', photo)
      if (voice) fd.append('voice_note', voice)
      if (video) fd.append('video', video)
      return apiFetch('/api/complaints', { method: 'POST', body: fd })
    },
    onSuccess: (res) => {
      qc.invalidateQueries({ queryKey: ['my-complaints'] })
      navigate(`/public/complaints/${res.id}`)
    },
    onError: (e: any) => setErr(e.message),
  })

  return (
    <div className="grid lg:grid-cols-2 gap-6">
      <DataPanel title="Report a Civic Problem" origin="REAL" source="CCMC Citizen Intake + PostGIS Ward Matcher">
        <form
          onSubmit={(e) => {
            e.preventDefault()
            setErr('')
            submitMut.mutate()
          }}
          className="space-y-4"
        >
          {err && <div className="p-3 rounded bg-red-50 text-red-700 text-xs">{err}</div>}
          <div>
            <label className="block text-xs font-semibold mb-1">Issue Category</label>
            <select value={category} onChange={(e) => setCategory(e.target.value)} className="w-full border rounded-lg px-3 py-2 text-sm">
              {CATEGORIES.map((c) => <option key={c} value={c}>{c}</option>)}
            </select>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold mb-1">Severity</label>
              <select value={severity} onChange={(e) => setSeverity(e.target.value)} className="w-full border rounded-lg px-3 py-2 text-sm">
                <option value="LOW">LOW</option>
                <option value="MEDIUM">MEDIUM</option>
                <option value="HIGH">HIGH</option>
                <option value="CRITICAL">CRITICAL</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-semibold mb-1">Landmark / Street</label>
              <input value={addressText} onChange={(e) => setAddressText(e.target.value)} className="w-full border rounded-lg px-3 py-2 text-sm" />
            </div>
          </div>
          <div>
            <label className="block text-xs font-semibold mb-1">Title (Tamil or English)</label>
            <input value={title} onChange={(e) => setTitle(e.target.value)} required minLength={4} className="w-full border rounded-lg px-3 py-2 text-sm" placeholder="e.g., Deep pothole near RS Puram DB Road" />
          </div>
          <div>
            <label className="block text-xs font-semibold mb-1">Description</label>
            <textarea value={description} onChange={(e) => setDescription(e.target.value)} required minLength={8} rows={3} className="w-full border rounded-lg px-3 py-2 text-sm" placeholder="Describe the issue clearly..." />
          </div>

          <div className="grid grid-cols-3 gap-2 text-xs">
            <label className="border rounded-lg p-2.5 cursor-pointer hover:bg-slate-50 flex flex-col items-center gap-1 text-center">
              <Upload className="w-4 h-4 text-[#13A89E]" />
              <span>{photo ? photo.name.slice(0, 14) : 'Before Photo'}</span>
              <input type="file" accept="image/*" className="hidden" onChange={(e) => setPhoto(e.target.files?.[0] || null)} />
            </label>
            <label className="border rounded-lg p-2.5 cursor-pointer hover:bg-slate-50 flex flex-col items-center gap-1 text-center">
              <Mic className="w-4 h-4 text-[#13A89E]" />
              <span>{voice ? voice.name.slice(0, 14) : 'Voice Note'}</span>
              <input type="file" accept="audio/*" className="hidden" onChange={(e) => setVoice(e.target.files?.[0] || null)} />
            </label>
            <label className="border rounded-lg p-2.5 cursor-pointer hover:bg-slate-50 flex flex-col items-center gap-1 text-center">
              <Upload className="w-4 h-4 text-[#0B2545]" />
              <span>{video ? video.name.slice(0, 14) : 'Before Video'}</span>
              <input type="file" accept="video/*" className="hidden" onChange={(e) => setVideo(e.target.files?.[0] || null)} />
            </label>
          </div>

          <div className="space-y-2 text-xs bg-slate-50 p-3 rounded-lg border">
            <label className="flex items-center gap-2">
              <input type="checkbox" checked={privacyBlur} onChange={(e) => setPrivacyBlur(e.target.checked)} />
              <span>Enable privacy-conscious location rounding & face/plate blur on public map</span>
            </label>
            <label className="flex items-center gap-2 font-medium">
              <input type="checkbox" checked={consentGiven} onChange={(e) => setConsentGiven(e.target.checked)} required />
              <span>I consent to upload civic media & GPS metadata for CCMC municipal verification</span>
            </label>
          </div>

          <button type="submit" disabled={submitMut.isPending} className="w-full py-2.5 rounded-xl bg-[#0B2545] hover:bg-[#0B2545]/90 text-white font-semibold text-sm">
            {submitMut.isPending ? 'Submitting...' : 'Submit Complaint'}
          </button>
        </form>
      </DataPanel>

      <div className="space-y-4">
        <DataPanel title="Click Map to Pick GPS Location" origin="REAL" source="CCMC Ward Boundaries (EPSG:4326)" units="Lat/Lon">
          <LeafletMap
            wardsGeoJson={wards}
            pickLocation={{ lat, lon }}
            onPickLocation={(la, lo) => { setLat(la); setLon(lo) }}
            height="300px"
          />
          <div className="mt-2 text-xs text-slate-600 flex items-center gap-2">
            <MapPin className="w-4 h-4 text-[#13A89E]" />
            Selected GPS: <strong>{lat}, {lon}</strong>
          </div>
        </DataPanel>

        {ownershipPreview && (
          <DataPanel title="Department & Expected Resolution Timeline (Live Preview)" origin="REAL" source="PostGIS Nearby Assets + Department SLA Rules">
            <div className="text-xs space-y-2.5">
              <div className="flex items-center justify-between gap-2">
                <div>
                  <div className="font-semibold text-[#0B2545]">{ownershipPreview.recommended_department?.department_name}</div>
                  <div className="text-[11px] text-slate-500">{ownershipPreview.recommended_department?.department_name_ta}</div>
                </div>
                <span className="px-2 py-0.5 rounded bg-teal-100 text-teal-800 font-semibold shrink-0">
                  {Math.round((ownershipPreview.recommended_department?.confidence || 0) * 100)}% confidence
                </span>
              </div>
              <div className="p-2.5 rounded-lg bg-teal-50 border border-teal-200 flex items-center gap-2 text-[#0B2545]">
                <Clock className="w-4 h-4 text-[#13A89E] shrink-0" />
                <span>
                  Expected to be solved within <strong>{ownershipPreview.recommended_department?.sla_hours || 72} hours</strong> (approx. {Math.max(1, Math.round((ownershipPreview.recommended_department?.sla_hours || 72) / 24))} day(s))
                </span>
              </div>
              <p className="text-slate-600">{ownershipPreview.reasoning_summary}</p>
              {ownershipPreview.nearby_assets?.length > 0 && (
                <div className="pt-1 border-t">
                  <div className="font-semibold text-slate-700 mb-1">Nearby OSM Assets ({ownershipPreview.nearby_assets.length}):</div>
                  {ownershipPreview.nearby_assets.slice(0, 3).map((a: any) => (
                    <div key={a.asset_code} className="text-[11px] text-slate-500">
                      • {a.name} ({a.asset_type}, {a.distance_m}m) — [{a.verification_status}]
                    </div>
                  ))}
                </div>
              )}
            </div>
          </DataPanel>
        )}
      </div>
    </div>
  )
}

export function PublicComplaintsListPage({ onlyPendingVerify = false }: { onlyPendingVerify?: boolean }) {
  const { data, isLoading, error } = useQuery({
    queryKey: ['my-complaints'],
    queryFn: () => apiFetch('/api/complaints?mine=true'),
  })
  const rows = (data || [])
    .filter((c: any) => !onlyPendingVerify || c.status !== 'VERIFIED_CLOSED')
    .sort((a: any, b: any) => (a.status === 'REPAIR_UPLOADED' ? -1 : b.status === 'REPAIR_UPLOADED' ? 1 : 0))

  return (
    <DataPanel
      title={onlyPendingVerify ? 'Before / After Repair Verification (Post After Photo or Confirm)' : 'My Submitted Complaints'}
      origin="REAL"
      source="MakkalVoice Complaints Database"
      loading={isLoading}
      error={error}
      isEmpty={rows.length === 0}
    >
      <div className="space-y-3">
        {rows.map((c: any) => (
          <Link
            key={c.id}
            to={`/public/complaints/${c.id}`}
            className="block p-4 rounded-xl border border-slate-200 hover:border-[#13A89E] transition bg-white"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="font-semibold text-sm text-[#0B2545]">
                {c.ticket_number} — {c.title}
              </div>
              <div className="flex items-center gap-2">
                {c.is_synthetic && <OriginBadge origin="SYNTHETIC" />}
                {typeof c.priority_weight === 'number' && c.priority_weight < 1.0 && (
                  <span className="px-2 py-0.5 rounded bg-amber-100 text-amber-800 text-[10px] font-semibold">
                    Reduced Focus ({Math.round(c.priority_weight * 100)}%)
                  </span>
                )}
                <StatusBadge status={c.status} />
                <StatusBadge status={c.verification_status} />
              </div>
            </div>
            <div className="text-xs text-slate-500 mt-1 flex flex-wrap gap-x-3 gap-y-1">
              <span>{c.category} • {c.ward_name || 'Coimbatore'}</span>
              <span>Dept: <strong>{c.primary_department_name || 'Unassigned'}</strong></span>
              {c.expected_resolution_hours && (
                <span className="text-[#13A89E] font-medium">
                  Target Solve: {c.expected_resolution_hours}h {c.expected_resolution_at ? `(by ${new Date(c.expected_resolution_at).toLocaleDateString()})` : ''}
                </span>
              )}
            </div>
          </Link>
        ))}
      </div>
    </DataPanel>
  )
}

export function PublicComplaintDetailPage() {
  const { id } = useParams()
  const qc = useQueryClient()
  const { user } = useAuthStore()
  const [feedback, setFeedback] = useState('')
  const [rating, setRating] = useState(5)
  const [afterFile, setAfterFile] = useState<File | null>(null)
  const [afterNotes, setAfterNotes] = useState('After-repair photo uploaded by citizen for verification')
  const [msg, setMsg] = useState('')

  const { data: c, isLoading, error } = useQuery({
    queryKey: ['complaint', id],
    queryFn: () => apiFetch(`/api/complaints/${id}`),
  })

  const afterUploadMut = useMutation({
    mutationFn: () => {
      if (!afterFile) throw new Error('Please select an after-repair photo first')
      const fd = new FormData()
      fd.append('notes', afterNotes)
      fd.append('after_photo', afterFile)
      return apiFetch(`/api/complaints/${id}/citizen-after-proof`, { method: 'POST', body: fd })
    },
    onSuccess: (res) => {
      setAfterFile(null)
      setMsg(`After photo uploaded & compared: ${res.verification.verification_result} — ${res.verification.verification_reason}`)
      qc.invalidateQueries({ queryKey: ['complaint', id] })
    },
    onError: (e: any) => setMsg(e.message),
  })

  const confirmMut = useMutation({
    mutationFn: (confirmed: boolean) =>
      apiFetch(`/api/complaints/${id}/confirm`, {
        method: 'POST',
        body: JSON.stringify({ confirmed, rating, feedback }),
      }),
    onSuccess: (res) => {
      setMsg(`Updated status: ${res.status}`)
      qc.invalidateQueries({ queryKey: ['complaint', id] })
    },
    onError: (e: any) => setMsg(e.message),
  })

  const isVideoUrl = (u: string) => /\.(mp4|webm|ogg)$/i.test(u)
  const beforeEvidenceList = (c?.evidence || []).filter((e: any) =>
    ['BEFORE', 'BEFORE_VIDEO', 'BEFORE_VIDEO_FRAME'].includes(e.evidence_role)
  )
  const beforeMedia: string[] = beforeEvidenceList.length
    ? beforeEvidenceList.map((e: any) => e.file_url)
    : (c?.media_urls || [])
  const latestProof = c?.repair_proofs?.[0]
  const isOwner = Boolean(c && user && c.citizen_id === user.id)
  const canConfirm = Boolean(
    c &&
      c.status !== 'VERIFIED_CLOSED' &&
      latestProof &&
      latestProof.verification_result === 'ELIGIBLE_FOR_VERIFICATION'
  )

  return (
    <DataPanel title={`Complaint ${c?.ticket_number || ''}`} origin={c?.is_synthetic ? 'SYNTHETIC' : 'REAL'} source="MakkalVoice Ticket Ledger" loading={isLoading} error={error}>
      {c && (
        <div className="space-y-6">
          <div className="flex flex-wrap justify-between gap-3 items-start">
            <div>
              <h2 className="text-lg font-bold text-[#0B2545]">{c.title}</h2>
              <p className="text-sm text-slate-600 mt-1">{c.description}</p>
              <div className="text-xs text-slate-500 mt-2">
                {c.ward_name} ({c.zone_name}) • Dept: <strong>{c.primary_department_name}</strong> • GPS: {c.latitude}, {c.longitude}
              </div>
            </div>
            <div className="flex gap-2">
              <StatusBadge status={c.status} />
              <StatusBadge status={c.verification_status} />
            </div>
          </div>

          <div className="p-4 rounded-xl bg-teal-50/80 border border-teal-200 flex flex-wrap items-center justify-between gap-3 text-xs">
            <div className="flex items-center gap-2.5 text-[#0B2545]">
              <Clock className="w-5 h-5 text-[#13A89E] shrink-0" />
              <div>
                <div className="font-bold">
                  Assigned Department: {c.primary_department_name} ({c.primary_department_name_ta})
                </div>
                <div className="text-slate-600 mt-0.5">
                  Expected Resolution Window: <strong>Within {c.expected_resolution_hours || 72} hours</strong>
                  {c.expected_resolution_at ? ` • Target Completion: ${new Date(c.expected_resolution_at).toLocaleString()}` : ''}
                </div>
              </div>
            </div>
            <StatusBadge status={c.status} />
          </div>

          {c.is_flagged_suspicious && (
            <div className="p-3 rounded-lg bg-amber-50 border border-amber-200 text-xs text-amber-800 flex items-center gap-2">
              <AlertTriangle className="w-4 h-4 shrink-0" />
              <span>{c.verification_notes}</span>
            </div>
          )}

          <div className="grid md:grid-cols-2 gap-4">
            <div className="border rounded-xl p-4 space-y-3">
              <h4 className="font-semibold text-xs uppercase text-slate-500">Before Evidence (Image / Video Posted by You)</h4>
              {beforeMedia.length > 0 ? (
                <div className="space-y-2">
                  {beforeMedia.map((u: string, i: number) =>
                    isVideoUrl(u) ? (
                      <video key={i} src={u} controls className="w-full max-h-56 rounded border bg-black" />
                    ) : (
                      <img key={i} src={u} alt={`Before evidence ${i + 1}`} className="max-h-48 w-full object-cover rounded border" />
                    )
                  )}
                </div>
              ) : (
                <div className="text-xs text-slate-500">No before image or video was attached when filing.</div>
              )}

              <div className="pt-3 border-t">
                <h4 className="font-semibold text-xs uppercase text-slate-500 mb-2">Department Subtasks ({c.assignments?.length || 0})</h4>
                <div className="space-y-2 text-xs">
                  {c.assignments?.map((a: any) => (
                    <div key={a.id} className="flex justify-between items-center p-2 bg-slate-50 rounded">
                      <div>
                        <span className="font-semibold">{a.role_type}:</span> {a.department_name}
                        <div className="text-slate-500">{a.subtask_title}</div>
                        {a.due_at && <div className="text-[11px] text-[#13A89E]">Due: {new Date(a.due_at).toLocaleString()}</div>}
                      </div>
                      <StatusBadge status={a.status} />
                    </div>
                  ))}
                </div>
              </div>
            </div>

            <div className="border rounded-xl p-4 space-y-4">
              <h4 className="font-semibold text-xs uppercase text-slate-500">After Evidence & Comparison (Worker or You)</h4>
              {c.repair_proofs?.length ? (
                <div className="space-y-4">
                  {c.repair_proofs.map((p: any) => (
                    <div key={p.id} className="p-3 rounded-lg border bg-slate-50/70 space-y-2 text-xs">
                      <div className="flex flex-wrap justify-between items-center gap-1">
                        <span className="font-semibold text-[#0B2545]">
                          {p.submitted_by_role === 'PUBLIC' ? 'Posted by You (Citizen)' : `Posted by Field Worker (${p.submitted_by_name})`}
                        </span>
                        <div className="flex flex-wrap gap-1">
                          {p.image_match_result && <StatusBadge status={p.image_match_result} />}
                          {p.problem_resolution_result && <StatusBadge status={p.problem_resolution_result} />}
                          <StatusBadge status={p.verification_result} />
                        </div>
                      </div>
                      <div className="grid grid-cols-2 gap-2">
                        {p.before_image_url && !isVideoUrl(p.before_image_url) && (
                          <div>
                            <div className="text-[10px] text-slate-500 mb-0.5">Before (Complaint #{p.complaint_id})</div>
                            <img src={p.before_image_url} alt="Before" className="h-28 w-full object-cover rounded border" />
                          </div>
                        )}
                        <div>
                          <div className="text-[10px] text-slate-500 mb-0.5">After (Complaint #{p.complaint_id})</div>
                          <img src={p.after_image_url} alt="After" className="h-28 w-full object-cover rounded border" />
                        </div>
                      </div>
                      <div className="grid grid-cols-2 md:grid-cols-4 gap-1 text-[11px] text-slate-600 bg-white p-2 rounded border">
                        <span>Scene Continuity: <strong>{p.scene_continuity_score ?? 'N/A'}</strong></span>
                        <span>Resolved Score: <strong>{p.after_resolved_score ?? 'N/A'}</strong></span>
                        <span>SSIM: <strong>{p.ssim_similarity ?? 'N/A'}</strong></span>
                        <span>GPS Dist: <strong>{p.distance_from_complaint_m != null ? `${p.distance_from_complaint_m}m` : 'No EXIF GPS'}</strong></span>
                      </div>
                      <p className="text-slate-600">{p.verification_reason}</p>
                    </div>
                  ))}
                </div>
              ) : (
                <div className="text-xs text-slate-500">No after-repair image uploaded yet by worker or citizen.</div>
              )}

              {isOwner && c.status !== 'VERIFIED_CLOSED' && (
                <div className="p-3 rounded-lg border border-dashed border-[#13A89E] bg-slate-50 space-y-2.5 text-xs">
                  <div className="font-semibold text-[#0B2545]">Upload Your Own After-Repair Image & Compare</div>
                  <input type="file" accept="image/*" onChange={(e) => setAfterFile(e.target.files?.[0] || null)} className="w-full" />
                  <input value={afterNotes} onChange={(e) => setAfterNotes(e.target.value)} className="w-full border rounded px-2.5 py-1.5" placeholder="Notes about current site condition..." />
                  <button
                    type="button"
                    onClick={() => afterUploadMut.mutate()}
                    disabled={!afterFile || afterUploadMut.isPending}
                    className="px-3 py-1.5 rounded bg-[#0B2545] disabled:opacity-50 text-white font-semibold"
                  >
                    {afterUploadMut.isPending ? 'Comparing...' : 'Upload After Image & Verify'}
                  </button>
                </div>
              )}
            </div>
          </div>

          {canConfirm && (
            <div className="p-4 rounded-xl bg-teal-50 border border-teal-200 space-y-3">
              <div className="font-semibold text-sm text-[#0B2545] flex items-center gap-2">
                <CheckCircle2 className="w-4 h-4 text-[#13A89E]" /> Verify & Confirm Completed Repair
              </div>
              <div className="flex flex-wrap gap-3 items-center text-xs">
                <label>Rating:
                  <select value={rating} onChange={(e) => setRating(Number(e.target.value))} className="ml-2 border rounded px-2 py-1">
                    {[5, 4, 3, 2, 1].map((r) => <option key={r} value={r}>{r} ★</option>)}
                  </select>
                </label>
                <input value={feedback} onChange={(e) => setFeedback(e.target.value)} placeholder="Your verification feedback..." className="flex-1 border rounded px-3 py-1.5" />
                <button onClick={() => confirmMut.mutate(true)} className="px-3 py-1.5 rounded bg-emerald-600 text-white font-semibold">Confirm Solved</button>
                <button onClick={() => confirmMut.mutate(false)} className="px-3 py-1.5 rounded bg-red-600 text-white font-semibold">Dispute Repair</button>
              </div>
              {msg && <div className="text-xs font-medium text-[#0B2545]">{msg}</div>}
            </div>
          )}
          {!canConfirm && msg && <div className="text-xs font-medium text-[#0B2545]">{msg}</div>}
        </div>
      )}
    </DataPanel>
  )
}

export function PublicNearbyMapPage() {
  const { data: wards } = useQuery({ queryKey: ['wards'], queryFn: () => apiFetch('/api/gis/wards') })
  const { data: roads } = useQuery({ queryKey: ['roads-sample'], queryFn: () => apiFetch('/api/gis/roads?limit=350') })
  const { data: nearby, isLoading, error } = useQuery({ queryKey: ['nearby'], queryFn: () => apiFetch('/api/complaints/nearby?radius_m=15000') })

  return (
    <DataPanel
      title="Coimbatore Nearby Civic Issues Map"
      origin="REAL"
      source="CCMC Wards + OSM Roads + PostGIS ST_DWithin"
      units="Meters / WGS84"
      loading={isLoading}
      error={error}
    >
      <LeafletMap
        wardsGeoJson={wards}
        roadsGeoJson={roads}
        markers={(nearby || []).map((c: any) => ({
          id: c.id,
          lat: c.latitude,
          lon: c.longitude,
          title: `${c.ticket_number}: ${c.title}`,
          subtitle: `${c.category} (${c.distance_m}m)`,
          status: c.status,
          is_synthetic: c.is_synthetic,
        }))}
        height="520px"
      />
    </DataPanel>
  )
}

export function PublicNotificationsPage() {
  const qc = useQueryClient()
  const { data, isLoading, error } = useQuery({ queryKey: ['notifications'], queryFn: () => apiFetch('/api/notifications') })
  const readMut = useMutation({
    mutationFn: (id: number) => apiFetch(`/api/notifications/${id}/read`, { method: 'PATCH' }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['notifications'] }),
  })
  return (
    <DataPanel title="Notifications" origin="REAL" source="MakkalVoice Notification Service" loading={isLoading} error={error} isEmpty={!data?.length}>
      <div className="space-y-2.5">
        {(data || []).map((n: any) => (
          <div key={n.id} className={`p-3.5 rounded-xl border flex justify-between items-start gap-3 ${n.is_read ? 'bg-white' : 'bg-teal-50/60 border-[#13A89E]'}`}>
            <div>
              <div className="font-semibold text-sm text-[#0B2545]">{n.title} <span className="text-xs text-slate-500">• {n.title_ta}</span></div>
              <div className="text-xs text-slate-600 mt-0.5">{n.message}</div>
            </div>
            {!n.is_read && (
              <button onClick={() => readMut.mutate(n.id)} className="text-xs text-[#13A89E] font-semibold shrink-0">Mark Read</button>
            )}
          </div>
        ))}
      </div>
    </DataPanel>
  )
}

export function PublicProfilePage() {
  const { user: storeUser, lang, setLang } = useAuthStore()
  const { data: liveUser } = useQuery({ queryKey: ['auth-me'], queryFn: () => apiFetch('/api/auth/me') })
  const { data: myComplaints } = useQuery({ queryKey: ['my-complaints'], queryFn: () => apiFetch('/api/complaints?mine=true') })

  const u = liveUser || storeUser
  const strikes = u?.plagiarism_strikes ?? 0
  const focusScore = typeof u?.focus_priority_score === 'number' ? u.focus_priority_score : 1.0
  const focusPct = Math.round(focusScore * 100)
  const fakeTickets = (myComplaints || []).filter((c: any) => c.is_marked_fake_plagiarism)

  return (
    <DataPanel title="Citizen Profile & Language Settings" origin={u?.is_synthetic ? 'SYNTHETIC' : 'REAL'} source="User Account Registry">
      {u && (
        <div className="space-y-5 text-sm">
          <div className="space-y-2">
            <div><strong>Name:</strong> {u.full_name}</div>
            <div><strong>Phone:</strong> {u.phone || 'N/A'}</div>
            <div><strong>Role:</strong> {u.role}</div>
          </div>

          <div className={`p-4 rounded-xl border space-y-2 ${strikes > 0 ? 'bg-red-50 border-red-200' : 'bg-emerald-50 border-emerald-200'}`}>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="font-semibold text-[#0B2545] flex items-center gap-2">
                {strikes > 0 ? <AlertTriangle className="w-4 h-4 text-red-600" /> : <CheckCircle2 className="w-4 h-4 text-emerald-600" />}
                Complaint Authenticity &amp; Plagiarism Standing
              </div>
              <span className={`px-2.5 py-0.5 rounded-full text-xs font-bold ${strikes > 0 ? 'bg-red-600 text-white' : 'bg-emerald-600 text-white'}`}>
                {strikes > 0 ? `Plagiarism Strikes: ${strikes} • Reduced Focus (${focusPct}%)` : `Clean Standing • ${focusPct}% Full Focus`}
              </span>
            </div>
            <div className="grid grid-cols-2 md:grid-cols-3 gap-3 pt-1 text-xs">
              <div className="bg-white/80 rounded-lg p-2.5 border">
                <div className="text-slate-500">Plagiarism Strikes</div>
                <div className={`text-lg font-bold ${strikes > 0 ? 'text-red-700' : 'text-emerald-700'}`}>{strikes}</div>
              </div>
              <div className="bg-white/80 rounded-lg p-2.5 border">
                <div className="text-slate-500">Future Complaint Focus</div>
                <div className={`text-lg font-bold ${focusPct < 100 ? 'text-amber-700' : 'text-[#0B2545]'}`}>{focusPct}%</div>
              </div>
              <div className="bg-white/80 rounded-lg p-2.5 border">
                <div className="text-slate-500">Verified Fake Submissions</div>
                <div className="text-lg font-bold text-[#0B2545]">{fakeTickets.length}</div>
              </div>
            </div>
            <p className="text-xs text-slate-700">
              {strikes > 0
                ? `Notice: Because ${strikes} previous complaint(s) were verified as fake/plagiarized, your future complaints are assigned a reduced triage focus weight (${focusPct}%) and lower initial queue priority.`
                : 'Your submissions are genuine. All future complaints receive 100% standard municipal triage priority.'}
            </p>
            {u.plagiarism_note && (
              <div className="text-xs text-red-800 bg-white/70 p-2 rounded border border-red-200">
                <strong>Latest Review Note:</strong> {u.plagiarism_note}
                {u.last_plagiarism_at ? ` (${new Date(u.last_plagiarism_at).toLocaleString()})` : ''}
              </div>
            )}
            {fakeTickets.length > 0 && (
              <div className="pt-1 space-y-1 text-xs">
                <div className="font-semibold text-red-800">Marked Fake / Plagiarized Tickets:</div>
                {fakeTickets.map((t: any) => (
                  <div key={t.id} className="text-red-700">
                    • {t.ticket_number} — {t.title} ({t.verification_notes})
                  </div>
                ))}
              </div>
            )}
          </div>

          <div className="flex items-center gap-3 pt-1">
            <span className="font-semibold">Preferred Language:</span>
            <button onClick={() => setLang('ta')} className={`px-3 py-1 rounded border text-xs ${lang === 'ta' ? 'bg-[#0B2545] text-white' : ''}`}>தமிழ் (Default)</button>
            <button onClick={() => setLang('en')} className={`px-3 py-1 rounded border text-xs ${lang === 'en' ? 'bg-[#0B2545] text-white' : ''}`}>English</button>
          </div>
        </div>
      )}
    </DataPanel>
  )
}
