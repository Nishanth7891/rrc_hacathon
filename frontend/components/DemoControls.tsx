'use client'

import React, { useState, useEffect, useRef } from 'react'
import QRCode from 'qrcode'

interface DemoControlsProps {
  onReset?: () => void
}

export default function DemoControls({ onReset }: DemoControlsProps) {
  const [callUrl, setCallUrl] = useState('')
  const [judgeConnected, setJudgeConnected] = useState(false)
  const [judgeInfo, setJudgeInfo] = useState<{ sessionId?: string; language?: string; phone?: string }>({})
  const [actionStatus, setActionStatus] = useState<string | null>(null)
  const [hasPdf, setHasPdf] = useState(false)
  const [pdfUrl, setPdfUrl] = useState('')
  const canvasRef = useRef<HTMLCanvasElement | null>(null)

  const getBackendUrl = () => {
    if (typeof window === 'undefined') return 'http://localhost:8000'
    const host = window.location.hostname || 'localhost'
    return process.env.NEXT_PUBLIC_API_URL || process.env.NEXT_PUBLIC_BACKEND_URL || `http://${host}:8000`
  }

  // Auto-detect public call URL
  useEffect(() => {
    if (typeof window !== 'undefined') {
      // Use env var if set (tunnel URL), else fallback to current host
      const envCallUrl = process.env.NEXT_PUBLIC_CALL_URL
      if (envCallUrl) {
        setCallUrl(envCallUrl)
        return
      }
      const isLocal = window.location.hostname === 'localhost' || window.location.hostname === '127.0.0.1'
      const defaultHost = isLocal ? window.location.hostname + ':3000' : window.location.host
      const url = `${window.location.protocol}//${defaultHost}/call`
      setCallUrl(url)
    }
  }, [])

  // Render QR code whenever callUrl changes
  useEffect(() => {
    if (canvasRef.current && callUrl) {
      QRCode.toCanvas(
        canvasRef.current,
        callUrl,
        {
          width: 140,
          margin: 1,
          color: {
            dark: '#ffffff',
            light: '#0f172a',
          },
        },
        (error) => {
          if (error) console.error('QR code generation error:', error)
        }
      )
    }
  }, [callUrl])

  // Poll status occasionally or listen to WS events
  useEffect(() => {
    const checkStatus = async () => {
      try {
        const res = await fetch(`${getBackendUrl()}/api/call/status`)
        const data = await res.json()
        if (data.active_session) {
          setJudgeConnected(true)
          setJudgeInfo({
            sessionId: data.active_session.session_id,
            language: data.active_session.language,
            phone: data.active_session.phone,
          })
        } else {
          setJudgeConnected(false)
        }
      } catch {
        // backend might be starting
      }
    }

    checkStatus()
    const timer = setInterval(checkStatus, 3000)
    return () => clearInterval(timer)
  }, [])

  // Simulate missed call
  const handleSimulateMissedCall = async () => {
    setActionStatus('Simulating missed call...')
    try {
      const res = await fetch(`${getBackendUrl()}/api/call/missed-call`, {
        method: 'POST',
      })
      if (res.ok) {
        setActionStatus('✅ Missed call simulated! Phone is ringing.')
      } else {
        setActionStatus('❌ Failed to trigger missed call.')
      }
    } catch (e: unknown) {
      const msg = e instanceof Error ? e.message : String(e)
      setActionStatus(`❌ Error: ${msg}`)
    }
    setTimeout(() => setActionStatus(null), 4000)
  }

  // Simulate price jump alert
  const handleSimulatePriceJump = async () => {
    setActionStatus('Triggering price jump alert (+18%)...')
    try {
      const res = await fetch(`${getBackendUrl()}/api/call/simulate-alert`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          alert_type: 'price_jump',
          price_jump_pct: 18.0,
        }),
      })
      if (res.ok) {
        setActionStatus('✅ Price jump alert sent! Outbound call ringing.')
      } else {
        setActionStatus('❌ Failed to trigger price jump.')
      }
    } catch (e: unknown) {
      const msg = e instanceof Error ? e.message : String(e)
      setActionStatus(`❌ Error: ${msg}`)
    }
    setTimeout(() => setActionStatus(null), 4000)
  }

  // Simulate rain warning alert
  const handleSimulateRain = async () => {
    setActionStatus('Triggering rain forecast warning...')
    try {
      const res = await fetch(`${getBackendUrl()}/api/call/simulate-alert`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          alert_type: 'rain',
        }),
      })
      if (res.ok) {
        setActionStatus('✅ Rain warning sent! Outbound call ringing.')
      } else {
        setActionStatus('❌ Failed to trigger rain alert.')
      }
    } catch (e: unknown) {
      const msg = e instanceof Error ? e.message : String(e)
      setActionStatus(`❌ Error: ${msg}`)
    }
    setTimeout(() => setActionStatus(null), 4000)
  }

  // Reset demo
  const handleResetDemo = async () => {
    if (!confirm('Are you sure you want to reset the demo? All demo data and judge sessions will be wiped clean.')) {
      return
    }
    setActionStatus('Resetting all demo sessions...')
    try {
      const res = await fetch(`${getBackendUrl()}/api/call/reset`, {
        method: 'POST',
      })
      if (res.ok) {
        setJudgeConnected(false)
        setJudgeInfo({})
        setHasPdf(false)
        setPdfUrl('')
        setActionStatus('✅ Demo state wiped clean for next judge!')
        if (onReset) onReset()
      }
    } catch (e: unknown) {
      const msg = e instanceof Error ? e.message : String(e)
      setActionStatus(`❌ Error: ${msg}`)
    }
    setTimeout(() => setActionStatus(null), 4000)
  }

  return (
    <div className="flex flex-col h-full space-y-3">
      {/* Title & Judge Phone Indicator */}
      <div className="flex items-center justify-between">
        <h2 className="text-sm font-bold text-amber-400 uppercase tracking-wider flex items-center gap-2">
          <span className="w-2.5 h-2.5 rounded-full bg-amber-400" />
          Live Demo Controls
        </h2>
        <div
          className={`px-2.5 py-1 rounded-full text-[11px] font-semibold flex items-center gap-1.5 border ${
            judgeConnected
              ? 'bg-emerald-950/80 border-emerald-500 text-emerald-400'
              : 'bg-slate-800 border-slate-700 text-slate-400'
          }`}
        >
          <span className={`w-2 h-2 rounded-full ${judgeConnected ? 'bg-emerald-400 animate-ping' : 'bg-slate-500'}`} />
          {judgeConnected ? `Judge Phone Connected (${judgeInfo.language?.toUpperCase() || 'HI'})` : 'Waiting for Judge'}
        </div>
      </div>

      {/* QR Code and URL Row */}
      <div className="bg-slate-950/70 border border-slate-800 rounded-xl p-3 flex items-center gap-4">
        <div className="bg-slate-900 p-1.5 rounded-lg border border-slate-700 shrink-0">
          <canvas ref={canvasRef} className="rounded" />
        </div>
        <div className="flex-1 min-w-0 space-y-1.5">
          <div className="text-[11px] font-semibold text-slate-300">📱 Scan to Join on Mobile</div>
          <p className="text-[10px] text-slate-400 leading-tight">
            Ask judge to scan this QR code with their mobile phone camera to start the demo call.
          </p>
          <input
            type="text"
            value={callUrl}
            onChange={(e) => setCallUrl(e.target.value)}
            className="w-full bg-slate-900 border border-slate-700 rounded px-2 py-1 text-[11px] text-emerald-400 font-mono truncate focus:outline-none focus:border-emerald-500"
            placeholder="http://localhost:3000/call"
          />
        </div>
      </div>

      {/* Action Buttons Grid */}
      <div className="grid grid-cols-2 gap-2">
        <button
          onClick={handleSimulateMissedCall}
          className="bg-blue-600/90 hover:bg-blue-500 active:scale-98 text-white font-semibold py-2 px-3 rounded-lg text-xs flex items-center justify-center gap-1.5 shadow transition"
        >
          <span>📞</span>
          <span>Simulate Missed Call</span>
        </button>

        <button
          onClick={handleSimulatePriceJump}
          className="bg-emerald-600/90 hover:bg-emerald-500 active:scale-98 text-white font-semibold py-2 px-3 rounded-lg text-xs flex items-center justify-center gap-1.5 shadow transition"
        >
          <span>📈</span>
          <span>Simulate Price Jump</span>
        </button>

        <button
          onClick={handleSimulateRain}
          className="bg-cyan-700/90 hover:bg-cyan-600 active:scale-98 text-white font-semibold py-2 px-3 rounded-lg text-xs flex items-center justify-center gap-1.5 shadow transition"
        >
          <span>🌧️</span>
          <span>Simulate Rain Warning</span>
        </button>

        <button
          onClick={handleResetDemo}
          className="bg-rose-700/90 hover:bg-rose-600 active:scale-98 text-white font-semibold py-2 px-3 rounded-lg text-xs flex items-center justify-center gap-1.5 shadow transition"
        >
          <span>🔄</span>
          <span>Reset Demo (Wipe)</span>
        </button>
      </div>

      {/* PDF Download Button if generated */}
      <div className="flex items-center gap-2">
        <a
          href={`${getBackendUrl()}/api/call/pdf/latest/download`}
          target="_blank"
          rel="noopener noreferrer"
          className="w-full bg-indigo-700/80 hover:bg-indigo-600 text-white font-medium py-1.5 px-3 rounded-lg text-xs flex items-center justify-center gap-1.5 border border-indigo-500/50 transition"
        >
          <span>📄</span>
          <span>Download Generated Scheme PDF</span>
        </a>
      </div>

      {/* Status Feedback */}
      {actionStatus && (
        <div className="text-xs bg-slate-900 border border-slate-700 text-amber-300 rounded px-2.5 py-1.5 animate-fade-in text-center font-medium">
          {actionStatus}
        </div>
      )}
    </div>
  )
}
