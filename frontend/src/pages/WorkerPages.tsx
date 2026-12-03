import { useEffect, useRef, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer } from 'recharts'
import { apiFetch } from '@/lib/api'
import { useAuthStore } from '@/store/authStore'
import { DataPanel, OriginBadge, StatusBadge } from '@/components/DataComponents'
import { LeafletMap } from '@/components/LeafletMap'

export function WorkerDashboardPage() {
  const { user } = useAuthStore()
  const { data: tasks, isLoading } = useQuery({ queryKey: ['worker-tasks'], queryFn: () => apiFetch('/api/complaints') })
  const { data: perf } = useQuery({ queryKey: ['worker-perf'], queryFn: () => apiFetch('/api/worker/performance') })

  const active = (tasks || []).filter((t: any) => !['VERIFIED_CLOSED', 'CLOSED_REJECTED'].includes(t.status))
  const completedCount = (tasks || []).filter((t: any) => ['REPAIR_UPLOADED', 'VERIFIED_CLOSED'].includes(t.status)).length

  return (
    <div className="space-y-6">
      <div className="bg-[#0B2545] text-white rounded-2xl p-6 flex flex-wrap justify-between items-center gap-4">
        <div>
          <h1 className="text-xl font-bold">Field Worker Portal — {user?.full_name}</h1>
          <p className="text-xs text-teal-200 mt-1">Worker ID: {user?.worker_code} • Coimbatore City Municipal Corporation</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link to="/worker/tasks" className="px-4 py-2 rounded-xl bg-[#13A89E] text-white text-sm font-semibold">
            View Assigned Tasks ({active.length})
          </Link>
          <Link to="/worker/history" className="px-4 py-2 rounded-xl bg-white/10 hover:bg-white/20 text-white text-sm font-semibold border border-white/20">
            Completed History ({completedCount})
          </Link>
        </div>
      </div>

      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <div className="bg-white p-4 rounded-xl border">
          <div className="text-xs text-slate-500">Total Assigned</div>
          <div className="text-2xl font-bold text-[#0B2545]">{perf?.total_assigned ?? 0}</div>
        </div>
        <div className="bg-white p-4 rounded-xl border">
          <div className="text-xs text-slate-500">Completed</div>
          <div className="text-2xl font-bold text-emerald-600">{perf?.completed ?? 0}</div>
        </div>
        <div className="bg-white p-4 rounded-xl border">
          <div className="text-xs text-slate-500">Active / Pending</div>
          <div className="text-2xl font-bold text-amber-600">{perf?.pending_or_active ?? 0}</div>
        </div>
        <div className="bg-white p-4 rounded-xl border">
          <div className="text-xs text-slate-500">Completion Rate</div>
          <div className="text-2xl font-bold text-[#13A89E]">{perf?.completion_rate_pct ?? 0}%</div>
        </div>
      </div>

      <DataPanel title="Recent Assigned Tasks" origin="SYNTHETIC" source="CCMC Task Queue" loading={isLoading} isEmpty={active.length === 0}>
        <div className="space-y-2.5">
          {active.slice(0, 8).map((c: any) => {
            const beforeThumb = (c.media_urls || []).find((u: string) => !/\.(mp4|webm|ogg)$/i.test(u))
            return (
              <Link key={c.id} to={`/worker/tasks/${c.id}`} className="flex items-center gap-3 p-3.5 rounded-xl border hover:border-[#13A89E] transition bg-white">
                {beforeThumb ? (
                  <img src={beforeThumb} alt={`Before ${c.ticket_number}`} className="w-14 h-14 rounded-lg object-cover border shrink-0" />
                ) : (
                  <div className="w-14 h-14 rounded-lg bg-slate-100 border flex items-center justify-center text-[10px] text-slate-400 shrink-0">No img</div>
                )}
                <div className="flex-1 min-w-0">
                  <div className="flex flex-wrap justify-between items-center gap-2">
                    <div className="font-semibold text-sm text-[#0B2545] truncate">{c.ticket_number} — {c.title}</div>
                    <div className="flex flex-wrap gap-1.5">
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
                  <div className="text-xs text-slate-500 mt-1 flex flex-wrap gap-x-2">
                    <span>{c.category} • {c.ward_name} • Severity: {c.severity}</span>
                    {c.after_image_url ? (
                      <span className="text-emerald-700 font-medium">• After photo attached</span>
                    ) : (
                      <span className="text-amber-700 font-medium">• After proof pending</span>
                    )}
                  </div>
                </div>
              </Link>
            )
          })}
        </div>
      </DataPanel>
    </div>
  )
}

