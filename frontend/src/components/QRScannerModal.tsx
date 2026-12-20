import React, { useEffect, useRef, useState } from 'react'
import { Html5Qrcode } from 'html5-qrcode'
import { Camera, CheckCircle2, QrCode, XCircle } from 'lucide-react'
import { api } from '@/services/api'

export const QRScannerPanel: React.FC<{
  onVerified?: (result: any) => void
  prefillPayload?: string
}> = ({ onVerified, prefillPayload = '' }) => {
  const [payloadText, setPayloadText] = useState(prefillPayload)
  const [notes, setNotes] = useState('')
  const [scanning, setScanning] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [result, setResult] = useState<any | null>(null)
  const [error, setError] = useState<string | null>(null)
  const scannerRef = useRef<Html5Qrcode | null>(null)

  useEffect(() => {
    if (prefillPayload) setPayloadText(prefillPayload)
  }, [prefillPayload])

  useEffect(() => {
    return () => {
      if (scannerRef.current) {
        scannerRef.current.stop().catch(() => {})
      }
    }
  }, [])

  const startCamera = async () => {
    setError(null)
    try {
      const qr = new Html5Qrcode('frostlink-qr-reader')
      scannerRef.current = qr
      setScanning(true)
      await qr.start(
        { facingMode: 'environment' },
        { fps: 10, qrbox: { width: 220, height: 220 } },
        (decodedText) => {
          setPayloadText(decodedText)
          qr.stop().then(() => setScanning(false)).catch(() => setScanning(false))
        },
        () => {},
      )
    } catch (err: any) {
      setScanning(false)
      setError(
        err?.message ||
          'Camera unavailable in this browser/session. Paste the QR verification payload below to verify.',
      )
    }
  }

  const stopCamera = async () => {
    if (scannerRef.current) {
      await scannerRef.current.stop().catch(() => {})
    }
    setScanning(false)
  }

  const handleVerify = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!payloadText.trim()) return
    setSubmitting(true)
    setError(null)
    setResult(null)
    try {
      const res = await api.verifyQR({ qr_payload: payloadText.trim(), notes: notes.trim() || undefined })
      setResult(res)
      if (onVerified) onVerified(res)
    } catch (err: any) {
      setError(err.message || 'QR verification failed.')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-slate-50 p-4 dark:border-slate-800 dark:bg-slate-800/50">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-[#0F172A] text-[#38BDF8]">
            <QrCode className="h-5 w-5" />
          </div>
          <div>
            <p className="text-sm font-semibold text-[#0F172A] dark:text-white">
              Camera QR Scanner & Replay-Protected Verification
            </p>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              Tokens are HMAC-signed, expire automatically, and can only be confirmed once.
            </p>
          </div>
        </div>
        {!scanning ? (
          <button
            type="button"
            onClick={startCamera}
            className="inline-flex items-center gap-2 rounded-xl bg-[#0F172A] px-3.5 py-2 text-xs font-semibold text-white hover:bg-slate-800 dark:bg-[#38BDF8] dark:text-[#0F172A]"
          >
            <Camera className="h-4 w-4" />
            Start Camera Scan
          </button>
        ) : (
          <button
            type="button"
            onClick={stopCamera}
            className="inline-flex items-center gap-2 rounded-xl bg-rose-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-rose-700"
          >
            Stop Camera
          </button>
        )}
      </div>

      <div
        id="frostlink-qr-reader"
        className={scanning ? 'overflow-hidden rounded-xl border border-slate-200 dark:border-slate-700' : 'hidden'}
      />

      <form onSubmit={handleVerify} className="space-y-3">
        <div>
          <label className="mb-1 block text-xs font-semibold text-slate-700 dark:text-slate-300">
            QR Verification Payload (auto-filled by camera or pasted from generated QR)
          </label>
          <textarea
            rows={3}
            value={payloadText}
            onChange={(e) => setPayloadText(e.target.value)}
            placeholder='{"token_id":"QRT-...","delivery_id":"DEL-...","step":"delivery","exp":...,"sig":"..."}'
            className="w-full rounded-xl border border-slate-200 bg-white px-3 py-2 font-mono text-xs text-slate-800 focus:border-[#38BDF8] focus:outline-none dark:border-slate-700 dark:bg-slate-950 dark:text-slate-200"
          />
        </div>
        <div>
          <label className="mb-1 block text-xs font-semibold text-slate-700 dark:text-slate-300">
            Handover / Receipt Note (optional)
          </label>
          <input
            type="text"
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            placeholder="e.g., Received 150 thermal blankets in good condition"
            className="w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm text-slate-800 focus:border-[#38BDF8] focus:outline-none dark:border-slate-700 dark:bg-slate-950 dark:text-slate-200"
          />
        </div>
        <button
          type="submit"
          disabled={submitting || !payloadText.trim()}
          className="inline-flex items-center gap-2 rounded-xl bg-[#14B8A6] px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-teal-600 disabled:opacity-50"
        >
          <CheckCircle2 className="h-4 w-4" />
          {submitting ? 'Verifying token...' : 'Verify QR & Confirm Step'}
        </button>
      </form>

      {error && (
        <div className="flex items-start gap-2 rounded-xl border border-rose-200 bg-rose-50 p-3 text-xs text-rose-800 dark:border-rose-900 dark:bg-rose-950/60 dark:text-rose-200">
          <XCircle className="mt-0.5 h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {result && (
        <div className="flex items-start gap-2 rounded-xl border border-teal-200 bg-teal-50 p-3 text-xs text-teal-900 dark:border-teal-900 dark:bg-teal-950/60 dark:text-teal-200">
          <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-teal-600" />
          <div>
            <p className="font-semibold">{result.message}</p>
            <p className="mt-0.5 opacity-80">
              Delivery {result.delivery_id} · Step: {result.step_type} · Status: {result.new_delivery_status}
            </p>
          </div>
        </div>
      )}
    </div>
  )
}
