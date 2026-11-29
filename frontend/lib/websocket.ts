'use client'

import { useEffect, useRef, useState, useCallback } from 'react'

export interface WSEvent {
  event: string
  timestamp: string
  call_id: string | null
  data: Record<string, unknown>
}

export function useWebSocket(url: string) {
  const [events, setEvents] = useState<WSEvent[]>([])
  const [connected, setConnected] = useState(false)
  const ws = useRef<WebSocket | null>(null)
  const retryDelay = useRef(1000)
  const retryTimer = useRef<ReturnType<typeof setTimeout> | null>(null)

  const connect = useCallback(() => {
    if (ws.current?.readyState === WebSocket.OPEN) return

    try {
      ws.current = new WebSocket(url)

      ws.current.onopen = () => {
        setConnected(true)
        retryDelay.current = 1000
      }

      ws.current.onmessage = (e: MessageEvent) => {
        try {
          const event: WSEvent = JSON.parse(e.data as string)
          setEvents(prev => [...prev.slice(-500), event]) // keep last 500 events
        } catch {}
      }

      ws.current.onerror = () => {
        setConnected(false)
      }

      ws.current.onclose = () => {
        setConnected(false)
        // Exponential backoff reconnect
        const delay = Math.min(retryDelay.current, 30000)
        retryDelay.current = delay * 2
        retryTimer.current = setTimeout(connect, delay)
      }
    } catch {}
  }, [url])

  useEffect(() => {
    connect()
    return () => {
      if (retryTimer.current) clearTimeout(retryTimer.current)
      ws.current?.close()
    }
  }, [connect])

  const send = useCallback((data: Record<string, unknown>) => {
    if (ws.current?.readyState === WebSocket.OPEN) {
      ws.current.send(JSON.stringify(data))
    }
  }, [])

  // Filtered views by event type
  const transcriptEvents = events.filter(e => e.event === 'transcript_update')
  const toolEvents = events.filter(e => e.event === 'tool_called')
  const memoryEvents = events.filter(e => e.event === 'memory_updated')
  const impactEvents = events.filter(e => e.event === 'impact_recorded')
  const alertEvents = events.filter(e => e.event === 'alert_triggered')

  return { events, connected, send, transcriptEvents, toolEvents, memoryEvents, impactEvents, alertEvents }
}