export function WorkerTaskListPage({ onlyHistory = false }: { onlyHistory?: boolean }) {
  const [wardFilter, setWardFilter] = useState('')
  const [categoryFilter, setCategoryFilter] = useState('')
  const [statusFilter, setStatusFilter] = useState('')
  const { data: tasks, isLoading, error } = useQuery({ queryKey: ['worker-tasks'], queryFn: () => apiFetch('/api/complaints') })

  const categories = Array.from(new Set((tasks || []).map((t: any) => t.category).filter(Boolean))) as string[]

  const filtered = (tasks || []).filter((c: any) => {
    const isHist = ['VERIFIED_CLOSED', 'REPAIR_UPLOADED', 'CLOSED_REJECTED'].includes(c.status)
    if (onlyHistory && !isHist) return false
    if (!onlyHistory && ['VERIFIED_CLOSED', 'CLOSED_REJECTED'].includes(c.status)) return false
    if (wardFilter && String(c.ward_number) !== wardFilter.trim()) return false
    if (categoryFilter && c.category !== categoryFilter) return false
    if (statusFilter && c.status !== statusFilter) return false
    return true
  })

  return (
    <DataPanel
      title={onlyHistory ? 'Completed Task History' : 'Assigned Department Tasks'}
      origin="REAL"
      source="CCMC Assignments Database"
      loading={isLoading}
      error={error}
      isEmpty={filtered.length === 0}
      rightAction={
        <div className="flex flex-wrap gap-2 text-xs">
          <input
            value={wardFilter}
            onChange={(e) => setWardFilter(e.target.value)}
            placeholder="Ward #"
            className="w-20 border rounded px-2 py-1"
          />
          <select value={categoryFilter} onChange={(e) => setCategoryFilter(e.target.value)} className="border rounded px-2 py-1">
            <option value="">All Categories</option>
            {categories.map((cat) => <option key={cat} value={cat}>{cat}</option>)}
          </select>
          <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className="border rounded px-2 py-1">
            <option value="">All Statuses</option>
            {(onlyHistory
              ? ['REPAIR_UPLOADED', 'VERIFIED_CLOSED', 'CLOSED_REJECTED']
              : ['SUBMITTED', 'ASSIGNED', 'IN_PROGRESS', 'DISPUTED', 'PING_PONG_FLAGGED', 'CITIZEN_DISPUTED', 'REPAIR_UPLOADED']
            ).map((s) => <option key={s} value={s}>{s}</option>)}
          </select>
        </div>
      }
    >
      <div className="space-y-3">
        {filtered.map((c: any) => {
          const beforeThumb = (c.media_urls || []).find((u: string) => !/\.(mp4|webm|ogg)$/i.test(u))
          return (
            <Link key={c.id} to={`/worker/tasks/${c.id}`} className="flex flex-wrap items-center gap-3 p-4 rounded-xl border hover:border-[#13A89E] bg-white">
              <div className="flex items-center gap-1.5 shrink-0">
                {beforeThumb ? (
                  <img src={beforeThumb} alt={`Before ${c.ticket_number}`} className="w-14 h-14 rounded object-cover border" title="Before (Citizen)" />
                ) : (
                  <div className="w-14 h-14 rounded bg-slate-50 border flex items-center justify-center text-[10px] text-slate-400">No Before</div>
                )}
                {c.after_image_url && (
                  <img src={c.after_image_url} alt={`After ${c.ticket_number}`} className="w-14 h-14 rounded object-cover border border-emerald-400" title="After (Repair Proof)" />
                )}
              </div>
              <div className="flex-1 min-w-0">
                <div className="flex flex-wrap justify-between items-center gap-2">
                  <div className="font-semibold text-sm text-[#0B2545]">{c.ticket_number} — {c.title}</div>
                  <div className="flex flex-wrap gap-1.5">
                    {c.is_synthetic && <OriginBadge origin="SYNTHETIC" />}
                    <StatusBadge status={c.severity} />
                    <StatusBadge status={c.status} />
                    <StatusBadge status={c.verification_status} />
                  </div>
                </div>
                <div className="text-xs text-slate-500 mt-1">
                  {c.category} • {c.ward_name} ({c.zone_name}) • {c.primary_department_name}
                </div>
              </div>
            </Link>
          )
        })}
      </div>
    </DataPanel>
  )
}

