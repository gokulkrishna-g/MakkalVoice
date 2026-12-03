import React from 'react'
import { AlertTriangle, CheckCircle2, Database, Loader2, ShieldAlert, XCircle } from 'lucide-react'

export type DataOriginType = 'REAL' | 'SYNTHETIC' | 'SIMULATED' | 'PREDICTED'

export function OriginBadge({ origin }: { origin: DataOriginType }) {
  const styles: Record<DataOriginType, string> = {
    REAL: 'bg-emerald-100 text-emerald-800 border-emerald-300',
    SYNTHETIC: 'bg-amber-100 text-amber-800 border-amber-300',
    SIMULATED: 'bg-sky-100 text-sky-800 border-sky-300',
    PREDICTED: 'bg-purple-100 text-purple-800 border-purple-300',
  }
  return (
    <span className={`inline-flex items-center gap-1 px-2 py-0.5 text-[11px] font-semibold rounded border ${styles[origin]}`}>
      <Database className="w-3 h-3" />
      {origin}
    </span>
  )
}

export function StatusBadge({ status }: { status: string }) {
  const s = (status || '').toUpperCase()
  if (
    s === 'VERIFIED' ||
    s === 'VERIFIED_CLOSED' ||
    s === 'ELIGIBLE_FOR_VERIFICATION' ||
    s === 'MATCHED' ||
    s === 'RESOLVED' ||
    s === 'COMPLETED' ||
    s === 'APPROVED'
  ) {
    return (
      <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium bg-emerald-100 text-emerald-800">
        <CheckCircle2 className="w-3.5 h-3.5" /> {status}
      </span>
    )
  }
  if (
    s === 'CONTRADICTED' ||
    s === 'REJECTED' ||
    s === 'NOT_RESOLVED' ||
    s === 'CATEGORY_MISMATCH' ||
    s === 'UNRELATED_SCENE' ||
    s === 'LOCATION_MISMATCH' ||
    s === 'CITIZEN_DISPUTED' ||
    s === 'DISPUTED' ||
    s === 'PING_PONG_FLAGGED' ||
    s === 'CRITICAL' ||
    s === 'HIGH'
  ) {
    return (
      <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium bg-red-100 text-red-800">
        <XCircle className="w-3.5 h-3.5" /> {status}
      </span>
    )
  }
  if (
    s === 'UNVERIFIED' ||
    s === 'MANUAL_REVIEW' ||
    s === 'UNCERTAIN' ||
    s === 'PENDING' ||
    s === 'OPEN' ||
    s === 'MEDIUM' ||
    s === 'REPAIR_UPLOADED'
  ) {
    return (
      <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium bg-amber-100 text-amber-800">
        <AlertTriangle className="w-3.5 h-3.5" /> {status}
      </span>
    )
  }
  return (
    <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium bg-slate-100 text-slate-700">
      {status}
    </span>
  )
}

interface DataPanelProps {
  title: string
  origin: DataOriginType
  source: string
  units?: string
  lastUpdated?: string
  loading?: boolean
  error?: unknown
  isEmpty?: boolean
  children: React.ReactNode
  rightAction?: React.ReactNode
}

export function DataPanel({
  title,
  origin,
  source,
  units,
  lastUpdated = '2026-12-03',
  loading,
  error,
  isEmpty,
  children,
  rightAction,
}: DataPanelProps) {
  return (
    <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
      <div className="px-5 py-3.5 border-b border-slate-100 flex flex-wrap items-center justify-between gap-2 bg-slate-50/60">
        <div className="flex items-center gap-2.5">
          <h3 className="font-semibold text-[#0B2545] text-sm md:text-base">{title}</h3>
          <OriginBadge origin={origin} />
        </div>
        {rightAction}
      </div>
      <div className="p-5">
        {loading ? (
          <div className="flex items-center justify-center py-12 text-slate-500 gap-2">
            <Loader2 className="w-5 h-5 animate-spin text-[#13A89E]" />
            <span>Loading live data...</span>
          </div>
        ) : error ? (
          <div className="flex items-center gap-2 p-4 rounded-lg bg-red-50 text-red-700 text-sm">
            <ShieldAlert className="w-5 h-5 shrink-0" />
            <span>{(error as Error)?.message || 'Failed to load data from backend API.'}</span>
          </div>
        ) : isEmpty ? (
          <div className="py-10 text-center text-slate-500 text-sm">No matching records found.</div>
        ) : (
          children
        )}
      </div>
      <div className="px-5 py-2 bg-slate-50 border-t border-slate-100 text-[11px] text-slate-500 flex flex-wrap gap-x-4 gap-y-1">
        <span><strong>Source:</strong> {source}</span>
        {units && <span><strong>Units:</strong> {units}</span>}
        <span><strong>Updated:</strong> {lastUpdated}</span>
      </div>
    </div>
  )
}

export function BrandLogo({ compact = false }: { compact?: boolean }) {
  return (
    <div className="flex items-center gap-2.5">
      <div className="w-9 h-9 rounded-lg bg-[#13A89E] flex items-center justify-center shadow-sm shrink-0">
        <svg viewBox="0 0 36 36" className="w-6 h-6 text-white" fill="none">
          <path d="M18 3L5 8.5V17.5C5 25.5 10.6 31.8 18 34C25.4 31.8 31 25.5 31 17.5V8.5L18 3Z" stroke="currentColor" strokeWidth="2.4" fill="rgba(255,255,255,0.12)" />
          <path d="M12 18.5C12 15.2 14.7 12.5 18 12.5C21.3 12.5 24 15.2 24 18.5" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" />
          <circle cx="18" cy="21" r="2.5" fill="currentColor" />
        </svg>
      </div>
      {!compact && (
        <div className="leading-tight">
          <div className="font-bold tracking-tight text-sm md:text-base">
            MakkalVoice <span className="text-[#13A89E] font-semibold">மக்கள் குரல்</span>
          </div>
          <div className="text-[10px] opacity-80">Your Voice. Your Ward. Your City.</div>
        </div>
      )}
    </div>
  )
}
