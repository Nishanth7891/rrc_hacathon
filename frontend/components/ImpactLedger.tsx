'use client'

import { WSEvent } from '@/lib/websocket'
import { useState } from 'react'

interface ImpactEntry {
  kind: string
  amount_inr: number
  assumptions: Record<string, unknown>
  timestamp: string
}

const KIND_LABEL: Record<string, string> = {
  mandi_savings: '₹ Mandi Savings',
  scheme_found: '📋 Scheme Found',
  application_prepared: '📄 Application Prepared',
}

export default function ImpactLedger({ events }: { events: WSEvent[] }) {
  const [hoveredIdx, setHoveredIdx] = useState<number | null>(null)

  const entries: ImpactEntry[] = events.map(e => ({
    kind: e.data.kind as string,
    amount_inr: (e.data.amount_inr as number) ?? 0,
    assumptions: (e.data.assumptions as Record<string, unknown>) ?? {},
    timestamp: e.timestamp,
  }))

  const totalInr = entries.reduce((sum, e) => sum + (e.amount_inr || 0), 0)
  const mandiCount = entries.filter(e => e.kind === 'mandi_savings').length
  const schemeCount = entries.filter(e => e.kind === 'scheme_found').length

  return (
    <div className="flex flex-col h-full">
      <h2 className="text-sm font-semibold text-amber-400 uppercase tracking-wider mb-3 flex items-center gap-2">
        <span className="w-2 h-2 rounded-full bg-amber-400" />
        Impact Ledger
      </h2>

      {/* Big number */}
      <div className="text-center mb-4">
        <div className="text-4xl font-bold text-amber-300">
          ₹{totalInr.toLocaleString('en-IN')}
        </div>
        <div className="text-xs text-slate-400 mt-1">estimated savings this session</div>
        <div className="flex justify-center gap-4 mt-2 text-xs text-slate-400">
          <span>🏪 {mandiCount} mandi advice</span>
          <span>📋 {schemeCount} schemes</span>
        </div>
      </div>

      {/* Entry list */}
      <div className="flex-1 overflow-y-auto space-y-1">
        {entries.length === 0 && (
          <p className="text-slate-500 text-sm italic text-center">No impact recorded yet...</p>
        )}
        {entries.map((e, i) => (
          <div
            key={i}
            className="relative bg-slate-800 rounded px-3 py-2 cursor-default"
            onMouseEnter={() => setHoveredIdx(i)}
            onMouseLeave={() => setHoveredIdx(null)}
          >
            <div className="flex justify-between items-center">
              <span className="text-xs text-slate-300">{KIND_LABEL[e.kind] ?? e.kind}</span>
              <span className="text-sm font-semibold text-amber-300">
                {e.amount_inr ? `₹${e.amount_inr.toLocaleString('en-IN')}` : '—'}
              </span>
            </div>
            <div className="text-[10px] text-slate-500">{new Date(e.timestamp).toLocaleTimeString()}</div>

            {/* Assumptions tooltip */}
            {hoveredIdx === i && Object.keys(e.assumptions).length > 0 && (
              <div className="absolute left-0 bottom-full mb-1 z-10 bg-slate-900 border border-slate-600 rounded p-2 text-[10px] text-slate-300 w-64 shadow-xl">
                <div className="font-semibold text-amber-300 mb-1">Assumptions:</div>
                {Object.entries(e.assumptions).map(([k, v]) => (
                  <div key={k}><span className="text-slate-400">{k}:</span> {String(v)}</div>
                ))}
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  )
}