export function WorkerTaskDetailPage() {
  const { id } = useParams()
  const qc = useQueryClient()
  const fileInputRef = useRef<HTMLInputElement | null>(null)
  const [reason, setReason] = useState('')
  const [actionType, setActionType] = useState<'TRANSFER' | 'REJECTION'>('TRANSFER')
  const [toDeptId, setToDeptId] = useState('')
  const [notes, setNotes] = useState('Repair work completed and site inspected')
  const [afterFile, setAfterFile] = useState<File | null>(null)
  const [afterPreviewUrl, setAfterPreviewUrl] = useState<string | null>(null)
  const [blur, setBlur] = useState(false)
  const [feedbackMsg, setFeedbackMsg] = useState('')
  const [feedbackTone, setFeedbackTone] = useState<'ok' | 'warn' | 'err'>('ok')

  useEffect(() => {
    if (!afterFile) {
      setAfterPreviewUrl(null)
      return
    }
    const url = URL.createObjectURL(afterFile)
    setAfterPreviewUrl(url)
    return () => URL.revokeObjectURL(url)
  }, [afterFile])

  const { data: c, isLoading, error } = useQuery({ queryKey: ['complaint', id], queryFn: () => apiFetch(`/api/complaints/${id}`) })
  const { data: depts } = useQuery({ queryKey: ['depts'], queryFn: () => apiFetch('/api/gis/departments') })

  const startWorkMut = useMutation({
    mutationFn: () => apiFetch(`/api/complaints/${id}/start-work`, { method: 'POST' }),
    onSuccess: () => {
      setFeedbackTone('ok')
      setFeedbackMsg('Task marked IN_PROGRESS. Upload after-repair photo once remediation is complete.')
      qc.invalidateQueries({ queryKey: ['complaint', id] })
      qc.invalidateQueries({ queryKey: ['worker-tasks'] })
      qc.invalidateQueries({ queryKey: ['worker-perf'] })
    },
    onError: (e: any) => {
      setFeedbackTone('err')
      setFeedbackMsg(e.message)
    },
  })

  const transferMut = useMutation({
    mutationFn: () =>
      apiFetch(`/api/complaints/${id}/worker-action`, {
        method: 'POST',
        body: JSON.stringify({
          action_type: actionType,
          to_department_id: toDeptId ? Number(toDeptId) : null,
          reason,
        }),
      }),
    onSuccess: (res) => {
      setFeedbackTone('ok')
      setFeedbackMsg(`Recorded ${actionType}. Ping-pong count: ${res.ping_pong_count}`)
      qc.invalidateQueries({ queryKey: ['complaint', id] })
      qc.invalidateQueries({ queryKey: ['worker-tasks'] })
    },
    onError: (e: any) => {
      setFeedbackTone('err')
      setFeedbackMsg(e.message)
    },
  })

  const proofMut = useMutation({
    mutationFn: () => {
      if (!afterFile) throw new Error('Select an after-repair photo first')
      const fd = new FormData()
      fd.append('notes', notes)
      fd.append('privacy_blurred', String(blur))
      fd.append('after_photo', afterFile)
      return apiFetch(`/api/complaints/${id}/repair-proof`, { method: 'POST', body: fd })
    },
    onSuccess: (res) => {
      const vr = res?.verification?.verification_result
      setFeedbackTone(vr === 'ELIGIBLE_FOR_VERIFICATION' ? 'ok' : vr === 'REJECTED' ? 'err' : 'warn')
      setFeedbackMsg(`Repair proof uploaded: ${vr} — ${res.verification.verification_reason}`)
      setAfterFile(null)
      if (fileInputRef.current) fileInputRef.current.value = ''
      qc.invalidateQueries({ queryKey: ['complaint', id] })
      qc.invalidateQueries({ queryKey: ['worker-tasks'] })
      qc.invalidateQueries({ queryKey: ['worker-perf'] })
    },
    onError: (e: any) => {
      setFeedbackTone('err')
      setFeedbackMsg(e.message)
    },
  })

  const isVideoUrl = (u: string) => /\.(mp4|webm|ogg)$/i.test(u)
  const beforeEvidenceList = (c?.evidence || []).filter((e: any) =>
    ['BEFORE', 'BEFORE_VIDEO', 'BEFORE_VIDEO_FRAME'].includes(e.evidence_role)
  )
  const beforeMediaUrls: string[] = beforeEvidenceList.length
    ? beforeEvidenceList.map((e: any) => e.file_url)
    : (c?.media_urls || [])
  const afterEvidenceList = (c?.evidence || []).filter((e: any) => e.evidence_role === 'AFTER')
  const latestProof = c?.repair_proofs?.[0]
  const latestAfterUrl: string | undefined =
    latestProof?.after_image_url || (afterEvidenceList.length ? afterEvidenceList[afterEvidenceList.length - 1].file_url : undefined)

  return (
    <DataPanel title={`Task Details ${c?.ticket_number || ''}`} origin={c?.is_synthetic ? 'SYNTHETIC' : 'REAL'} source="CCMC Task & Asset Ledger" loading={isLoading} error={error}>
      {c && (
        <div className="space-y-6">
          {feedbackMsg && (
            <div
              className={`p-3 rounded-lg border text-xs font-medium ${
                feedbackTone === 'err'
                  ? 'bg-red-50 border-red-200 text-red-800'
                  : feedbackTone === 'warn'
                    ? 'bg-amber-50 border-amber-200 text-amber-800'
                    : 'bg-emerald-50 border-emerald-200 text-emerald-900'
              }`}
            >
              {feedbackMsg}
            </div>
          )}
          <div className="grid md:grid-cols-2 gap-4">
            <div className="space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-2">
                  <StatusBadge status={c.status} />
                  <StatusBadge status={c.verification_status} />
                  <span className="text-xs px-2 py-0.5 rounded bg-slate-100 text-slate-700 font-medium">{c.category}</span>
                  {typeof c.priority_weight === 'number' && c.priority_weight < 1.0 && (
                    <span className="px-2 py-0.5 rounded bg-amber-100 text-amber-800 text-[10px] font-semibold">
                      Reduced Focus ({Math.round(c.priority_weight * 100)}%)
                    </span>
                  )}
                </div>
                {['SUBMITTED', 'ASSIGNED', 'DISPUTED'].includes(c.status) && (
                  <button
                    type="button"
                    onClick={() => startWorkMut.mutate()}
                    disabled={startWorkMut.isPending}
                    className="px-3 py-1.5 rounded-lg bg-[#0B2545] hover:bg-slate-800 text-white text-xs font-semibold"
                  >
                    {startWorkMut.isPending ? 'Starting...' : 'Start / Accept Work'}
                  </button>
                )}
              </div>
              <h3 className="font-bold text-base text-[#0B2545]">{c.title}</h3>
              <p className="text-xs text-slate-600">{c.description}</p>
              <div className="text-xs text-slate-500">
                Ward: <strong>{c.ward_name || c.ward_number}</strong> • SLA Target: <strong>{c.expected_resolution_hours || 72}h</strong>
                {c.expected_resolution_at ? ` (by ${new Date(c.expected_resolution_at).toLocaleString()})` : ''}
              </div>
              <div className="border rounded-xl p-3 bg-white text-xs space-y-3">
                <div className="flex items-center justify-between">
                  <div className="font-semibold text-[#0B2545]">Complaint #{c.id} Before &amp; After Evidence</div>
                  <span className="text-[11px] text-slate-400">
                    {beforeMediaUrls.length} before • {latestAfterUrl ? 'after attached' : 'after pending'}
                  </span>
                </div>
                <div className="grid grid-cols-2 gap-3">
                  <div className="space-y-1.5">
                    <div className="text-[11px] font-medium text-slate-500">Before (Citizen)</div>
                    {beforeMediaUrls.length > 0 ? (
                      beforeMediaUrls.map((u: string, i: number) =>
                        isVideoUrl(u) ? (
                          <video key={i} src={u} controls className="w-full h-32 rounded border bg-black" />
                        ) : (
                          <a key={i} href={u} target="_blank" rel="noreferrer" className="block">
                            <img src={u} alt={`Before complaint #${c.id}`} className="h-32 w-full object-cover rounded border hover:opacity-90" />
                          </a>
                        )
                      )
                    ) : (
                      <div className="h-24 flex items-center justify-center bg-slate-50 rounded border text-slate-400">No before media uploaded</div>
                    )}
                  </div>
                  <div className="space-y-1.5">
                    <div className="text-[11px] font-medium text-slate-500">
                      After ({latestProof?.submitted_by_role === 'PUBLIC' ? 'Citizen Verification' : 'Field Worker'})
                    </div>
                    {latestAfterUrl ? (
                      <a href={latestAfterUrl} target="_blank" rel="noreferrer" className="block">
                        <img src={latestAfterUrl} alt={`After complaint #${c.id}`} className="h-32 w-full object-cover rounded border hover:opacity-90" />
                      </a>
                    ) : (
                      <div className="h-24 flex items-center justify-center bg-slate-50 rounded border text-slate-400">Not uploaded yet</div>
                    )}
                  </div>
                </div>
                {latestProof && (
                  <div className="rounded-lg bg-slate-50 border p-2.5 text-[11px] text-slate-700 space-y-1">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <StatusBadge status={latestProof.verification_result} />
                      <span>Match: <strong>{latestProof.image_match_result}</strong></span>
                      <span>• Resolution: <strong>{latestProof.problem_resolution_result}</strong></span>
                      {latestProof.ssim_similarity !== null && latestProof.ssim_similarity !== undefined && (
                        <span>• SSIM: <strong>{latestProof.ssim_similarity}</strong></span>
                      )}
                      {latestProof.scene_continuity_score !== null && latestProof.scene_continuity_score !== undefined && (
                        <span>• Continuity: <strong>{latestProof.scene_continuity_score}</strong></span>
                      )}
                      {latestProof.distance_from_complaint_m !== null && latestProof.distance_from_complaint_m !== undefined && (
                        <span>• GPS Dist: <strong>{latestProof.distance_from_complaint_m}m</strong></span>
                      )}
                    </div>
                    <div>{latestProof.verification_reason}</div>
                  </div>
                )}
              </div>
              <div className="border rounded-xl p-3 bg-slate-50 text-xs space-y-1.5">
                <div className="font-semibold text-[#0B2545]">Department Subtasks ({c.assignments?.length || 0})</div>
                {(c.assignments || []).length > 0 ? (
                  (c.assignments || []).map((a: any) => (
                    <div key={a.id} className="flex items-center justify-between gap-2 text-slate-700 bg-white px-2.5 py-1.5 rounded border">
                      <span>
                        <strong>[{a.role_type}]</strong> {a.department_name} — {a.subtask_title}
                      </span>
                      <StatusBadge status={a.status} />
                    </div>
                  ))
                ) : (
                  <div className="text-slate-500">Lead department: {c.primary_department_name}</div>
                )}
              </div>
              <div className="border rounded-xl p-3 bg-slate-50 text-xs space-y-1">
                <div className="font-semibold text-[#0B2545]">Linked Nearby Infrastructure Assets ({c.nearby_assets?.length || 0})</div>
                {(c.nearby_assets || []).slice(0, 5).map((a: any) => (
                  <div key={a.asset_code} className="text-slate-600">
                    • {a.name} ({a.asset_type}, {a.dist_m?.toFixed?.(0) || a.distance_m}m) — <em>{a.candidate_department_name || a.candidate_department}</em>
                  </div>
                ))}
              </div>
            </div>
            <LeafletMap
              markers={[{ id: c.id, lat: c.latitude, lon: c.longitude, title: c.ticket_number, status: c.status }]}
              height="240px"
            />
          </div>

          <div className="grid md:grid-cols-2 gap-4">
            <div className="border rounded-xl p-4 space-y-3">
              <h4 className="font-semibold text-sm text-[#0B2545]">Upload Repair Evidence (Before/After Verification)</h4>
              <input
                ref={fileInputRef}
                type="file"
                accept="image/*"
                onChange={(e) => setAfterFile(e.target.files?.[0] || null)}
                className="text-xs w-full"
              />
              {afterPreviewUrl && (
                <div className="border rounded-lg p-2 bg-slate-50">
                  <div className="text-[11px] text-slate-500 mb-1">Selected After Photo Preview:</div>
                  <img src={afterPreviewUrl} alt="Selected repair preview" className="h-28 w-full object-cover rounded border" />
                </div>
              )}
              <textarea value={notes} onChange={(e) => setNotes(e.target.value)} rows={2} className="w-full border rounded-lg p-2 text-xs" />
              <label className="flex items-center gap-2 text-xs">
                <input type="checkbox" checked={blur} onChange={(e) => setBlur(e.target.checked)} />
                <span>Apply privacy blur (faces/plates)</span>
              </label>
              <button
                type="button"
                onClick={() => proofMut.mutate()}
                disabled={proofMut.isPending}
                className="px-4 py-2 rounded-lg bg-[#13A89E] hover:bg-teal-700 disabled:opacity-50 text-white text-xs font-semibold"
              >
                {proofMut.isPending ? 'Verifying...' : 'Upload Repair Proof'}
              </button>
            </div>

            <div className="border rounded-xl p-4 space-y-3">
              <h4 className="font-semibold text-sm text-[#0B2545]">Reject or Transfer Task (Mandatory Reason)</h4>
              <div className="grid grid-cols-2 gap-2 text-xs">
                <select value={actionType} onChange={(e) => setActionType(e.target.value as any)} className="border rounded px-2 py-1.5">
                  <option value="TRANSFER">Transfer to Dept</option>
                  <option value="REJECTION">Reject Jurisdiction</option>
                </select>
                <select value={toDeptId} onChange={(e) => setToDeptId(e.target.value)} className="border rounded px-2 py-1.5">
                  <option value="">Select target dept...</option>
                  {(depts || []).map((d: any) => <option key={d.id} value={d.id}>{d.name}</option>)}
                </select>
              </div>
              <textarea
                value={reason}
                onChange={(e) => setReason(e.target.value)}
                rows={2}
                placeholder="Mandatory reason (min 8 chars)..."
                className="w-full border rounded-lg p-2 text-xs"
              />
              <button
                onClick={() => transferMut.mutate()}
                disabled={reason.trim().length < 8 || transferMut.isPending}
                className="px-4 py-2 rounded-lg bg-amber-600 disabled:opacity-50 text-white text-xs font-semibold"
              >
                Submit {actionType}
              </button>
            </div>
          </div>
        </div>
      )}
    </DataPanel>
  )
}

