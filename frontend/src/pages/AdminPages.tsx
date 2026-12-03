import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, LineChart, Line, CartesianGrid, Legend } from 'recharts'
import { Download, RefreshCw } from 'lucide-react'
import { apiFetch } from '@/lib/api'
import { DataPanel, OriginBadge, StatusBadge } from '@/components/DataComponents'
import { LeafletMap } from '@/components/LeafletMap'

export function AdminOverviewPage() {
  const { data: ov, isLoading, error } = useQuery({ queryKey: ['admin-overview'], queryFn: () => apiFetch('/api/admin/overview') })
  const catData = Object.entries(ov?.by_category || {}).map(([name, count]) => ({ name: name.split('/')[0], count }))
  const zoneData = Object.entries(ov?.by_zone || {}).map(([zone, count]) => ({ zone, count }))

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap justify-between items-center gap-3">
        <div>
          <h1 className="text-xl font-bold text-[#0B2545]">MakkalVoice CCMC Command Overview</h1>
          <p className="text-xs text-slate-500">Coimbatore City Municipal Corporation • Real GIS + Operational Telemetry</p>
        </div>
        <a href="/api/admin/export/complaints.csv" className="inline-flex items-center gap-2 px-3.5 py-2 rounded-lg bg-[#0B2545] text-white text-xs font-semibold">
          <Download className="w-4 h-4" /> Export CSV
        </a>
      </div>

      <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
        <div className="bg-white p-4 rounded-xl border">
          <div className="text-xs text-slate-500">Total Complaints</div>
          <div className="text-2xl font-bold text-[#0B2545]">{ov?.kpis?.total_complaints ?? 0}</div>
        </div>
        <div className="bg-white p-4 rounded-xl border">
          <div className="text-xs text-slate-500">Verified Closed</div>
          <div className="text-2xl font-bold text-emerald-600">{ov?.kpis?.verified_closed ?? 0}</div>
        </div>
        <div className="bg-white p-4 rounded-xl border">
          <div className="text-xs text-slate-500">Ping-Pong (&gt;2)</div>
          <div className="text-2xl font-bold text-red-600">{ov?.kpis?.ping_pong_flagged ?? 0}</div>
        </div>
        <div className="bg-white p-4 rounded-xl border">
          <div className="text-xs text-slate-500">Open Disputes</div>
          <div className="text-2xl font-bold text-amber-600">{ov?.kpis?.open_disputes ?? 0}</div>
        </div>
        <div className="bg-white p-4 rounded-xl border">
          <div className="text-xs text-slate-500">Suspicious Flags</div>
          <div className="text-2xl font-bold text-amber-700">{ov?.kpis?.suspicious_flagged ?? 0}</div>
        </div>
      </div>

      <div className="grid lg:grid-cols-2 gap-6">
        <DataPanel title="Complaints by Category" origin="SYNTHETIC" source="CCMC Complaints Ledger" units="Tickets" loading={isLoading} error={error}>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={catData}>
                <XAxis dataKey="name" tick={{ fontSize: 10 }} />
                <YAxis />
                <Tooltip />
                <Bar dataKey="count" fill="#0B2545" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </DataPanel>
        <DataPanel title="Complaints by CCMC Zone" origin="SYNTHETIC" source="CCMC 5 Zones (100 Wards)" units="Tickets" loading={isLoading} error={error}>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={zoneData}>
                <XAxis dataKey="zone" tick={{ fontSize: 11 }} />
                <YAxis />
                <Tooltip />
                <Bar dataKey="count" fill="#13A89E" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </DataPanel>
      </div>
    </div>
  )
}

export function AdminHeatmapPage() {
  const [cat, setCat] = useState('')
  const [ver, setVer] = useState('')
  const { data: wards } = useQuery({ queryKey: ['wards'], queryFn: () => apiFetch('/api/gis/wards') })
  const { data: hm, isLoading, error } = useQuery({
    queryKey: ['heatmap', cat, ver],
    queryFn: () => apiFetch(`/api/admin/heatmap?${cat ? `category=${encodeURIComponent(cat)}&` : ''}${ver ? `verification_status=${ver}` : ''}`),
  })

  return (
    <DataPanel
      title="Coimbatore Complaint Density Heatmap & Verification Map"
      origin="SYNTHETIC"
      source="PostGIS Complaint Coordinates + Real CCMC Ward Boundaries"
      units="Weighted Density"
      loading={isLoading}
      error={error}
      rightAction={
        <div className="flex gap-2 text-xs">
          <select value={cat} onChange={(e) => setCat(e.target.value)} className="border rounded px-2 py-1">
            <option value="">All Categories</option>
            <option value="Pothole / Road Damage">Pothole / Road Damage</option>
            <option value="Drainage Overflow / Flooding">Drainage Overflow / Flooding</option>
            <option value="Solid Waste / Garbage">Solid Waste / Garbage</option>
            <option value="Water Supply / Pipe Leak">Water Supply / Pipe Leak</option>
            <option value="Street Light Failure">Street Light Failure</option>
          </select>
          <select value={ver} onChange={(e) => setVer(e.target.value)} className="border rounded px-2 py-1">
            <option value="">All Verification</option>
            <option value="VERIFIED">VERIFIED</option>
            <option value="UNVERIFIED">UNVERIFIED</option>
            <option value="CONTRADICTED">CONTRADICTED</option>
          </select>
        </div>
      }
    >
      <LeafletMap
        wardsGeoJson={wards}
        heatPoints={(hm?.points || []).map((p: any) => ({ lat: p.lat, lon: p.lon, weight: p.weight }))}
        markers={(hm?.points || []).map((p: any) => ({
          id: p.id,
          lat: p.lat,
          lon: p.lon,
          title: p.ticket_number,
          subtitle: `${p.category} • ${p.verification_status}`,
          status: p.status,
          is_synthetic: p.is_synthetic,
        }))}
        height="520px"
      />
    </DataPanel>
  )
}

