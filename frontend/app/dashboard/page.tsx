'use client'

import { useWebSocket } from '@/lib/websocket'
import TranscriptPanel from '@/components/TranscriptPanel'
import ToolTimeline from '@/components/ToolTimeline'
import MemoryPanel from '@/components/MemoryPanel'
import ImpactLedger from '@/components/ImpactLedger'
import DemoControls from '@/components/DemoControls'

const WS_URL = process.env.NEXT_PUBLIC_WS_URL ?? 'ws://localhost:8000/ws/dashboard'

export default function DashboardPage() {
  const { connected, transcriptEvents, toolEvents, memoryEvents, impactEvents } = useWebSocket(WS_URL)

  return (
    <div className="min-h-screen bg-[#0f172a] text-slate-100 p-4 flex flex-col justify-between">
      {/* ── Top Header ── */}
      <div className="flex items-center justify-between mb-3 bg-slate-900/90 border border-slate-800 rounded-xl px-5 py-3 shadow-lg">
        <div className="flex items-center gap-3">
          <div className="text-2xl">🌾</div>
          <div>
            <div className="flex items-center gap-3">
              <h1 className="text-xl font-bold tracking-tight text-white">Kisan Voice — Live Presenter Dashboard</h1>
              <span className="bg-amber-500/20 text-amber-400 border border-amber-500/40 text-[11px] font-bold px-2.5 py-0.5 rounded-full uppercase tracking-wider">
                Demo Mode Active (Free Tier)
              </span>
            </div>
            <p className="text-xs text-slate-400">Glass-box observability: tool timeline, live memory extraction, and verified farmer impact</p>
          </div>
        </div>

        <div className="flex items-center gap-3">
          <div className={`flex items-center gap-2 text-xs font-semibold px-3 py-1.5 rounded-full border ${
            connected
              ? 'border-emerald-500 text-emerald-400 bg-emerald-950/80'
              : 'border-rose-500 text-rose-400 bg-rose-950/80 animate-pulse'
          }`}>
            <span className={`w-2.5 h-2.5 rounded-full ${connected ? 'bg-emerald-400' : 'bg-rose-400'}`} />
            {connected ? 'WebSocket Stream Connected' : 'Reconnecting Stream...'}
          </div>
        </div>
      </div>

      {/* ── 5-Panel Glass-Box Grid ── */}
      <div className="grid grid-cols-12 grid-rows-2 gap-3 flex-1 min-h-[calc(100vh-140px)]">
        {/* Transcript — left tall column (4 cols) */}
        <div className="col-span-12 lg:col-span-4 row-span-2 bg-slate-900/90 border border-blue-900/80 rounded-xl p-4 overflow-hidden shadow-md flex flex-col">
          <TranscriptPanel events={transcriptEvents} />
        </div>

        {/* Tool Timeline — center top (4 cols) */}
        <div className="col-span-12 lg:col-span-4 row-span-1 bg-slate-900/90 border border-green-900/80 rounded-xl p-4 overflow-hidden shadow-md flex flex-col">
          <ToolTimeline events={toolEvents} />
        </div>

        {/* Demo Controls & Local QR Code — right top (4 cols) */}
        <div className="col-span-12 lg:col-span-4 row-span-1 bg-slate-900/90 border border-amber-900/80 rounded-xl p-4 overflow-hidden shadow-md flex flex-col">
          <DemoControls />
        </div>

        {/* Memory Panel — center bottom (4 cols) */}
        <div className="col-span-12 lg:col-span-4 row-span-1 bg-slate-900/90 border border-purple-900/80 rounded-xl p-4 overflow-hidden shadow-md flex flex-col">
          <MemoryPanel events={memoryEvents} />
        </div>

        {/* Impact Ledger — right bottom (4 cols) */}
        <div className="col-span-12 lg:col-span-4 row-span-1 bg-slate-900/90 border border-emerald-900/80 rounded-xl p-4 overflow-hidden shadow-md flex flex-col">
          <ImpactLedger events={impactEvents} />
        </div>
      </div>

      {/* ── Footer ── */}
      <footer className="mt-3 pt-2 border-t border-slate-800 text-center text-xs text-slate-400 flex items-center justify-between px-2">
        <span>Powered by Groq LLM (llama-3.3-70b-versatile) & Sarvam AI vernacular speech</span>
        <span className="text-slate-300 font-medium">
          Demo uses a browser call. Phone-line integration (Exotel) is the next step after KYC.
        </span>
        <span>Deterministic Agri Logic • Zero PII Stored</span>
      </footer>
    </div>
  )
}