export function WorkerInfrastructureMapPage() {
  const { data: wards, isLoading } = useQuery({ queryKey: ['wards'], queryFn: () => apiFetch('/api/gis/wards') })
  const { data: roads } = useQuery({ queryKey: ['roads'], queryFn: () => apiFetch('/api/gis/roads?limit=450') })
  const { data: infra } = useQuery({ queryKey: ['infra'], queryFn: () => apiFetch('/api/gis/infrastructure?limit=300') })

  return (
    <DataPanel
      title="Coimbatore Infrastructure & Candidate Ownership Map"
      origin="REAL"
      source="CCMC Wards + OpenStreetMap Roads, Drains & Utilities"
      units="EPSG:4326"
      loading={isLoading}
    >
      <LeafletMap wardsGeoJson={wards} roadsGeoJson={roads} infraGeoJson={infra} height="520px" />
    </DataPanel>
  )
}

export function WorkerUploadProofShortcutPage() {
  const { data: tasks, isLoading } = useQuery({ queryKey: ['worker-tasks'], queryFn: () => apiFetch('/api/complaints') })
  const openTasks = (tasks || []).filter((t: any) => !['VERIFIED_CLOSED', 'CLOSED_REJECTED'].includes(t.status))
  return (
    <DataPanel title="Select a Task to Upload Repair Proof" origin="REAL" source="CCMC Worker Queue" loading={isLoading} isEmpty={openTasks.length === 0}>
      <div className="space-y-2.5">
        {openTasks.map((c: any) => {
          const beforeThumb = (c.media_urls || []).find((u: string) => !/\.(mp4|webm|ogg)$/i.test(u))
          return (
            <Link key={c.id} to={`/worker/tasks/${c.id}`} className="flex justify-between items-center gap-3 p-3.5 rounded-xl border hover:border-[#13A89E] bg-white">
              <div className="flex items-center gap-3 min-w-0">
                {beforeThumb ? (
                  <img src={beforeThumb} alt={`Before ${c.ticket_number}`} className="w-12 h-12 rounded object-cover border shrink-0" />
                ) : (
                  <div className="w-12 h-12 rounded bg-slate-50 border flex items-center justify-center text-[10px] text-slate-400 shrink-0">No img</div>
                )}
                <div className="min-w-0">
                  <div className="font-semibold text-sm text-[#0B2545] truncate">{c.ticket_number} — {c.title}</div>
                  <div className="text-xs text-slate-500 mt-0.5 flex flex-wrap items-center gap-1.5">
                    <span>{c.ward_name} • {c.category}</span>
                    <StatusBadge status={c.status} />
                    <StatusBadge status={c.verification_status} />
                  </div>
                </div>
              </div>
              <span className="px-3 py-1.5 rounded-lg bg-[#13A89E] text-white text-xs font-semibold shrink-0">Open & Upload</span>
            </Link>
          )
        })}
      </div>
    </DataPanel>
  )
}

export function WorkerPerformancePage() {
  const { data: perf, isLoading, error } = useQuery({ queryKey: ['worker-perf'], queryFn: () => apiFetch('/api/worker/performance') })
  const chartData = perf
    ? [
        { metric: 'Assigned', count: perf.total_assigned },
        { metric: 'Completed', count: perf.completed },
        { metric: 'Active', count: perf.pending_or_active },
        { metric: 'Transferred', count: perf.transferred_or_rejected },
      ]
    : []

  return (
    <DataPanel title="Worker Performance Metrics" origin="SYNTHETIC" source="CCMC Assignments History" units="Tasks" loading={isLoading} error={error}>
      <div className="h-64">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={chartData}>
            <XAxis dataKey="metric" />
            <YAxis />
            <Tooltip />
            <Bar dataKey="count" fill="#13A89E" radius={[6, 6, 0, 0]} />
          </BarChart>
        </ResponsiveContainer>
      </div>
    </DataPanel>
  )
}
