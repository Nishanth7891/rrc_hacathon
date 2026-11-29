'use client'

import { useWebSocket } from '@/lib/websocket'
import TranscriptPanel from '@/components/TranscriptPanel'
import ToolTimeline from '@/components/ToolTimeline'
import MemoryPanel from '@/components/MemoryPanel'
import ImpactLedger from '@/components/ImpactLedger'
import AlertSimulator from '@/components/AlertSimulator'

const WS_URL = process.env.NEXT_PUBLIC_WS_URL ?? 'ws://localhost:8000/ws/dashboard'

export default function DashboardPage() {
  const { connected, transcriptEvents, toolEvents, memoryEvents, impactEvents } = useWebSocket(WS_URL)

  return (
    <div className="min-h-screen bg-[#0f172a] text-slate-100 p-4">
      {/* Header */}
      <div className="flex items-center justify-between mb-4">
        <div>
          <h1 className="text-xl font-bold text-white">🌾 Kisan Voice — Live Dashboard</h1>
          <p className="text-xs text-slate-400">Glass-box view of every tool call, farmer memory, and impact</p>
        </div>
        <div className={`flex items-center gap-2 text-xs px-3 py-1.5 rounded-full border ${
          connected
            ? 'border-green-500 text-green-400 bg-green-950'
            : 'border-red-500 text-red-400 bg-red-950 animate-pulse'
        }`}>
          <span className={`w-2 h-2 rounded-full ${connected ? 'bg-green-400' : 'bg-red-400'}`} />
          {connected ? 'Connected' : 'Reconnecting...'}
        </div>
      </div>

      {/* 5-panel grid */}
      <div className="grid grid-cols-12 grid-rows-2 gap-3 h-[calc(100vh-100px)]">

        {/* Transcript — left, tall */}
        <div className="col-span-4 row-span-2 bg-slate-900 border border-blue-900 rounded-xl p-4 overflow-hidden">
          <TranscriptPanel events={transcriptEvents} />
        </div>

        {/* Tool Timeline — center top */}
        <div className="col-span-5 row-span-1 bg-slate-900 border border-green-900 rounded-xl p-4 overflow-hidden">
          <ToolTimeline events={toolEvents} />
        </div>

        {/* Alert Simulator — right top */}
        <div className="col-span-3 row-span-1 bg-slate-900 border border-red-900 rounded-xl p-4 overflow-hidden">
          <AlertSimulator />
        </div>

        {/* Memory Panel — center bottom */}
        <div className="col-span-5 row-span-1 bg-slate-900 border border-purple-900 rounded-xl p-4 overflow-hidden">
          <MemoryPanel events={memoryEvents} />
        </div>

        {/* Impact Ledger — right bottom */}
        <div className="col-span-3 row-span-1 bg-slate-900 border border-amber-900 rounded-xl p-4 overflow-hidden">
          <ImpactLedger events={impactEvents} />
        </div>
      </div>
    </div>
  )
}
