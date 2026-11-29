'use client'

import React, { useState, useEffect, useRef, useCallback } from 'react'

type CallState = 'idle' | 'language_select' | 'waiting' | 'ringing' | 'connected' | 'ended'
type Language = 'hi' | 'en' | 'mr'

interface Subtitle {
  speaker: 'agent' | 'farmer'
  text: string
  english?: string
  time: string
}

export default function CallPage() {
  const [callState, setCallState] = useState<CallState>('idle')
  const [language, setLanguage] = useState<Language>('hi')
  const [sessionId, setSessionId] = useState<string>('')
  const [incomingData, setIncomingData] = useState<{
    callerName?: string
    callerNumber?: string
    reason?: string
    message?: string
    audioBase64?: string
  }>({})

  const [subtitles, setSubtitles] = useState<Subtitle[]>([])
  const [isRecording, setIsRecording] = useState(false)
  const [isProcessing, setIsProcessing] = useState(false)
  const [isSpeaking, setIsSpeaking] = useState(false)
  const [textInput, setTextInput] = useState('')
  const [micError, setMicError] = useState<string | null>(null)
  const [wsConnected, setWsConnected] = useState(false)
  const [callDuration, setCallDuration] = useState(0)

  // Refs for avoiding stale closures
  const isRecordingRef = useRef(false)
  const isProcessingRef = useRef(false)
  const isSpeakingRef = useRef(false)
  const callStateRef = useRef<CallState>('idle')
  const languageRef = useRef<Language>('hi')

  // Audio & media refs
  const audioContextRef = useRef<AudioContext | null>(null)
  const ringtoneOscillatorsRef = useRef<OscillatorNode[]>([])
  const mediaRecorderRef = useRef<MediaRecorder | null>(null)
  const audioChunksRef = useRef<Blob[]>([])
  const currentAudioElementRef = useRef<HTMLAudioElement | null>(null)
  const micStreamRef = useRef<MediaStream | null>(null)
  const silenceAnalyserRef = useRef<AnalyserNode | null>(null)
  const silenceTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null)
  const silenceRafRef = useRef<number | null>(null)
  const recordingStartTimeRef = useRef<number>(0)
  const wsRef = useRef<WebSocket | null>(null)
  const subtitlesEndRef = useRef<HTMLDivElement | null>(null)
  const callStartTimeRef = useRef<number | null>(null)
  const durationIntervalRef = useRef<ReturnType<typeof setInterval> | null>(null)
  const fillerTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null)

  // Keep refs in sync with state
  useEffect(() => { callStateRef.current = callState }, [callState])
  useEffect(() => { languageRef.current = language }, [language])
  useEffect(() => { isProcessingRef.current = isProcessing }, [isProcessing])
  useEffect(() => { isSpeakingRef.current = isSpeaking }, [isSpeaking])

  // Determine backend URLs
  const getBackendUrl = () => {
    if (typeof window === 'undefined') return 'http://localhost:8000'
    const host = window.location.hostname || 'localhost'
    return process.env.NEXT_PUBLIC_API_URL || process.env.NEXT_PUBLIC_BACKEND_URL || `http://${host}:8000`
  }

  const getWsUrl = () => {
    if (typeof window === 'undefined') return 'ws://localhost:8000/ws/dashboard'
    const host = window.location.hostname || 'localhost'
    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
    return process.env.NEXT_PUBLIC_WS_URL || `${protocol}//${host}:8000/ws/dashboard`
  }

  // Scroll subtitles to bottom
  useEffect(() => {
    subtitlesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [subtitles])

  // Call duration timer
  useEffect(() => {
    if (callState === 'connected') {
      callStartTimeRef.current = Date.now()
      setCallDuration(0)
      durationIntervalRef.current = setInterval(() => {
        if (callStartTimeRef.current) {
          setCallDuration(Math.floor((Date.now() - callStartTimeRef.current) / 1000))
        }
      }, 1000)
    } else {
      if (durationIntervalRef.current) {
        clearInterval(durationIntervalRef.current)
        durationIntervalRef.current = null
      }
      callStartTimeRef.current = null
      setCallDuration(0)
    }
    return () => {
      if (durationIntervalRef.current) {
        clearInterval(durationIntervalRef.current)
      }
    }
  }, [callState])

  const formatDuration = (secs: number) => {
    const m = Math.floor(secs / 60)
    const s = secs % 60
    return `${m}:${s.toString().padStart(2, '0')}`
  }

  // Filler speech when no agent response after 1.5s
  const scheduleFiller = useCallback(() => {
    if (fillerTimerRef.current) clearTimeout(fillerTimerRef.current)
    fillerTimerRef.current = setTimeout(() => {
      if (isProcessingRef.current) {
        const lang = languageRef.current
        const fillerText = lang === 'hi' ? 'एक पल रुकिए...' : lang === 'mr' ? 'एक मिनिट...' : 'Just a moment...'
        if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
          window.speechSynthesis.cancel()
          const utt = new SpeechSynthesisUtterance(fillerText)
          utt.lang = lang === 'hi' ? 'hi-IN' : lang === 'mr' ? 'mr-IN' : 'en-IN'
          window.speechSynthesis.speak(utt)
        }
      }
    }, 1500)
  }, [])

  // Silence detection cleanup
  const stopSilenceDetection = useCallback(() => {
    if (silenceRafRef.current !== null) {
      cancelAnimationFrame(silenceRafRef.current)
      silenceRafRef.current = null
    }
    if (silenceTimerRef.current !== null) {
      clearTimeout(silenceTimerRef.current)
      silenceTimerRef.current = null
    }
    silenceAnalyserRef.current = null
  }, [])

  // Browser speech synthesis fallback
  const fallbackBrowserSpeech = useCallback((text: string, lang: Language, onDone?: () => void) => {
    if (typeof window !== 'undefined' && 'speechSynthesis' in window && text) {
      window.speechSynthesis.cancel()
      const utterance = new SpeechSynthesisUtterance(text)
      utterance.lang = lang === 'hi' ? 'hi-IN' : lang === 'mr' ? 'mr-IN' : 'en-IN'
      utterance.onstart = () => {
        setIsSpeaking(true)
        isSpeakingRef.current = true
      }
      utterance.onend = () => {
        setIsSpeaking(false)
        isSpeakingRef.current = false
        onDone?.()
      }
      utterance.onerror = () => {
        setIsSpeaking(false)
        isSpeakingRef.current = false
        onDone?.()
      }
      window.speechSynthesis.speak(utterance)
    } else {
      setIsSpeaking(false)
      isSpeakingRef.current = false
      onDone?.()
    }
  }, [])

  // Forward declaration for startRecording (used in playSpeech callback)
  const startRecordingRef = useRef<() => Promise<void>>()

  // Play audio bytes (WAV/MP3 base64) with fallback to browser SpeechSynthesis
  // After audio ends, auto-start recording if connected and not processing
  const playSpeech = useCallback((base64Audio: string, fallbackText: string, lang: Language) => {
    // Cancel any existing audio / barge-in guard handled via onended
    if (currentAudioElementRef.current) {
      currentAudioElementRef.current.pause()
      currentAudioElementRef.current = null
    }

    const onSpeechDone = () => {
      setIsSpeaking(false)
      isSpeakingRef.current = false
      // Auto-open mic after agent finishes speaking
      if (callStateRef.current === 'connected' && !isProcessingRef.current && !isRecordingRef.current) {
        startRecordingRef.current?.()
      }
    }

    if (base64Audio) {
      try {
        const audio = new Audio(`data:audio/wav;base64,${base64Audio}`)
        currentAudioElementRef.current = audio
        setIsSpeaking(true)
        isSpeakingRef.current = true
        audio.onended = onSpeechDone
        audio.onerror = () => {
          fallbackBrowserSpeech(fallbackText, lang, onSpeechDone)
        }
        audio.play().catch(() => {
          fallbackBrowserSpeech(fallbackText, lang, onSpeechDone)
        })
        return
      } catch {
        fallbackBrowserSpeech(fallbackText, lang, onSpeechDone)
      }
    } else {
      fallbackBrowserSpeech(fallbackText, lang, onSpeechDone)
    }
  }, [fallbackBrowserSpeech])

  // Ringtone synthesizer using Web Audio API
  const startRingtone = useCallback(() => {
    try {
      const ctx = audioContextRef.current || new (window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext)()
      audioContextRef.current = ctx
      if (ctx.state === 'suspended') ctx.resume()

      const osc1 = ctx.createOscillator()
      const osc2 = ctx.createOscillator()
      const gainNode = ctx.createGain()

      osc1.type = 'sine'
      osc2.type = 'sine'
      osc1.frequency.setValueAtTime(400, ctx.currentTime)
      osc2.frequency.setValueAtTime(450, ctx.currentTime)

      const now = ctx.currentTime
      gainNode.gain.setValueAtTime(0, now)
      for (let i = 0; i < 6; i++) {
        const ringStart = now + i * 5
        gainNode.gain.setValueAtTime(0.3, ringStart)
        gainNode.gain.setValueAtTime(0.3, ringStart + 2)
        gainNode.gain.setValueAtTime(0, ringStart + 2.05)
      }

      osc1.connect(gainNode)
      osc2.connect(gainNode)
      gainNode.connect(ctx.destination)
      osc1.start()
      osc2.start()
      ringtoneOscillatorsRef.current = [osc1, osc2]

      if ('vibrate' in navigator) {
        navigator.vibrate([1000, 1000, 1000, 1000, 1000])
      }
    } catch (e) {
      console.warn('Web Audio ringtone failed:', e)
    }
  }, [])

  const stopRingtone = useCallback(() => {
    ringtoneOscillatorsRef.current.forEach((osc) => {
      try { osc.stop(); osc.disconnect() } catch { /* ignore */ }
    })
    ringtoneOscillatorsRef.current = []
    if ('vibrate' in navigator) navigator.vibrate(0)
  }, [])

  // WebSocket setup for incoming calls & alerts
  useEffect(() => {
    let ws: WebSocket | null = null
    try {
      ws = new WebSocket(getWsUrl())
      wsRef.current = ws

      ws.onopen = () => setWsConnected(true)

      ws.onmessage = (event) => {
        try {
          const data = JSON.parse(event.data)
          if (data.event === 'incoming_call') {
            const payload = data.data || {}
            setIncomingData({
              callerName: payload.caller_name || 'Kisan Voice Agent',
              callerNumber: payload.caller_number || '1800-KISAN-HELP',
              reason: payload.reason,
              message: payload.message,
              audioBase64: payload.audio_base64,
            })
            setCallState('ringing')
            startRingtone()
          } else if (data.event === 'demo_reset') {
            setCallState('idle')
            setSubtitles([])
            setSessionId('')
            stopRingtone()
          }
        } catch (e) {
          console.error('Error parsing WS message:', e)
        }
      }

      ws.onclose = () => setWsConnected(false)
      ws.onerror = () => setWsConnected(false)
    } catch {
      setWsConnected(false)
    }

    return () => { if (ws) ws.close() }
  }, [startRingtone, stopRingtone])

  // Audio Recording
  const startRecording = useCallback(async () => {
    // Guard: prevent double-fire
    if (isRecordingRef.current) return
    setMicError(null)
    try {
      if (typeof window !== 'undefined' && !window.isSecureContext && window.location.hostname !== 'localhost' && window.location.hostname !== '127.0.0.1') {
        setMicError("🔒 Mobile browsers require HTTPS for microphone access. Run 'scripts\\start_tunnel.bat' or tap the quick chips below.")
        return
      }
      if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
        setMicError("🔒 Microphone API unavailable over insecure HTTP. Open via HTTPS tunnel (scripts\\start_tunnel.bat) or use quick chips below.")
        return
      }

      const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      micStreamRef.current = stream
      audioChunksRef.current = []
      recordingStartTimeRef.current = Date.now()

      // Pick supported mime type
      let mimeType = 'audio/webm'
      if (!MediaRecorder.isTypeSupported('audio/webm')) {
        if (MediaRecorder.isTypeSupported('audio/mp4')) mimeType = 'audio/mp4'
        else if (MediaRecorder.isTypeSupported('audio/aac')) mimeType = 'audio/aac'
        else mimeType = ''
      }

      const recorder = mimeType ? new MediaRecorder(stream, { mimeType }) : new MediaRecorder(stream)
      mediaRecorderRef.current = recorder

      recorder.ondataavailable = (event) => {
        if (event.data.size > 0) audioChunksRef.current.push(event.data)
      }

      recorder.onstop = async () => {
        const finalMimeType = recorder.mimeType || 'audio/webm'
        const audioBlob = new Blob(audioChunksRef.current, { type: finalMimeType })
        stream.getTracks().forEach((track) => track.stop())
        micStreamRef.current = null
        stopSilenceDetection()
        const duration = Date.now() - recordingStartTimeRef.current
        // Ignore very short clips under 500ms
        if (duration >= 500 && audioBlob.size > 0) {
          await sendAudioTurn(audioBlob, finalMimeType)
        }
      }

      recorder.start()
      isRecordingRef.current = true
      setIsRecording(true)

      // Set up silence detection with AnalyserNode
      try {
        const ctx = audioContextRef.current || new (window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext)()
        audioContextRef.current = ctx
        if (ctx.state === 'suspended') await ctx.resume()

        const source = ctx.createMediaStreamSource(stream)
        const analyser = ctx.createAnalyser()
        analyser.fftSize = 512
        analyser.smoothingTimeConstant = 0.3
        source.connect(analyser)
        silenceAnalyserRef.current = analyser

        const dataArray = new Float32Array(analyser.fftSize)
        let silenceStart: number | null = null
        const SILENCE_THRESHOLD = 0.015
        const SILENCE_DURATION_MS = 1200

        const checkSilence = () => {
          if (!isRecordingRef.current) return
          analyser.getFloatTimeDomainData(dataArray)
          let sum = 0
          for (let i = 0; i < dataArray.length; i++) {
            sum += dataArray[i] * dataArray[i]
          }
          const rms = Math.sqrt(sum / dataArray.length)

          const elapsed = Date.now() - recordingStartTimeRef.current

          // Barge-in: if user speaks while agent audio is playing, stop agent
          if (rms > SILENCE_THRESHOLD && isSpeakingRef.current) {
            if (currentAudioElementRef.current) {
              currentAudioElementRef.current.pause()
              currentAudioElementRef.current = null
            }
            if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
              window.speechSynthesis.cancel()
            }
            setIsSpeaking(false)
            isSpeakingRef.current = false
          }

          if (rms < SILENCE_THRESHOLD) {
            if (silenceStart === null) silenceStart = Date.now()
            const silenceElapsed = Date.now() - silenceStart
            if (silenceElapsed >= SILENCE_DURATION_MS && elapsed >= 500) {
              // Silence detected — auto-stop
              stopRecordingInternal()
              return
            }
          } else {
            silenceStart = null
          }

          silenceRafRef.current = requestAnimationFrame(checkSilence)
        }

        silenceRafRef.current = requestAnimationFrame(checkSilence)
      } catch (e) {
        console.warn('Silence detection setup failed:', e)
      }

    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : String(err)
      console.warn('Microphone access denied:', msg)
      if (msg.includes('Permission denied') || msg.includes('NotAllowedError')) {
        setMicError('Microphone blocked by browser. Allow mic permission in browser site settings, or use quick chips below.')
      } else {
        setMicError("🔒 Mobile browsers require HTTPS for microphone access. Run 'scripts\\start_tunnel.bat' or use quick chips below.")
      }
    }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [stopSilenceDetection])

  // Keep startRecordingRef in sync
  useEffect(() => {
    startRecordingRef.current = startRecording
  }, [startRecording])

  const stopRecordingInternal = () => {
    if (!isRecordingRef.current) return
    if (mediaRecorderRef.current && mediaRecorderRef.current.state !== 'inactive') {
      mediaRecorderRef.current.stop()
    }
    isRecordingRef.current = false
    setIsRecording(false)
    stopSilenceDetection()
  }

  const stopRecording = useCallback(() => {
    stopRecordingInternal()
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [stopSilenceDetection])

  // Single toggle handler — only on onClick
  const toggleRecording = useCallback(() => {
    if (isRecordingRef.current) {
      stopRecordingInternal()
    } else {
      startRecording()
    }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [startRecording])

  // Send recorded audio to backend
  const sendAudioTurn = useCallback(async (blob: Blob, mimeType: string) => {
    setIsProcessing(true)
    isProcessingRef.current = true
    scheduleFiller()
    try {
      const ext = mimeType.split('/')[1]?.split(';')[0] || 'webm'
      const filename = `turn.${ext}`
      const formData = new FormData()
      formData.append('session_id', sessionId || 'demo')
      formData.append('language', languageRef.current)
      formData.append('file', blob, filename)

      const res = await fetch(`${getBackendUrl()}/api/call/turn/audio`, {
        method: 'POST',
        body: formData,
      })
      const data = await res.json()

      if (fillerTimerRef.current) {
        clearTimeout(fillerTimerRef.current)
        fillerTimerRef.current = null
      }

      setIsProcessing(false)
      isProcessingRef.current = false

      if (data.transcribed_farmer_text) {
        setSubtitles((prev) => [
          ...prev,
          {
            speaker: 'farmer',
            text: data.transcribed_farmer_text,
            time: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
          },
        ])
      }

      if (data.text) {
        setSubtitles((prev) => [
          ...prev,
          {
            speaker: 'agent',
            text: data.text,
            english: data.english_subtitle,
            time: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
          },
        ])
        playSpeech(data.audio_base64, data.text, languageRef.current)
      }
    } catch (err) {
      console.error('Audio turn error:', err)
      if (fillerTimerRef.current) {
        clearTimeout(fillerTimerRef.current)
        fillerTimerRef.current = null
      }
      setIsProcessing(false)
      isProcessingRef.current = false
    }
  }, [sessionId, scheduleFiller, playSpeech])

  // Send quick chip reply
  const sendQuickReply = useCallback(async (text: string) => {
    if (isProcessingRef.current) return
    setSubtitles((prev) => [
      ...prev,
      {
        speaker: 'farmer',
        text,
        time: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
      },
    ])

    setIsProcessing(true)
    isProcessingRef.current = true
    scheduleFiller()
    try {
      const res = await fetch(`${getBackendUrl()}/api/call/turn`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          session_id: sessionId || 'demo',
          text,
          language: languageRef.current,
        }),
      })
      const data = await res.json()
      if (fillerTimerRef.current) { clearTimeout(fillerTimerRef.current); fillerTimerRef.current = null }
      setIsProcessing(false)
      isProcessingRef.current = false

      if (data.text) {
        setSubtitles((prev) => [
          ...prev,
          {
            speaker: 'agent',
            text: data.text,
            english: data.english_subtitle,
            time: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
          },
        ])
        playSpeech(data.audio_base64, data.text, languageRef.current)
      }
    } catch (err) {
      console.error('Turn error:', err)
      if (fillerTimerRef.current) { clearTimeout(fillerTimerRef.current); fillerTimerRef.current = null }
      setIsProcessing(false)
      isProcessingRef.current = false
    }
  }, [sessionId, scheduleFiller, playSpeech])

  // Send text input turn
  const handleSendText = useCallback(async () => {
    if (!textInput.trim()) return
    const text = textInput.trim()
    setTextInput('')

    setSubtitles((prev) => [
      ...prev,
      {
        speaker: 'farmer',
        text,
        time: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
      },
    ])

    setIsProcessing(true)
    isProcessingRef.current = true
    scheduleFiller()
    try {
      const res = await fetch(`${getBackendUrl()}/api/call/turn`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          session_id: sessionId || 'demo',
          text,
          language: languageRef.current,
        }),
      })
      const data = await res.json()
      if (fillerTimerRef.current) { clearTimeout(fillerTimerRef.current); fillerTimerRef.current = null }
      setIsProcessing(false)
      isProcessingRef.current = false

      if (data.text) {
        setSubtitles((prev) => [
          ...prev,
          {
            speaker: 'agent',
            text: data.text,
            english: data.english_subtitle,
            time: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
          },
        ])
        playSpeech(data.audio_base64, data.text, languageRef.current)
      }
    } catch (err) {
      console.error('Turn error:', err)
      if (fillerTimerRef.current) { clearTimeout(fillerTimerRef.current); fillerTimerRef.current = null }
      setIsProcessing(false)
      isProcessingRef.current = false
    }
  }, [textInput, sessionId, scheduleFiller, playSpeech])

  // Step 1: User gestures Join Demo -> unlocks audio context
  const handleJoinDemo = async () => {
    try {
      const ctx = new (window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext)()
      await ctx.resume()
      audioContextRef.current = ctx
    } catch (e) {
      console.warn('AudioContext unlock:', e)
    }
    setCallState('language_select')
  }

  // Step 2: Language selected -> Join session & start call
  const handleSelectLanguage = async (selectedLang: Language) => {
    setLanguage(selectedLang)
    languageRef.current = selectedLang
    setIsProcessing(true)
    isProcessingRef.current = true

    try {
      const res = await fetch(`${getBackendUrl()}/api/call/session/join`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ language: selectedLang }),
      })
      const data = await res.json()
      setSessionId(data.session_id)

      const greeting = data.greeting || {}
      setCallState('connected')
      callStateRef.current = 'connected'
      setIsProcessing(false)
      isProcessingRef.current = false

      if (greeting.text) {
        setSubtitles([
          {
            speaker: 'agent',
            text: greeting.text,
            english: selectedLang === 'hi' ? 'Hello! I am Kisan Voice. Do you give consent to share crop details?' : greeting.text,
            time: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
          },
        ])
        playSpeech(greeting.audio_base64, greeting.text, selectedLang)
      }
    } catch (err) {
      console.error('Join failed:', err)
      setIsProcessing(false)
      isProcessingRef.current = false
      setCallState('connected')
      callStateRef.current = 'connected'
    }
  }

  // Answer incoming ring
  const handleAnswerCall = () => {
    stopRingtone()
    setCallState('connected')
    callStateRef.current = 'connected'

    if (incomingData.message) {
      setSubtitles((prev) => [
        ...prev,
        {
          speaker: 'agent',
          text: incomingData.message || '',
          english: incomingData.message || '',
          time: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
        },
      ])
      if (incomingData.audioBase64) {
        playSpeech(incomingData.audioBase64, incomingData.message, language)
      } else {
        fallbackBrowserSpeech(incomingData.message, language, () => {
          if (callStateRef.current === 'connected' && !isProcessingRef.current && !isRecordingRef.current) {
            startRecordingRef.current?.()
          }
        })
      }
    }
  }

  // Decline call
  const handleDeclineCall = () => {
    stopRingtone()
    setCallState('waiting')
    callStateRef.current = 'waiting'
  }

  // End active call
  const handleEndCall = () => {
    if (currentAudioElementRef.current) {
      currentAudioElementRef.current.pause()
      currentAudioElementRef.current = null
    }
    if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
      window.speechSynthesis.cancel()
    }
    stopRecordingInternal()
    setCallState('waiting')
    callStateRef.current = 'waiting'
  }

  // Mic status label & icon helpers
  const getMicStatusText = () => {
    if (isRecording) return '🎤 Listening...'
    if (isProcessing) return '⏳ Thinking...'
    if (isSpeaking) return '🔊 Speaking...'
    return 'Tap to Talk'
  }

  const isAnimatingWave = isRecording || isSpeaking

  return (
    <main className="min-h-screen bg-slate-950 text-slate-100 flex flex-col justify-between max-w-md mx-auto relative shadow-2xl overflow-hidden font-sans">
      {/* ── Status Bar ── */}
      <div className="flex items-center justify-between px-5 py-3 border-b border-slate-800 bg-slate-900/80 backdrop-blur text-xs">
        <div className="flex items-center space-x-2">
          <span className="w-2.5 h-2.5 rounded-full bg-emerald-500 animate-pulse" />
          <span className="font-semibold text-emerald-400">Kisan Voice Live</span>
        </div>
        <div className="flex items-center space-x-2 text-slate-400">
          {callState === 'connected' && (
            <span className="font-mono text-emerald-300 text-[11px]">{formatDuration(callDuration)}</span>
          )}
          <span className="bg-slate-800 px-2 py-0.5 rounded text-[10px] uppercase font-mono">
            {language}
          </span>
          <span className={`w-2 h-2 rounded-full ${wsConnected ? 'bg-emerald-400' : 'bg-amber-400'}`} />
        </div>
      </div>

      {/* ── SCREEN 1: Tap to Join ── */}
      {callState === 'idle' && (
        <div className="flex-1 flex flex-col items-center justify-center p-6 text-center space-y-6">
          <div className="w-20 h-20 bg-emerald-500/20 rounded-full flex items-center justify-center border-2 border-emerald-500/40 animate-pulse">
            <svg className="w-10 h-10 text-emerald-400" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M3 5a2 2 0 012-2h3.28a1 1 0 01.948.684l1.498 4.493a1 1 0 01-.502 1.21l-2.257 1.13a11.042 11.042 0 005.516 5.516l1.13-2.257a1 1 0 011.21-.502l4.493 1.498a1 1 0 01.684.949V19a2 2 0 01-2 2h-1C9.716 21 3 14.284 3 6V5z" />
            </svg>
          </div>
          <div>
            <h1 className="text-2xl font-bold tracking-tight text-white mb-2">Join Farmer Voice Demo</h1>
            <p className="text-slate-400 text-sm max-w-xs leading-relaxed">
              Experience the zero-barrier voice agent for Indian agriculture. Tap below to enable audio.
            </p>
          </div>
          <button
            onClick={handleJoinDemo}
            className="w-full max-w-xs py-4 px-6 bg-emerald-600 hover:bg-emerald-500 active:scale-95 transition-all text-white font-semibold rounded-2xl shadow-lg shadow-emerald-900/50 flex items-center justify-center space-x-2 text-base"
          >
            <span>Join Demo</span>
            <svg className="w-5 h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M14 5l7 7m0 0l-7 7m7-7H3" />
            </svg>
          </button>
        </div>
      )}

      {/* ── SCREEN 2: Language Selection ── */}
      {callState === 'language_select' && (
        <div className="flex-1 flex flex-col justify-center p-6 space-y-6">
          <div className="text-center space-y-2">
            <h2 className="text-xl font-bold text-white">अपनी भाषा चुनें</h2>
            <p className="text-sm text-slate-400">Choose your preferred language</p>
          </div>
          <div className="space-y-3 max-w-xs mx-auto w-full">
            <button
              onClick={() => handleSelectLanguage('hi')}
              className="w-full py-4 px-5 bg-slate-900 hover:bg-emerald-900/40 border-2 border-slate-700 hover:border-emerald-500 rounded-2xl text-left transition flex items-center justify-between group"
            >
              <div>
                <div className="text-lg font-bold text-white group-hover:text-emerald-400">हिन्दी (Hindi)</div>
                <div className="text-xs text-slate-400">लासलगांव, प्याज व गेहूं</div>
              </div>
              <span className="text-xl">🇮🇳</span>
            </button>
            <button
              onClick={() => handleSelectLanguage('mr')}
              className="w-full py-4 px-5 bg-slate-900 hover:bg-emerald-900/40 border-2 border-slate-700 hover:border-emerald-500 rounded-2xl text-left transition flex items-center justify-between group"
            >
              <div>
                <div className="text-lg font-bold text-white group-hover:text-emerald-400">मराठी (Marathi)</div>
                <div className="text-xs text-slate-400">नाशिक, पुणे, हुबळी</div>
              </div>
              <span className="text-xl">🌾</span>
            </button>
            <button
              onClick={() => handleSelectLanguage('en')}
              className="w-full py-4 px-5 bg-slate-900 hover:bg-emerald-900/40 border-2 border-slate-700 hover:border-emerald-500 rounded-2xl text-left transition flex items-center justify-between group"
            >
              <div>
                <div className="text-lg font-bold text-white group-hover:text-emerald-400">English</div>
                <div className="text-xs text-slate-400">Pan-India Mandis</div>
              </div>
              <span className="text-xl">🌐</span>
            </button>
          </div>
        </div>
      )}

      {/* ── SCREEN 3: Waiting for Call ── */}
      {callState === 'waiting' && (
        <div className="flex-1 flex flex-col items-center justify-center p-6 text-center space-y-6">
          <div className="w-16 h-16 rounded-full bg-slate-800 flex items-center justify-center text-slate-400">
            <svg className="w-8 h-8 animate-spin text-emerald-400" fill="none" viewBox="0 0 24 24">
              <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
              <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v8z" />
            </svg>
          </div>
          <div className="space-y-2">
            <h2 className="text-xl font-bold text-white">Waiting for Call...</h2>
            <p className="text-xs text-slate-400 max-w-xs">
              Give a simulated missed call or trigger a price alert from the presenter dashboard.
            </p>
          </div>
          <button
            onClick={() => handleSelectLanguage(language)}
            className="text-xs text-emerald-400 underline hover:text-emerald-300"
          >
            Or start speaking directly
          </button>
        </div>
      )}

      {/* ── SCREEN 4: Incoming Ringing Overlay ── */}
      {callState === 'ringing' && (
        <div className="absolute inset-0 bg-slate-950/95 z-50 flex flex-col items-center justify-between p-8 backdrop-blur-md animate-fade-in">
          <div className="text-center pt-10 space-y-3">
            <span className="px-3 py-1 bg-emerald-500/20 text-emerald-400 text-xs rounded-full border border-emerald-500/40 animate-pulse font-medium">
              Incoming Call
            </span>
            <h2 className="text-3xl font-bold text-white">{incomingData.callerName || 'Kisan Voice Agent'}</h2>
            <p className="text-slate-400 text-sm">{incomingData.callerNumber || '1800-KISAN-HELP'}</p>
            {incomingData.reason && (
              <p className="text-amber-400 text-xs font-medium uppercase tracking-wider mt-2">
                Trigger: {incomingData.reason.replace('_', ' ')}
              </p>
            )}
          </div>

          <div className="w-24 h-24 rounded-full bg-emerald-500/20 flex items-center justify-center border-2 border-emerald-400 animate-ping my-auto">
            <svg className="w-10 h-10 text-emerald-400" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M3 5a2 2 0 012-2h3.28a1 1 0 01.948.684l1.498 4.493a1 1 0 01-.502 1.21l-2.257 1.13a11.042 11.042 0 005.516 5.516l1.13-2.257a1 1 0 011.21-.502l4.493 1.498a1 1 0 01.684.949V19a2 2 0 01-2 2h-1C9.716 21 3 14.284 3 6V5z" />
            </svg>
          </div>

          <div className="w-full flex items-center justify-around pb-10">
            <button
              onClick={handleDeclineCall}
              className="w-16 h-16 bg-rose-600 hover:bg-rose-500 text-white rounded-full flex items-center justify-center shadow-lg shadow-rose-900/50 active:scale-90 transition"
              aria-label="Decline Call"
            >
              <svg className="w-8 h-8" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
              </svg>
            </button>
            <button
              onClick={handleAnswerCall}
              className="w-20 h-20 bg-emerald-500 hover:bg-emerald-400 text-white rounded-full flex items-center justify-center shadow-xl shadow-emerald-900/60 active:scale-95 transition"
              aria-label="Answer Call"
            >
              <svg className="w-10 h-10" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M3 5a2 2 0 012-2h3.28a1 1 0 01.948.684l1.498 4.493a1 1 0 01-.502 1.21l-2.257 1.13a11.042 11.042 0 005.516 5.516l1.13-2.257a1 1 0 011.21-.502l4.493 1.498a1 1 0 01.684.949V19a2 2 0 01-2 2h-1C9.716 21 3 14.284 3 6V5z" />
              </svg>
            </button>
          </div>
        </div>
      )}

      {/* ── SCREEN 5: Active Call & Subtitles ── */}
      {callState === 'connected' && (
        <div className="flex-1 flex flex-col justify-between p-4 overflow-hidden">
          {/* Subtitles stream */}
          <div className="flex-1 overflow-y-auto space-y-3 pr-1 py-2">
            {subtitles.length === 0 && (
              <div className="h-full flex items-center justify-center text-slate-500 text-xs italic">
                Call connected. Speak by tapping the microphone button below.
              </div>
            )}
            {subtitles.map((sub, idx) => (
              <div
                key={idx}
                className={`flex flex-col ${sub.speaker === 'farmer' ? 'items-end' : 'items-start'}`}
              >
                <div
                  className={`max-w-[85%] rounded-2xl px-4 py-2.5 text-sm ${
                    sub.speaker === 'farmer'
                      ? 'bg-emerald-700 text-white rounded-br-none'
                      : 'bg-slate-900 border border-slate-800 text-slate-200 rounded-bl-none shadow'
                  }`}
                >
                  <p className="font-medium leading-relaxed">{sub.text}</p>
                  {sub.english && sub.english !== sub.text && (
                    <p className="text-[11px] text-slate-400 mt-1 border-t border-slate-700/60 pt-1 italic">
                      {sub.english}
                    </p>
                  )}
                </div>
                <span className="text-[9px] text-slate-500 mt-0.5 px-1">{sub.time}</span>
              </div>
            ))}
            <div ref={subtitlesEndRef} />
          </div>

          {/* Scope hint pill */}
          <div className="my-2 bg-slate-900/90 border border-slate-800/80 rounded-xl px-3 py-1.5 text-[11px] text-slate-400 flex items-center justify-between">
            <span>💡 <b>Demo supports:</b> Onion, Wheat in Lasalgaon, Hubballi</span>
          </div>

          {/* Mic warning banner if blocked */}
          {micError && (
            <div className="mb-2 bg-rose-950/80 border border-rose-800 rounded-xl p-2.5 text-xs text-rose-300">
              {micError}
            </div>
          )}

          {/* Controls */}
          <div className="pt-2 border-t border-slate-800/80 space-y-3">
            <div className="flex items-center justify-center space-x-6">
              <button
                onClick={handleEndCall}
                className="w-12 h-12 rounded-full bg-rose-600/90 hover:bg-rose-500 text-white flex items-center justify-center shadow-lg active:scale-95 transition"
                title="End Call"
              >
                <svg className="w-5 h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
                </svg>
              </button>

              {/* Central Mic Button — single onClick only */}
              <div className="flex flex-col items-center space-y-1">
                {/* Animated waveform bars */}
                {isAnimatingWave && (
                  <div className="flex items-end space-x-0.5 h-5 mb-1">
                    {[0, 1, 2].map((i) => (
                      <span
                        key={i}
                        className={`w-1.5 rounded-full ${isRecording ? 'bg-rose-400' : 'bg-amber-400'}`}
                        style={{
                          height: '100%',
                          animation: `wavebar 0.7s ease-in-out ${i * 0.15}s infinite alternate`,
                        }}
                      />
                    ))}
                  </div>
                )}
                <button
                  onClick={toggleRecording}
                  disabled={isProcessing}
                  className={`w-20 h-20 rounded-full flex flex-col items-center justify-center transition-all shadow-xl active:scale-95 select-none ${
                    isRecording
                      ? 'bg-rose-600 ring-8 ring-rose-500/30 scale-105 animate-pulse'
                      : isProcessing
                      ? 'bg-slate-700 opacity-60 cursor-not-allowed'
                      : isSpeaking
                      ? 'bg-amber-600 ring-4 ring-amber-500/30'
                      : 'bg-emerald-600 hover:bg-emerald-500 shadow-emerald-900/50'
                  }`}
                >
                  <svg className="w-8 h-8 text-white" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 11a7 7 0 01-7 7m0 0a7 7 0 01-7-7m7 7v4m0 0H8m4 0h4m-4-8a3 3 0 00-3-3V5a3 3 0 116 0v6a3 3 0 01-3 3z" />
                  </svg>
                </button>
                <span className="text-[11px] text-slate-300 font-medium mt-1">{getMicStatusText()}</span>
              </div>

              <div className="w-12 h-12 flex items-center justify-center">
                {isProcessing && (
                  <svg className="w-6 h-6 animate-spin text-emerald-400" fill="none" viewBox="0 0 24 24">
                    <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                    <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v8z" />
                  </svg>
                )}
              </div>
            </div>

            {/* Quick Reply Chips */}
            <div className="flex items-center gap-1.5 overflow-x-auto pb-1 no-scrollbar text-[11px]">
              {(language === 'hi'
                ? ['हाँ, सहमत हूँ', 'मेरा नाम राहुल है', 'लासलगांव', '15 क्विंटल प्याज भाव', 'पीएम किसान योजना']
                : language === 'mr'
                ? ['होय, सहमत आहे', 'माझे नाव राहुल आहे', 'लासलगाव', '15 क्विंटल कांदा भाव', 'पीएम किसान योजना']
                : ['Yes, I agree', 'My name is Rahul', 'Lasalgaon', '15 quintal onion price', 'PM Kisan scheme']
              ).map((chip) => (
                <button
                  key={chip}
                  onClick={() => sendQuickReply(chip)}
                  disabled={isProcessing}
                  className="whitespace-nowrap px-2.5 py-1 bg-slate-900 hover:bg-emerald-950 border border-slate-700 hover:border-emerald-500 rounded-lg text-slate-300 hover:text-emerald-300 transition text-[11px] shrink-0 active:scale-95"
                >
                  {chip}
                </button>
              ))}
            </div>

            {/* Fallback Text Input */}
            <div className="flex items-center space-x-2">
              <input
                type="text"
                value={textInput}
                onChange={(e) => setTextInput(e.target.value)}
                onKeyDown={(e) => e.key === 'Enter' && handleSendText()}
                placeholder="Or type here (e.g. हाँ / 15 quintal onion)..."
                className="flex-1 bg-slate-900 border border-slate-700 rounded-xl px-3.5 py-2 text-xs text-white placeholder-slate-500 focus:outline-none focus:border-emerald-500"
              />
              <button
                onClick={handleSendText}
                disabled={!textInput.trim() || isProcessing}
                className="bg-emerald-600 hover:bg-emerald-500 disabled:opacity-40 text-white rounded-xl px-3 py-2 text-xs font-semibold"
              >
                Send
              </button>
            </div>
          </div>
        </div>
      )}

      {/* ── Footer ── */}
      <footer className="text-center py-2 border-t border-slate-900 bg-slate-950 text-[10px] text-slate-500">
        Demo Mode (Browser Voice Call) • No Aadhaar or phone numbers stored
      </footer>

      {/* Waveform bar animation keyframes */}
      <style>{`
        @keyframes wavebar {
          0%   { transform: scaleY(0.3); }
          100% { transform: scaleY(1); }
        }
      `}</style>
    </main>
  )
}
