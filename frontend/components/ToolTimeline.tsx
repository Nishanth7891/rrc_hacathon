'use client'

import { WSEvent } from '@/lib/websocket'

interface ToolCall {
  tool: string
  params: Record<string, unknown>
  source: string
  as_of: string
  result: unknown
  duration_ms?: number
  ok: boolean
  timestamp: string
}

export default function ToolTimeline({ events }: { events: WSEvent[] }) {
  const calls: ToolCall[] = events.map(e => ({
    tool: e.data.tool as string,
    params: e.data.params as Record<string, unknown>,
    source: e.data.source as string,
    as_of: e.data.as_of as string,
    result: e.data.result,
    duration_ms: e.data.duration_ms as number,
    ok: e.data.ok as boolean,
    timestamp: e.timestamp,
  })).reverse()

  const toolColor: Record<string, string> = {
    mandi_advice: 'border-green-500',
    rain_check: 'border-blue-400',
    check_eligibility: 'border-purple-400',
    generate_scheme_pdf: 'border-amber-400',
    send_whatsapp: 'border-pink-400',
    get_profile: 'border-slate-400',
    save_profile: 'border-slate-400',
  }

  return (
    <div className="flex flex-col h-full">
      <h2 className="text-sm font-semibold text-green-400 uppercase tracking-wider mb-3 flex items-center gap-2">
        <span className="w-2 h-2 rounded-full bg-green-400" />
        Tool Timeline
      </h2>
      <div className="flex-1 overflow-y-auto space-y-2 pr-1">
        {calls.length === 0 && (
          <p className="text-slate-500 text-sm italic">No tool calls yet...</p>
        )}
        {calls.map((c, i) => (
          <div key={i} className={`border-l-2 pl-3 py-1 ${toolColor[c.tool] ?? 'border-slate-500'}`}>
            <div className="flex items-center justify-between">
              <span className="text-xs font-mono font-bold text-white">{c.tool}()</span>
              <span className={`text-[10px] px-1.5 py-0.5 rounded ${c.ok ? 'bg-green-900 text-green-300' : 'bg-red-900 text-red-300'}`}>
                {c.ok ? 'OK' : 'ERR'} {c.duration_ms ? `${c.duration_ms}ms` : ''}
              </span>
            </div>
            <div className="text-[10px] text-slate-400 mt-0.5">
              <span className="text-slate-300">source:</span> {c.source}
              {c.as_of && <span className="ml-2"><span className="text-slate-300">as_of:</span> {c.as_of}</span>}
            </div>
            {Boolean(c.params && Object.keys(c.params).length > 0) && (
              <div className="text-[10px] text-amber-300/90 font-mono mt-0.5 bg-slate-950/60 px-1.5 py-0.5 rounded">
                args: {JSON.stringify(c.params)}
              </div>
            )}
            {Boolean(c.result) && (
              <details className="mt-1" open>
                <summary className="text-[10px] text-slate-400 cursor-pointer hover:text-slate-200">result</summary>
                <pre className="text-[10px] text-green-300 mt-1 overflow-x-auto max-h-24 bg-slate-900 rounded p-1">
                  {JSON.stringify(c.result, null, 2)}
                </pre>
              </details>
            )}
            <div className="text-[10px] text-slate-600 mt-0.5">{new Date(c.timestamp).toLocaleTimeString()}</div>
          </div>
        ))}
      </div>
    </div>
  )
}
