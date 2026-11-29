'use client'

import { useEffect, useRef } from 'react'
import { WSEvent } from '@/lib/websocket'

interface TranscriptTurn {
  speaker: 'farmer' | 'agent'
  text: string
  lang: string
  english_subtitle: string
  timestamp: string
}

export default function TranscriptPanel({ events }: { events: WSEvent[] }) {
  const bottomRef = useRef<HTMLDivElement>(null)

  const turns: TranscriptTurn[] = events.map(e => ({
    speaker: e.data.speaker as 'farmer' | 'agent',
    text: e.data.text as string,
    lang: e.data.lang as string,
    english_subtitle: e.data.english_subtitle as string,
    timestamp: e.timestamp,
  }))

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [turns.length])

  return (
    <div className="flex flex-col h-full">
      <h2 className="text-sm font-semibold text-blue-400 uppercase tracking-wider mb-3 flex items-center gap-2">
        <span className="w-2 h-2 rounded-full bg-blue-400 animate-pulse" />
        Live Transcript
      </h2>
      <div className="flex-1 overflow-y-auto space-y-3 pr-1">
        {turns.length === 0 && (
          <p className="text-slate-500 text-sm italic">Waiting for call...</p>
        )}
        {turns.map((turn, i) => (
          <div key={i} className={`flex ${turn.speaker === 'farmer' ? 'justify-start' : 'justify-end'}`}>
            <div className={`max-w-[85%] rounded-lg px-3 py-2 ${
              turn.speaker === 'farmer'
                ? 'bg-slate-700 text-white'
                : 'bg-blue-700 text-white'
            }`}>
              <div className="text-xs font-semibold mb-1 opacity-70 uppercase">
                {turn.speaker === 'farmer' ? '🧑‍🌾 Farmer' : '🤖 Agent'}
                <span className="ml-2 font-normal text-[10px]">[{turn.lang}]</span>
              </div>
              <div className="text-sm">{turn.text}</div>
              {turn.english_subtitle && turn.english_subtitle !== turn.text && (
                <div className="text-xs text-slate-300 mt-1 italic">
                  "{turn.english_subtitle}"
                </div>
              )}
              <div className="text-[10px] text-slate-400 mt-1">
                {new Date(turn.timestamp).toLocaleTimeString()}
              </div>
            </div>
          </div>
        ))}
        <div ref={bottomRef} />
      </div>
    </div>
  )
}