export function AdminDepartmentPerfPage() {
  const { data: ov, isLoading, error } = useQuery({ queryKey: ['admin-overview'], queryFn: () => apiFetch('/api/admin/overview') })
  const rows = ov?.department_performance || []
  return (
    <DataPanel title="Department Performance & Workload" origin="SYNTHETIC" source="Stored Complaint & Assignment Records" units="Tickets" loading={isLoading} error={error}>
      <div className="h-72 mb-6">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={rows}>
            <XAxis dataKey="department" tick={{ fontSize: 9 }} />
            <YAxis />
            <Tooltip />
            <Legend />
            <Bar dataKey="total" name="Total" fill="#0B2545" />
            <Bar dataKey="resolved" name="Resolved" fill="#16A34A" />
            <Bar dataKey="ping_pong" name="Ping-Pong" fill="#DC2626" />
          </BarChart>
        </ResponsiveContainer>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-xs">
          <thead><tr className="border-b text-left text-slate-500"><th className="py-2">Department</th><th>Total</th><th>Resolved</th><th>Ping-Pong</th></tr></thead>
          <tbody>
            {rows.map((r: any) => (
              <tr key={r.department} className="border-b"><td className="py-2 font-medium">{r.department}</td><td>{r.total}</td><td>{r.resolved}</td><td>{r.ping_pong}</td></tr>
            ))}
          </tbody>
        </table>
      </div>
    </DataPanel>
  )
}

