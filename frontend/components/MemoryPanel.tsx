'use client'

import { useEffect, useRef, useState } from 'react'
import { WSEvent } from '@/lib/websocket'

interface MemoryField {
  field: string
  value: unknown
  changedAt: number
}

export default function MemoryPanel({ events }: { events: WSEvent[] }) {
  const [memory, setMemory] = useState<Record<string, MemoryField>>({})
  const highlightTimers = useRef<Record<string, ReturnType<typeof setTimeout>>>({})

  useEffect(() => {
    if (events.length === 0) return
    const latest = events[events.length - 1]
    const field = latest.data.field as string
    const newVal = latest.data.new_value

    if (!field || field === 'profile_created') {
      // Bulk update from profile creation
      if (newVal && typeof newVal === 'object') {
        const now = Date.now()
        setMemory(prev => {
          const updated = { ...prev }
          Object.entries(newVal as Record<string, unknown>).forEach(([k, v]) => {
            updated[k] = { field: k, value: v, changedAt: now }
          })
          return updated
        })
      }
      return
    }

    setMemory(prev => ({
      ...prev,
      [field]: { field, value: newVal, changedAt: Date.now() }
    }))

    // Clear highlight after 2s
    if (highlightTimers.current[field]) clearTimeout(highlightTimers.current[field])
    highlightTimers.current[field] = setTimeout(() => {
      setMemory(prev => ({
        ...prev,
        [field]: { ...prev[field], changedAt: 0 }
      }))
    }, 2000)
  }, [events])

  const fields = Object.values(memory).filter(f =>
    f.value !== null && f.value !== undefined && f.value !== '' &&
    !['id', 'created_at', 'updated_at'].includes(f.field)
  )

  return (
    <div className="flex flex-col h-full">
      <h2 className="text-sm font-semibold text-purple-400 uppercase tracking-wider mb-3 flex items-center gap-2">
        <span className="w-2 h-2 rounded-full bg-purple-400" />
        Farmer Memory
      </h2>
      <div className="flex-1 overflow-y-auto">
        {fields.length === 0 && (
          <p className="text-slate-500 text-sm italic">No farmer profile yet...</p>
        )}
        <div className="grid grid-cols-2 gap-1">
          {fields.map(f => {
            const isNew = Date.now() - f.changedAt < 2000
            return (
              <div key={f.field} className={`rounded px-2 py-1 transition-colors duration-500 ${isNew ? 'bg-yellow-900/60 border border-yellow-500' : 'bg-slate-800'}`}>
                <div className="text-[10px] text-slate-400 uppercase">{f.field}</div>
                <div className="text-xs text-white truncate">{String(f.value)}</div>
              </div>
            )
          })}
        </div>
      </div>
    </div>
  )
}
