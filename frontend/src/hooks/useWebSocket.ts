/**
 * useWebSocket — connects to ws://localhost:8000/ws/stream
 *
 * Protocol:
 *   Text  message → JSON payload  {entities, stats, timestamp}
 *   Binary message → JPEG frame bytes
 *
 * No React re-renders per frame.  Only stats & entities updates hit Zustand
 * (which triggers HUD re-render).  The raw JPEG is stored in a ref used by
 * VideoStream's requestAnimationFrame loop.
 */
import { useEffect, useRef, useCallback } from 'react'
import { useStore } from '../store'

const WS_URL = `ws://${window.location.hostname}:8000/ws/stream`
const RECONNECT_BASE_MS = 1000
const RECONNECT_MAX_MS  = 10000

export function useWebSocket() {
  const wsRef          = useRef<WebSocket | null>(null)
  const reconnectDelay = useRef(RECONNECT_BASE_MS)
  const reconnectTimer = useRef<ReturnType<typeof setTimeout> | null>(null)

  // Expose the latest ImageBitmap to callers (VideoStream reads this via ref)
  const latestBitmap = useRef<ImageBitmap | null>(null)

  const setWsConnected = useStore((s) => s.setWsConnected)
  const setEntities    = useStore((s) => s.setEntities)
  const setStats       = useStore((s) => s.setStats)

  const connect = useCallback(() => {
    if (wsRef.current?.readyState === WebSocket.OPEN) return

    const ws = new WebSocket(WS_URL)
    ws.binaryType = 'arraybuffer'
    wsRef.current = ws

    ws.onopen = () => {
      setWsConnected(true)
      reconnectDelay.current = RECONNECT_BASE_MS
      console.info('[WS] Connected to stream')
    }

    ws.onmessage = async (event) => {
      if (typeof event.data === 'string') {
        // JSON payload — entities + stats
        try {
          const payload = JSON.parse(event.data)
          if (payload.entities !== undefined) setEntities(payload.entities)
          if (payload.stats    !== undefined) setStats(payload.stats)
        } catch {
          // ignore malformed JSON
        }
      } else {
        // Binary — JPEG frame → decode to ImageBitmap (GPU-accelerated)
        try {
          const blob   = new Blob([event.data], { type: 'image/jpeg' })
          const bitmap = await createImageBitmap(blob)
          // Close the previous bitmap to free GPU memory
          latestBitmap.current?.close()
          latestBitmap.current = bitmap
        } catch {
          // ignore decode error
        }
      }
    }

    ws.onerror = (err) => {
      console.warn('[WS] Error:', err)
    }

    ws.onclose = () => {
      setWsConnected(false)
      console.info(`[WS] Disconnected — reconnecting in ${reconnectDelay.current}ms`)
      reconnectTimer.current = setTimeout(() => {
        reconnectDelay.current = Math.min(reconnectDelay.current * 2, RECONNECT_MAX_MS)
        connect()
      }, reconnectDelay.current)
    }
  }, [setWsConnected, setEntities, setStats])

  useEffect(() => {
    connect()
    return () => {
      if (reconnectTimer.current) clearTimeout(reconnectTimer.current)
      wsRef.current?.close()
    }
  }, [connect])

  return { latestBitmap }
}
