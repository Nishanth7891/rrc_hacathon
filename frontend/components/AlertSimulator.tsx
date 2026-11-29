'use client'

import { useState } from 'react'

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? 'http://localhost:8000'

export default function AlertSimulator() {
  const [phone, setPhone] = useState('+919876543210')
  const [commodity, setCommodity] = useState('onion')
  const [jumpPct, setJumpPct] = useState(15)
  const [status, setStatus] = useState<'idle' | 'loading' | 'success' | 'error'>('idle')
  const [msg, setMsg] = useState('')

  const simulate = async () => {
    setStatus('loading')
    setMsg('')
    try {
      const res = await fetch(`${API_URL}/api/call/simulate-alert`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          alert_type: 'price_jump',
          crop: commodity,
          price_jump_pct: jumpPct,
        }),
      })
      if (!res.ok) throw new Error(`HTTP ${res.status}`)
      const data = await res.json()
      setStatus('success')
      setMsg(data.outbound_call_triggered ? '✅ Outbound call triggered! Check transcript.' : '✅ Event emitted.')
    } catch (e) {
      setStatus('error')
      setMsg(`❌ Failed: ${(e as Error).message}`)
    }
  }

  return (
    <div className="flex flex-col h-full">
      <h2 className="text-sm font-semibold text-red-400 uppercase tracking-wider mb-3 flex items-center gap-2">
        <span className="w-2 h-2 rounded-full bg-red-400" />
        Alert Simulator
      </h2>

      <div className="space-y-3 flex-1">
        <div>
          <label className="text-xs text-slate-400 block mb-1">Farmer Phone</label>
          <input
            className="w-full bg-slate-800 text-white text-sm rounded px-2 py-1.5 border border-slate-600 focus:border-red-400 outline-none"
            value={phone}
            onChange={e => setPhone(e.target.value)}
            placeholder="+919876543210"
          />
        </div>
        <div>
          <label className="text-xs text-slate-400 block mb-1">Commodity</label>
          <select
            className="w-full bg-slate-800 text-white text-sm rounded px-2 py-1.5 border border-slate-600 focus:border-red-400 outline-none"
            value={commodity}
            onChange={e => setCommodity(e.target.value)}
          >
            {['onion', 'wheat', 'rice', 'potato', 'tomato', 'cotton'].map(c => (
              <option key={c} value={c}>{c}</option>
            ))}
          </select>
        </div>
        <div>
          <label className="text-xs text-slate-400 block mb-1">Price Jump %: {jumpPct}%</label>
          <input
            type="range" min={5} max={50} step={5}
            className="w-full accent-red-400"
            value={jumpPct}
            onChange={e => setJumpPct(Number(e.target.value))}
          />
        </div>

        <button
          onClick={simulate}
          disabled={status === 'loading'}
          className="w-full bg-red-600 hover:bg-red-500 disabled:bg-slate-700 text-white font-semibold py-2 rounded transition-colors text-sm"
        >
          {status === 'loading' ? '⏳ Simulating...' : '🚨 Simulate Price Jump'}
        </button>

        {msg && (
          <div className={`text-xs rounded px-3 py-2 ${status === 'success' ? 'bg-green-900/50 text-green-300' : 'bg-red-900/50 text-red-300'}`}>
            {msg}
          </div>
        )}

        <div className="text-[10px] text-slate-500 leading-relaxed">
          Triggers proactive outbound call to the farmer and emits an alert event to this dashboard. Used to demo the "agent calls farmer first" feature.
        </div>
      </div>
    </div>
  )
}