export function AdminOwnershipGraphPage() {
  const { data: g, isLoading, error } = useQuery({ queryKey: ['ownership-graph'], queryFn: () => apiFetch('/api/gis/ownership-graph') })
  const depts = (g?.nodes || []).filter((n: any) => n.kind === 'DEPARTMENT')
  const assets = (g?.nodes || []).filter((n: any) => n.kind === 'ASSET').slice(0, 28)

  return (
    <DataPanel title="Infrastructure & Department Ownership Graph (NetworkX)" origin="REAL" source="OSM Coimbatore Assets + AssetRelationships + Ownership Rules" loading={isLoading} error={error}>
      <div className="grid grid-cols-3 gap-3 mb-4 text-xs">
        <div className="p-3 bg-slate-50 rounded-lg border">Nodes: <strong>{g?.node_count ?? 0}</strong></div>
        <div className="p-3 bg-slate-50 rounded-lg border">Relationship Edges: <strong>{g?.edge_count ?? 0}</strong></div>
        <div className="p-3 bg-slate-50 rounded-lg border">Connected Components: <strong>{g?.connected_components ?? 0}</strong></div>
      </div>
      <p className="text-xs text-amber-800 bg-amber-50 border border-amber-200 p-2.5 rounded-lg mb-4">{g?.note}</p>
      <div className="grid md:grid-cols-2 gap-4 text-xs">
        <div className="border rounded-xl p-3">
          <h4 className="font-semibold mb-2 text-[#0B2545]">Departments ({depts.length})</h4>
          <div className="space-y-1.5">
            {depts.map((d: any) => (
              <div key={d.id} className="p-2 rounded bg-[#0B2545] text-white flex justify-between">
                <span>{d.label}</span><span className="text-teal-300">{d.code}</span>
              </div>
            ))}
          </div>
        </div>
        <div className="border rounded-xl p-3 max-h-80 overflow-y-auto">
          <h4 className="font-semibold mb-2 text-[#0B2545]">Mapped Assets & Candidate Owners (Sample)</h4>
          <div className="space-y-1.5">
            {assets.map((a: any) => (
              <div key={a.id} className="p-2 rounded border bg-slate-50">
                <div className="font-semibold">{a.label} ({a.asset_type})</div>
                <div className="text-slate-500">Candidate: {a.candidate_department} • [{a.ownership_status}] ({Math.round(a.confidence * 100)}%)</div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </DataPanel>
  )
}

export function AdminPingPongPage() {
  const { data, isLoading, error } = useQuery({ queryKey: ['ping-pong'], queryFn: () => apiFetch('/api/admin/ping-pong-alerts') })
  return (
    <div className="space-y-6">
      <DataPanel title="Ping-Pong Alerts (>2 Transfers)" origin="SYNTHETIC" source="Complaint Transfer Ledger" loading={isLoading} error={error} isEmpty={!data?.flagged_tickets?.length}>
        <div className="space-y-3">
          {(data?.flagged_tickets || []).map((t: any) => (
            <div key={t.id} className="p-4 rounded-xl border border-red-200 bg-red-50/40 space-y-2">
              <div className="flex justify-between items-center">
                <span className="font-bold text-sm text-[#0B2545]">{t.ticket_number} — {t.title}</span>
                <StatusBadge status={`Transfers: ${t.ping_pong_count}`} />
              </div>
              <div className="space-y-1 text-xs">
                {t.transfers.map((tr: any) => (
                  <div key={tr.index} className="text-slate-700">
                    #{tr.index} [{tr.action_type}] {tr.from} → {tr.to || 'Unassigned'} — <em>{tr.reason}</em>
                  </div>
                ))}
              </div>
            </div>
          ))}
        </div>
      </DataPanel>
      <DataPanel title="Department Rejection & Transfer Counts" origin="SYNTHETIC" source="ComplaintTransfer History" units="Transfers" loading={isLoading}>
        <div className="h-56">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={data?.department_rejection_stats || []}>
              <XAxis dataKey="department" tick={{ fontSize: 10 }} />
              <YAxis />
              <Tooltip />
              <Bar dataKey="count" fill="#DC2626" radius={[6, 6, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </DataPanel>
    </div>
  )
}

export function AdminDisputeResolverPage() {
  const qc = useQueryClient()
  const { data: disputes, isLoading, error } = useQuery({ queryKey: ['disputes'], queryFn: () => apiFetch('/api/admin/disputes') })
  const { data: depts } = useQuery({ queryKey: ['depts'], queryFn: () => apiFetch('/api/gis/departments') })
  const [overrideDept, setOverrideDept] = useState<Record<number, string>>({})

  const resolveMut = useMutation({
    mutationFn: ({ id, decision, final_department_id }: { id: number; decision: string; final_department_id?: number }) =>
      apiFetch(`/api/admin/disputes/${id}/resolve`, {
        method: 'POST',
        body: JSON.stringify({
          decision,
          final_department_id,
          admin_decision_note: `Admin ${decision.toLowerCase()} via MakkalVoice Dispute Resolver`,
        }),
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['disputes'] }),
  })

  return (
    <DataPanel title="AI Ownership Dispute Resolver" origin="SYNTHETIC" source="OwnershipDispute + PostGIS Nearby Assets + Rules" loading={isLoading} error={error} isEmpty={!disputes?.length}>
      <div className="space-y-4">
        {(disputes || []).map((d: any) => (
          <div key={d.id} className="p-4 rounded-xl border bg-white space-y-2.5">
            <div className="flex flex-wrap justify-between items-center gap-2">
              <div className="font-bold text-sm text-[#0B2545]">{d.ticket_number} — {d.complaint_title}</div>
              <StatusBadge status={d.status} />
            </div>
            <div className="text-xs text-slate-600">
              AI Recommendation: <strong className="text-[#13A89E]">{d.ai_recommended_dept_name}</strong> ({Math.round(d.ai_confidence * 100)}% confidence)
            </div>
            <p className="text-xs text-slate-500 bg-slate-50 p-2 rounded">{d.ai_reasoning}</p>
            {d.status === 'OPEN' && (
              <div className="flex flex-wrap gap-2 items-center pt-1 text-xs">
                <button
                  onClick={() => resolveMut.mutate({ id: d.id, decision: 'APPROVED' })}
                  className="px-3 py-1.5 rounded bg-emerald-600 text-white font-semibold"
                >
                  Approve AI Recommendation
                </button>
                <select
                  value={overrideDept[d.id] || ''}
                  onChange={(e) => setOverrideDept({ ...overrideDept, [d.id]: e.target.value })}
                  className="border rounded px-2 py-1.5"
                >
                  <option value="">Override with department...</option>
                  {(depts || []).map((dp: any) => <option key={dp.id} value={dp.id}>{dp.name}</option>)}
                </select>
                <button
                  disabled={!overrideDept[d.id]}
                  onClick={() => resolveMut.mutate({ id: d.id, decision: 'OVERRIDDEN', final_department_id: Number(overrideDept[d.id]) })}
                  className="px-3 py-1.5 rounded bg-[#0B2545] disabled:opacity-50 text-white font-semibold"
                >
                  Override & Assign
                </button>
              </div>
            )}
          </div>
        ))}
      </div>
    </DataPanel>
  )
}

export function AdminSuspiciousReviewPage() {
  const qc = useQueryClient()
  const { data, isLoading, error } = useQuery({ queryKey: ['suspicious'], queryFn: () => apiFetch('/api/admin/suspicious-complaints') })
  const reviewMut = useMutation({
    mutationFn: ({ id, verdict }: { id: number; verdict: string }) =>
      apiFetch(`/api/admin/complaints/${id}/review?verdict=${verdict}`, { method: 'POST' }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['suspicious'] }),
  })
  return (
    <DataPanel title="Suspicious Complaint & Duplicate Image Human Review" origin="SYNTHETIC" source="ImageHash pHash + EXIF GPS Forensics" loading={isLoading} error={error} isEmpty={!data?.length}>
      <div className="mb-3 p-3 rounded-lg bg-amber-50 border border-amber-200 text-xs text-amber-800">
        Safeguard Policy: Citizens are NEVER automatically accused or banned by an AI score. Every anomaly requires human officer verification.
      </div>
      <div className="space-y-3">
        {(data || []).map((c: any) => (
          <div key={c.id} className="p-4 rounded-xl border flex flex-wrap justify-between items-center gap-3">
            <div className="space-y-1 text-xs">
              <div className="font-bold text-sm text-[#0B2545]">{c.ticket_number} — {c.title}</div>
              <div className="text-slate-600">{c.verification_notes}</div>
              <div className="text-slate-500">
                Citizen: <strong>{c.citizen_name}</strong> (Plagiarism Strikes: <strong>{c.citizen_plagiarism_strikes ?? 0}</strong>, Focus: <strong>{Math.round((c.citizen_focus_priority_score ?? 1) * 100)}%</strong>)
              </div>
              <div className="text-slate-500">pHash: {c.image_phash} | Reported: ({c.latitude}, {c.longitude}) | EXIF: ({c.exif_lat ?? 'None'}, {c.exif_lon ?? 'None'})</div>
            </div>
            <div className="flex flex-wrap gap-2 text-xs">
              <StatusBadge status={c.verification_status} />
              <button onClick={() => reviewMut.mutate({ id: c.id, verdict: 'ELIGIBLE_FOR_VERIFICATION' })} className="px-2.5 py-1 rounded bg-emerald-600 text-white font-semibold">Approve Eligible</button>
              <button onClick={() => reviewMut.mutate({ id: c.id, verdict: 'REJECTED' })} className="px-2.5 py-1 rounded bg-amber-600 text-white font-semibold">Reject Evidence</button>
              <button onClick={() => reviewMut.mutate({ id: c.id, verdict: 'FAKE_PLAGIARISM' })} className="px-2.5 py-1 rounded bg-red-700 text-white font-semibold">Mark Fake (Plagiarism Strike)</button>
            </div>
          </div>
        ))}
      </div>
    </DataPanel>
  )
}

export function AdminVerificationDashPage() {
  const { data: hm, isLoading } = useQuery({ queryKey: ['heatmap-all'], queryFn: () => apiFetch('/api/admin/heatmap') })
  const pts = hm?.points || []
  const verified = pts.filter((p: any) => ['VERIFIED', 'VERIFIED_CLOSED', 'ELIGIBLE_FOR_VERIFICATION'].includes(p.verification_status)).length
  const unverified = pts.filter((p: any) => ['UNVERIFIED', 'MANUAL_REVIEW'].includes(p.verification_status)).length
  const rejected = pts.filter((p: any) => ['CONTRADICTED', 'REJECTED', 'NOT_RESOLVED'].includes(p.verification_status)).length

  return (
    <DataPanel title="Repair & Evidence Verification Dashboard" origin="SYNTHETIC" source="CLIP Semantic Vision + ImageHash + EXIF GPS" loading={isLoading}>
      <div className="grid grid-cols-3 gap-4 mb-4">
        <div className="p-4 rounded-xl bg-emerald-50 border border-emerald-200"><div className="text-xs text-emerald-700">ELIGIBLE / VERIFIED</div><div className="text-2xl font-bold text-emerald-800">{verified}</div></div>
        <div className="p-4 rounded-xl bg-amber-50 border border-amber-200"><div className="text-xs text-amber-700">MANUAL REVIEW</div><div className="text-2xl font-bold text-amber-800">{unverified}</div></div>
        <div className="p-4 rounded-xl bg-red-50 border border-red-200"><div className="text-xs text-red-700">REJECTED / NOT RESOLVED</div><div className="text-2xl font-bold text-red-800">{rejected}</div></div>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-xs">
          <thead><tr className="border-b text-left text-slate-500"><th className="py-2">Ticket</th><th>Category</th><th>Status</th><th>Verification</th></tr></thead>
          <tbody>
            {pts.slice(0, 20).map((p: any) => (
              <tr key={p.id} className="border-b"><td className="py-2 font-medium">{p.ticket_number}</td><td>{p.category}</td><td><StatusBadge status={p.status} /></td><td><StatusBadge status={p.verification_status} /></td></tr>
            ))}
          </tbody>
        </table>
      </div>
    </DataPanel>
  )
}

export function AdminRankedRepairsPage() {
  const qc = useQueryClient()
  const { data: clusters, isLoading, error } = useQuery({ queryKey: ['clusters'], queryFn: () => apiFetch('/api/admin/clusters') })
  const runMut = useMutation({
    mutationFn: () => apiFetch('/api/admin/clusters/run', { method: 'POST' }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['clusters'] }),
  })
  return (
    <DataPanel
      title="Ranked Incident Clusters & Probable Causes (DBSCAN + TF-IDF)"
      origin="SYNTHETIC"
      source="DBSCAN Spatial-Semantic Clusters + TN PWD SOR 2025-26"
      units="INR (₹) / Impact"
      loading={isLoading}
      error={error}
      rightAction={
        <button onClick={() => runMut.mutate()} className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#13A89E] text-white text-xs font-semibold">
          <RefreshCw className="w-3.5 h-3.5" /> Re-run Clustering
        </button>
      }
    >
      <div className="space-y-3">
        {(clusters || []).map((cl: any, idx: number) => (
          <div key={cl.id} className="p-4 rounded-xl border bg-white flex flex-wrap justify-between gap-3">
            <div className="space-y-1">
              <div className="font-bold text-sm text-[#0B2545]">#{idx + 1} {cl.cluster_code}: {cl.title}</div>
              <div className="text-xs text-slate-600">Probable Cause ({Math.round(cl.cause_confidence * 100)}% conf): {cl.probable_cause}</div>
              <div className="text-[11px] text-slate-500">Ward {cl.ward_number || '-'} ({cl.zone_name || 'Coimbatore'}) • Cost Source: <strong>{cl.cost_source_type}</strong></div>
            </div>
            <div className="text-right text-xs">
              <div className="font-bold text-base text-[#0B2545]">₹{Number(cl.estimated_cost_inr).toLocaleString('en-IN')}</div>
              <div className="text-[#13A89E] font-semibold">Impact/10k ₹: {cl.impact_per_rupee}</div>
            </div>
          </div>
        ))}
      </div>
    </DataPanel>
  )
}

export function AdminBudgetSimulatorPage() {
  const [budget, setBudget] = useState(150000)
  const [priority, setPriority] = useState('impact_per_rupee')
  const { data: sim, isLoading, error } = useQuery({
    queryKey: ['budget-sim', budget, priority],
    queryFn: () => apiFetch('/api/admin/budget/simulate', { method: 'POST', body: JSON.stringify({ total_budget_inr: budget, prioritize_by: priority }) }),
  })
  const { data: costCatalog } = useQuery({ queryKey: ['cost-tables'], queryFn: () => apiFetch('/api/admin/cost-tables') })

  return (
    <div className="space-y-6">
      <DataPanel
        title="Budget Priority Simulator (TN PWD 2025-26 SOR + Coimbatore +10% Uplift)"
        origin="SIMULATED"
        source="TN PWD Schedule of Rates 2025-26 + DBSCAN Incident Clusters"
        units="INR (₹)"
        loading={isLoading}
        error={error}
      >
        <div className="grid md:grid-cols-3 gap-4 mb-4 items-end text-xs">
          <div>
            <label className="block font-semibold mb-1">Available Budget (₹): {budget.toLocaleString('en-IN')}</label>
            <input type="range" min={25000} max={500000} step={25000} value={budget} onChange={(e) => setBudget(Number(e.target.value))} className="w-full" />
          </div>
          <div>
            <label className="block font-semibold mb-1">Optimization Strategy</label>
            <select value={priority} onChange={(e) => setPriority(e.target.value)} className="w-full border rounded px-2.5 py-2">
              <option value="impact_per_rupee">Max Impact per Rupee</option>
              <option value="complaint_count">Max Complaints Addressed</option>
              <option value="impact_score">Highest Severity Impact</option>
            </select>
          </div>
          <div className="p-3 rounded-xl bg-teal-50 border border-teal-200">
            <div>Allocated: <strong>₹{Number(sim?.allocated_inr || 0).toLocaleString('en-IN')}</strong></div>
            <div>Complaints Covered: <strong>{sim?.complaints_potentially_addressed || 0}</strong> ({sim?.funded_clusters_count || 0} clusters)</div>
          </div>
        </div>
        <div className="text-xs text-amber-800 bg-amber-50 border border-amber-200 p-2.5 rounded-lg mb-4">{sim?.cost_disclaimer}</div>
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead><tr className="border-b text-left text-slate-500"><th className="py-2">Rank</th><th>Cluster</th><th>Cost (₹)</th><th>Complaints</th><th>Impact/10k₹</th><th>Cost Source</th><th>Decision</th></tr></thead>
            <tbody>
              {(sim?.ranked_items || []).map((it: any) => (
                <tr key={it.cluster_id} className="border-b">
                  <td className="py-2 font-bold">#{it.rank}</td>
                  <td>{it.title}</td>
                  <td>₹{Number(it.estimated_cost_inr).toLocaleString('en-IN')}</td>
                  <td>{it.complaints_addressed}</td>
                  <td>{it.impact_per_10k_inr}</td>
                  <td className="text-[11px]">{it.cost_source_type}</td>
                  <td><StatusBadge status={it.funded ? 'APPROVED' : 'PENDING'} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </DataPanel>

      <DataPanel title="Official TN PWD 2025-26 & Calibrated Unit Cost Table" origin="REAL" source="tn-pwd-13-09-2025-05-30-44-133.pdf (p.7 +10% Coimbatore Corp)" units="INR (₹)">
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead><tr className="border-b text-left text-slate-500"><th className="py-2">Work Code</th><th>Category</th><th>Unit</th><th>Base Rate</th><th>Effective (+10% CBE + 18% GST)</th><th>Source Type</th></tr></thead>
            <tbody>
              {(costCatalog || []).map((r: any) => (
                <tr key={r.work_code} className="border-b">
                  <td className="py-2 font-mono">{r.work_code}</td>
                  <td>{r.category}</td>
                  <td>{r.unit}</td>
                  <td>₹{r.base_unit_cost_inr}</td>
                  <td className="font-semibold">₹{r.effective_unit_cost_inr}</td>
                  <td><span className="px-2 py-0.5 rounded bg-slate-100 text-[11px]">{r.cost_source_type}</span></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </DataPanel>
    </div>
  )
}

export function AdminPredictivePage() {
  const { data, isLoading, error } = useQuery({ queryKey: ['predictive'], queryFn: () => apiFetch('/api/admin/predictive-analysis') })
  return (
    <div className="space-y-6">
      <DataPanel
        title="Coimbatore Historical Monthly Rainfall (2024–2025)"
        origin="REAL"
        source="Open-Meteo ERA5 Historical Archive (Coimbatore 11.0168N, 76.9558E)"
        units="mm"
        loading={isLoading}
        error={error}
      >
        <div className="h-64">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={data?.rainfall_summary?.monthly_series || []}>
              <CartesianGrid strokeDasharray="3 3" />
              <XAxis dataKey="month" tick={{ fontSize: 10 }} />
              <YAxis />
              <Tooltip />
              <Line type="monotone" dataKey="rain_mm" stroke="#13A89E" strokeWidth={2.5} name="Rainfall (mm)" />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </DataPanel>

      <DataPanel
        title="Ward-Level Waterlogging & Road Damage Risk Indicators (Not Confirmed Incidents)"
        origin="PREDICTED"
        source="Open-Meteo Rainfall + OSM Drains/Roads + BMC Monsoon Priors"
        units="Risk Score (0.0 – 1.0)"
        loading={isLoading}
      >
        <div className="mb-4 p-3 rounded-lg bg-purple-50 border border-purple-200 text-xs text-purple-900 space-y-1">
          <div><strong>Model Confidence:</strong> {Math.round((data?.model_confidence_overall || 0) * 100)}%</div>
          {(data?.limitations || []).map((l: string, i: number) => <div key={i}>• {l}</div>)}
        </div>
        <div className="overflow-x-auto max-h-96 overflow-y-auto">
          <table className="w-full text-xs">
            <thead><tr className="border-b text-left text-slate-500"><th className="py-2">Ward</th><th>Zone</th><th>Waterlogging Risk</th><th>Road Damage Risk</th><th>Mapped Drains</th><th>Risk Level</th></tr></thead>
            <tbody>
              {(data?.ward_risks || []).slice(0, 30).map((w: any) => (
                <tr key={w.ward_id} className="border-b">
                  <td className="py-2 font-medium">{w.ward_name}</td>
                  <td>{w.zone_name}</td>
                  <td>{w.waterlogging_risk_score}</td>
                  <td>{w.road_damage_risk_score}</td>
                  <td>{w.mapped_drains_waterways}</td>
                  <td><StatusBadge status={w.risk_level} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </DataPanel>
    </div>
  )
}

export function AdminFraudEquityPage() {
  const { data: audit, isLoading, error } = useQuery({ queryKey: ['fraud-equity'], queryFn: () => apiFetch('/api/admin/fraud-equity-audit') })
  const { data: logs } = useQuery({ queryKey: ['audit-logs'], queryFn: () => apiFetch('/api/admin/audit-logs?limit=25') })

  return (
    <div className="space-y-6">
      <DataPanel title="Fraud Detection & Zone Service Equity Audit" origin="SYNTHETIC" source="RepairProof + Complaint Resolution Timestamps" units="Hours / Ratio" loading={isLoading} error={error}>
        <div className="grid md:grid-cols-3 gap-4 mb-4">
          <div className="p-4 rounded-xl border bg-slate-50"><div className="text-xs text-slate-500">Inequality Ratio</div><div className="text-2xl font-bold text-[#0B2545]">{audit?.service_inequality_ratio}x</div><div className="text-[11px] text-slate-500">{audit?.inequality_interpretation}</div></div>
          <div className="p-4 rounded-xl border bg-amber-50"><div className="text-xs text-amber-700">Suspicious Closures</div><div className="text-2xl font-bold text-amber-800">{audit?.suspicious_closures?.length || 0}</div></div>
          <div className="p-4 rounded-xl border bg-red-50"><div className="text-xs text-red-700">Bulk Closure Alerts</div><div className="text-2xl font-bold text-red-800">{audit?.bulk_closure_alerts?.length || 0}</div></div>
        </div>
        <div className="h-56 mb-4">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={audit?.zone_equity || []}>
              <XAxis dataKey="zone_name" tick={{ fontSize: 11 }} />
              <YAxis />
              <Tooltip />
              <Bar dataKey="avg_resolution_hours" name="Avg Resolution (hrs)" fill="#0B2545" radius={[6, 6, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
        <div className="space-y-2 text-xs">
          {(audit?.suspicious_closures || []).map((s: any, idx: number) => (
            <div key={idx} className="p-3 rounded-lg border border-amber-200 bg-amber-50/40 flex justify-between">
              <span><strong>{s.ticket_number}</strong> [{s.flag_type}]: {s.reason}</span>
              <StatusBadge status={s.severity} />
            </div>
          ))}
        </div>
      </DataPanel>

      <DataPanel title="Immutable Administrative Audit Trail" origin="REAL" source="AuditLog Database">
        <div className="overflow-x-auto max-h-64 overflow-y-auto">
          <table className="w-full text-xs">
            <thead><tr className="border-b text-left text-slate-500"><th className="py-2">Action</th><th>Role</th><th>Entity</th><th>Timestamp</th></tr></thead>
            <tbody>
              {(logs || []).map((l: any) => (
                <tr key={l.id} className="border-b"><td className="py-2 font-medium">{l.action}</td><td>{l.actor_role}</td><td>{l.entity_type}:{l.entity_id}</td><td>{l.created_at}</td></tr>
              ))}
            </tbody>
          </table>
        </div>
      </DataPanel>
    </div>
  )
}

export function AdminWardManagementPage() {
  const { data: wards, isLoading } = useQuery({ queryKey: ['wards'], queryFn: () => apiFetch('/api/gis/wards') })
  const features = wards?.features || []
  return (
    <DataPanel title="Coimbatore Ward Management (100 CCMC Wards)" origin="REAL" source="CCMC Ward Boundary KML" units="sq.km" loading={isLoading}>
      <div className="overflow-x-auto max-h-[520px] overflow-y-auto">
        <table className="w-full text-xs">
          <thead><tr className="border-b text-left text-slate-500"><th className="py-2">Ward #</th><th>Name</th><th>Tamil</th><th>Zone</th><th>LGD Code</th><th>Area (km²)</th><th>Complaints</th></tr></thead>
          <tbody>
            {features.map((f: any) => {
              const p = f.properties
              return (
                <tr key={p.id} className="border-b">
                  <td className="py-2 font-bold">{p.ward_number}</td><td>{p.ward_name}</td><td>{p.ward_name_ta}</td><td>{p.zone_name}</td><td>{p.ward_lgd_code}</td><td>{p.area_sq_km}</td><td>{p.complaint_count}</td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    </DataPanel>
  )
}

export function AdminDepartmentManagementPage() {
  const { data: depts, isLoading } = useQuery({ queryKey: ['depts'], queryFn: () => apiFetch('/api/gis/departments') })
  return (
    <DataPanel title="CCMC & State Department Directory" origin="REAL" source="TN MAWS Policy Note 2025-26 + Layer List.xlsx" loading={isLoading}>
      <div className="overflow-x-auto">
        <table className="w-full text-xs">
          <thead><tr className="border-b text-left text-slate-500"><th className="py-2">Code</th><th>Department</th><th>Tamil Name</th><th>Parent Agency</th><th>SLA (hrs)</th></tr></thead>
          <tbody>
            {(depts || []).map((d: any) => (
              <tr key={d.id} className="border-b">
                <td className="py-2 font-mono font-semibold">{d.code}</td><td>{d.name}</td><td>{d.name_ta}</td><td>{d.parent_agency}</td><td>{d.sla_hours}h</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </DataPanel>
  )
}

export function AdminWorkerManagementPage() {
  const qc = useQueryClient()
  const { data: workers, isLoading } = useQuery({ queryKey: ['workers'], queryFn: () => apiFetch('/api/admin/workers') })
  const { data: depts } = useQuery({ queryKey: ['depts'], queryFn: () => apiFetch('/api/gis/departments') })
  const [fullName, setFullName] = useState('')
  const [workerCode, setWorkerCode] = useState('')
  const [password, setPassword] = useState('Worker@2026')
  const [deptId, setDeptId] = useState('')

  const createMut = useMutation({
    mutationFn: () => apiFetch('/api/admin/workers', {
      method: 'POST',
      body: JSON.stringify({ full_name: fullName, worker_code: workerCode, password, department_id: Number(deptId) }),
    }),
    onSuccess: () => {
      setFullName(''); setWorkerCode('')
      qc.invalidateQueries({ queryKey: ['workers'] })
    },
  })

  return (
    <div className="space-y-6">
      <DataPanel title="Create Field Worker Account" origin="REAL" source="CCMC Staff Directory">
        <form onSubmit={(e) => { e.preventDefault(); createMut.mutate() }} className="grid md:grid-cols-5 gap-3 text-xs">
          <input value={fullName} onChange={(e) => setFullName(e.target.value)} required placeholder="Full Name" className="border rounded px-2.5 py-2" />
          <input value={workerCode} onChange={(e) => setWorkerCode(e.target.value)} required placeholder="WRK-NEW-01" className="border rounded px-2.5 py-2" />
          <input value={password} onChange={(e) => setPassword(e.target.value)} required type="password" placeholder="Password" className="border rounded px-2.5 py-2" />
          <select value={deptId} onChange={(e) => setDeptId(e.target.value)} required className="border rounded px-2.5 py-2">
            <option value="">Select Dept...</option>
            {(depts || []).map((d: any) => <option key={d.id} value={d.id}>{d.name}</option>)}
          </select>
          <button type="submit" className="px-4 py-2 rounded bg-[#0B2545] text-white font-semibold">Create Worker</button>
        </form>
      </DataPanel>
      <DataPanel title="Registered Workers" origin="SYNTHETIC" source="CCMC Staff Table" loading={isLoading}>
        <table className="w-full text-xs">
          <thead><tr className="border-b text-left text-slate-500"><th className="py-2">Worker ID</th><th>Name</th><th>Department</th><th>Origin</th></tr></thead>
          <tbody>
            {(workers || []).map((w: any) => (
              <tr key={w.id} className="border-b"><td className="py-2 font-mono">{w.worker_code}</td><td>{w.full_name}</td><td>{w.department_name}</td><td><OriginBadge origin={w.is_synthetic ? 'SYNTHETIC' : 'REAL'} /></td></tr>
            ))}
          </tbody>
        </table>
      </DataPanel>
    </div>
  )
}

export function AdminDatasetStatusPage() {
  const { data, isLoading, error } = useQuery({ queryKey: ['datasets-status'], queryFn: () => apiFetch('/api/gis/datasets-status') })
  const counts = data?.database_counts || {}
  return (
    <div className="space-y-6">
      <DataPanel title="Live Database & Dataset Provenance" origin="REAL" source="PostGIS Database + Acquisition/Quality Logs" loading={isLoading} error={error}>
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3 text-xs">
          <div className="p-3 rounded-xl bg-emerald-50 border border-emerald-200"><div>CCMC Wards (Real)</div><div className="text-xl font-bold">{counts.wards_real}</div></div>
          <div className="p-3 rounded-xl bg-emerald-50 border border-emerald-200"><div>OSM Assets (Real)</div><div className="text-xl font-bold">{counts.infrastructure_assets_real}</div></div>
          <div className="p-3 rounded-xl bg-emerald-50 border border-emerald-200"><div>Rainfall Days (Real)</div><div className="text-xl font-bold">{counts.rainfall_days_real}</div></div>
          <div className="p-3 rounded-xl bg-amber-50 border border-amber-200"><div>Complaints (Synth / Real)</div><div className="text-xl font-bold">{counts.complaints_synthetic} / {counts.complaints_real_citizen}</div></div>
        </div>
      </DataPanel>

      <DataPanel title="Data Quality Checks (Phase 3)" origin="REAL" source="data/metadata/data_quality_report.json" loading={isLoading}>
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead><tr className="border-b text-left text-slate-500"><th className="py-2">Dataset</th><th>In</th><th>Out</th><th>Dups Removed</th><th>Coimbatore?</th><th>Notes</th></tr></thead>
            <tbody>
              {(data?.quality_checks || []).map((q: any, i: number) => (
                <tr key={i} className="border-b">
                  <td className="py-2 font-medium">{q.dataset}</td><td>{q.total_in}</td><td>{q.total_out}</td><td>{q.duplicates_removed}</td>
                  <td>{q.covers_coimbatore ? 'YES' : 'External Benchmark'}</td><td className="text-slate-500">{q.notes}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </DataPanel>
    </div>
  )
}
