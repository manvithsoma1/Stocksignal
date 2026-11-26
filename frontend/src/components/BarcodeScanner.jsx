import React, { useState, useEffect, useRef, useCallback } from 'react';
import { Barcode, Volume2, VolumeX, Eye, CheckCircle2, AlertCircle, RefreshCw } from 'lucide-react';

/**
 * Reusable Simulated & Hardware Barcode Scanner Engine.
 * 
 * Compatible with:
 * 1. Physical USB/Bluetooth HID Barcode Scanners (keyboard wedge emulation).
 * 2. Manual barcode keyboard entry.
 * 3. Future POS Billing, Goods Receiving (GRN), and Stock Count workflows.
 */
export default function BarcodeScanner({
  apiBase,
  organizationId,
  storeId = null,
  onScanSuccess = () => {},
  onScanError = () => {},
  disabled = false,
  autoFocus = true,
  showFeedbackControls = true,
  placeholder = "Scan barcode with USB scanner or type & press Enter...",
  label = "Barcode Scanner Input"
}) {
  const [inputValue, setInputValue] = useState('');
  const [isProcessing, setIsProcessing] = useState(false);
  const [audioFeedback, setAudioFeedback] = useState(true);
  const [visualFeedback, setVisualFeedback] = useState(true);
  const [lastScanStatus, setLastScanStatus] = useState(null); // { type: 'success' | 'error', message: string, timestamp: number }

  const inputRef = useRef(null);
  const processingRef = useRef(false);
  const scanQueueRef = useRef([]);
  const audioContextRef = useRef(null);

  // Initialize or resume Web Audio API for sound feedback
  const playSound = useCallback((type) => {
    if (!audioFeedback) return;
    try {
      if (!audioContextRef.current) {
        const AudioCtx = window.AudioContext || window.webkitAudioContext;
        if (AudioCtx) {
          audioContextRef.current = new AudioCtx();
        }
      }
      const ctx = audioContextRef.current;
      if (!ctx) return;

      if (ctx.state === 'suspended') {
        ctx.resume();
      }

      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.connect(gain);
      gain.connect(ctx.destination);

      const now = ctx.currentTime;
      if (type === 'success') {
        // High crisp retail POS chime (880Hz -> 1320Hz)
        osc.type = 'sine';
        osc.frequency.setValueAtTime(880, now);
        osc.frequency.exponentialRampToValueAtTime(1320, now + 0.08);
        gain.gain.setValueAtTime(0.15, now);
        gain.gain.exponentialRampToValueAtTime(0.01, now + 0.12);
        osc.start(now);
        osc.stop(now + 0.12);
      } else {
        // Low error buzz (220Hz)
        osc.type = 'sawtooth';
        osc.frequency.setValueAtTime(220, now);
        gain.gain.setValueAtTime(0.18, now);
        gain.gain.exponentialRampToValueAtTime(0.01, now + 0.22);
        osc.start(now);
        osc.stop(now + 0.22);
      }
    } catch {
      // Audio playback fails gracefully if browser restricts autoplay
    }
  }, [audioFeedback]);

  // Keep focus on scanner input when enabled
  const refocus = useCallback(() => {
    if (!disabled && autoFocus && inputRef.current) {
      inputRef.current.focus();
    }
  }, [disabled, autoFocus]);

  useEffect(() => {
    refocus();
  }, [refocus, disabled]);

  // Core scan resolution worker: pulls from queue sequentially
  const processNextInQueue = useCallback(async () => {
    if (processingRef.current || scanQueueRef.current.length === 0) {
      return;
    }

    const rawBarcode = scanQueueRef.current.shift();
    const barcode = (rawBarcode || '').trim();

    if (!barcode) {
      refocus();
      return;
    }

    processingRef.current = true;
    setIsProcessing(true);

    try {
      const params = new URLSearchParams();
      if (organizationId) params.append('organization_id', organizationId);
      if (storeId) params.append('store_id', storeId);

      const url = `${apiBase}/products/by-barcode/${encodeURIComponent(barcode)}?${params.toString()}`;
      const res = await fetch(url);

      if (res.ok) {
        const productData = await res.json();
        playSound('success');
        setLastScanStatus({
          type: 'success',
          message: `✓ Scanned: ${productData.product_name} (${productData.sku}) — ₹${Number(productData.resolved_selling_price).toFixed(2)}`,
          timestamp: Date.now()
        });
        onScanSuccess(productData);
      } else {
        const errorData = await res.json().catch(() => ({}));
        const errorMsg = errorData.detail || `Barcode "${barcode}" could not be resolved (HTTP ${res.status}).`;
        playSound('error');
        setLastScanStatus({
          type: 'error',
          message: `✗ Error: ${errorMsg}`,
          timestamp: Date.now()
        });
        onScanError(errorMsg);
      }
    } catch (networkErr) {
      const netMsg = `Network connection failure scanning barcode: ${networkErr.message}`;
      playSound('error');
      setLastScanStatus({
        type: 'error',
        message: `✗ Network Error: ${networkErr.message}`,
        timestamp: Date.now()
      });
      onScanError(netMsg);
    } finally {
      processingRef.current = false;
      setIsProcessing(false);
      refocus();

      // Process next queued scan if one arrived while processing
      if (scanQueueRef.current.length > 0) {
        setTimeout(processNextInQueue, 10);
      }
    }
  }, [apiBase, organizationId, storeId, onScanSuccess, onScanError, playSound, refocus]);

  // Handle Enter key from USB scanner or manual entry
  const handleKeyDown = (e) => {
    if (e.key === 'Enter') {
      e.preventDefault();
      const code = inputValue.trim();
      if (code) {
        // Enqueue scan and clear input immediately for next rapid scan
        scanQueueRef.current.push(code);
        setInputValue('');
        processNextInQueue();
      }
    }
  };

  const handleManualSubmit = (e) => {
    e.preventDefault();
    const code = inputValue.trim();
    if (code) {
      scanQueueRef.current.push(code);
      setInputValue('');
      processNextInQueue();
    }
  };

  return (
    <div style={{ width: '100%' }}>
      {/* Scanner Control Header */}
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '6px' }}>
        <label 
          htmlFor="barcode-scanner-field" 
          style={{ fontSize: '0.85rem', fontWeight: 600, display: 'flex', alignItems: 'center', gap: '6px' }}
        >
          <Barcode size={16} color="var(--accent)" />
          <span>{label}</span>
          {isProcessing && (
            <span style={{ fontSize: '0.75rem', color: 'var(--accent)', display: 'inline-flex', alignItems: 'center', gap: '4px' }}>
              <RefreshCw size={12} className="spin" /> Resolving...
            </span>
          )}
        </label>

        {showFeedbackControls && (
          <div style={{ display: 'flex', alignItems: 'center', gap: '12px' }}>
            <button
              type="button"
              onClick={() => setAudioFeedback(!audioFeedback)}
              title={audioFeedback ? "Sound on (click to mute)" : "Sound muted (click to unmute)"}
              style={{
                background: 'none',
                border: 'none',
                cursor: 'pointer',
                color: audioFeedback ? 'var(--accent)' : 'var(--text-muted)',
                display: 'flex',
                alignItems: 'center',
                gap: '4px',
                fontSize: '0.75rem'
              }}
            >
              {audioFeedback ? <Volume2 size={14} /> : <VolumeX size={14} />}
              <span>{audioFeedback ? 'Beep On' : 'Muted'}</span>
            </button>

            <button
              type="button"
              onClick={() => setVisualFeedback(!visualFeedback)}
              title="Toggle visual pulse indicator"
              style={{
                background: 'none',
                border: 'none',
                cursor: 'pointer',
                color: visualFeedback ? 'var(--accent)' : 'var(--text-muted)',
                display: 'flex',
                alignItems: 'center',
                gap: '4px',
                fontSize: '0.75rem'
              }}
            >
              <Eye size={14} />
              <span>{visualFeedback ? 'Visual Flash' : 'Static'}</span>
            </button>
          </div>
        )}
      </div>

      {/* Input box with animated visual feedback border */}
      <form onSubmit={handleManualSubmit} style={{ display: 'flex', gap: '8px', alignItems: 'center' }}>
        <div style={{ position: 'relative', flex: 1 }}>
          <input
            id="barcode-scanner-field"
            ref={inputRef}
            type="text"
            value={inputValue}
            disabled={disabled}
            onChange={(e) => setInputValue(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder={disabled ? "Scanner temporarily paused" : placeholder}
            autoComplete="off"
            spellCheck="false"
            style={{
              width: '100%',
              padding: '10px 14px',
              borderRadius: '8px',
              border: lastScanStatus && visualFeedback
                ? (lastScanStatus.type === 'success' ? '2px solid var(--success)' : '2px solid var(--danger)')
                : '1px solid var(--border)',
              background: disabled ? 'var(--bg-secondary)' : 'var(--bg-card)',
              color: 'var(--text-main)',
              fontSize: '0.95rem',
              fontWeight: 500,
              fontFamily: 'monospace',
              boxShadow: lastScanStatus && visualFeedback && lastScanStatus.type === 'success'
                ? '0 0 8px rgba(5, 150, 105, 0.25)'
                : 'none',
              transition: 'border 0.2s, box-shadow 0.2s'
            }}
          />
        </div>

        <button
          type="submit"
          className="btn btn-primary"
          disabled={disabled || !inputValue.trim() || isProcessing}
          style={{ padding: '10px 18px', whiteSpace: 'nowrap', fontSize: '0.9rem' }}
        >
          {isProcessing ? 'Resolving...' : 'Process'}
        </button>
      </form>

      {/* Last Scan Status Message Banner */}
      {lastScanStatus && (
        <div 
          style={{
            marginTop: '8px',
            padding: '8px 12px',
            borderRadius: '6px',
            fontSize: '0.82rem',
            display: 'flex',
            alignItems: 'center',
            gap: '8px',
            background: lastScanStatus.type === 'success' ? 'rgba(5, 150, 105, 0.08)' : 'rgba(220, 38, 38, 0.08)',
            border: lastScanStatus.type === 'success' ? '1px solid rgba(5, 150, 105, 0.25)' : '1px solid rgba(220, 38, 38, 0.25)',
            color: lastScanStatus.type === 'success' ? 'var(--success)' : 'var(--danger)'
          }}
        >
          {lastScanStatus.type === 'success' ? <CheckCircle2 size={15} /> : <AlertCircle size={15} />}
          <span style={{ fontWeight: 500 }}>{lastScanStatus.message}</span>
        </div>
      )}
    </div>
  );
}

