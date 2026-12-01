import React, { useState, useEffect, useRef, useCallback } from 'react';
import { BrowserMultiFormatReader } from '@zxing/browser';
import {
  Camera,
  X,
  RefreshCw,
  CheckCircle2,
  AlertCircle,
  Barcode,
  Volume2,
  VolumeX,
  SwitchCamera,
} from 'lucide-react';

/**
 * Reusable Mobile Camera Barcode Scanner using @zxing/browser.
 *
 * Supports EAN-13, EAN-8, UPC-A, UPC-E, Code 128, Code 39, and QR Code.
 * Reuses the authoritative /api/v1/products/by-barcode/{barcode} endpoint
 * and emits resolved products through onScanSuccess (and raw codes via
 * optional onBarcodeDetected for future remote POS sync).
 */
export default function MobileBarcodeScanner({
  isOpen,
  onClose = () => {},
  apiBase,
  organizationId,
  storeId = null,
  onScanSuccess = () => {},
  onScanError = () => {},
  onBarcodeDetected = null,
}) {
  const videoRef = useRef(null);
  const controlsRef = useRef(null);
  const streamRef = useRef(null);
  const inFlightRef = useRef(false);
  const lastDetectedRef = useRef({ code: '', at: 0 });
  const audioCtxRef = useRef(null);

  const [cameras, setCameras] = useState([]);
  const [selectedDeviceId, setSelectedDeviceId] = useState('');
  const [cameraError, setCameraError] = useState(null);
  const [isStartingCamera, setIsStartingCamera] = useState(false);
  const [isLookingUp, setIsLookingUp] = useState(false);
  const [audioEnabled, setAudioEnabled] = useState(true);
  const [manualCode, setManualCode] = useState('');
  const [scanResult, setScanResult] = useState(null); // { type: 'success' | 'error', message, product? }

  const playBeep = useCallback(
    (type) => {
      if (!audioEnabled) return;
      try {
        if (!audioCtxRef.current) {
          const AudioCtx = window.AudioContext || window.webkitAudioContext;
          if (AudioCtx) audioCtxRef.current = new AudioCtx();
        }
        const ctx = audioCtxRef.current;
        if (!ctx) return;
        if (ctx.state === 'suspended') ctx.resume();

        const osc = ctx.createOscillator();
        const gain = ctx.createGain();
        osc.connect(gain);
        gain.connect(ctx.destination);
        const now = ctx.currentTime;
        if (type === 'success') {
          osc.type = 'sine';
          osc.frequency.setValueAtTime(920, now);
          osc.frequency.exponentialRampToValueAtTime(1360, now + 0.08);
          gain.gain.setValueAtTime(0.15, now);
          gain.gain.exponentialRampToValueAtTime(0.01, now + 0.12);
          osc.start(now);
          osc.stop(now + 0.12);
        } else {
          osc.type = 'sawtooth';
          osc.frequency.setValueAtTime(220, now);
          gain.gain.setValueAtTime(0.16, now);
          gain.gain.exponentialRampToValueAtTime(0.01, now + 0.22);
          osc.start(now);
          osc.stop(now + 0.22);
        }
      } catch {
        // Ignore browser audio autoplay restrictions
      }
    },
    [audioEnabled]
  );

  const stopCamera = useCallback(() => {
    try {
      if (controlsRef.current && typeof controlsRef.current.stop === 'function') {
        controlsRef.current.stop();
      }
    } catch {
      // Ignore stop errors
    }
    controlsRef.current = null;

    if (streamRef.current) {
      streamRef.current.getTracks().forEach((track) => track.stop());
      streamRef.current = null;
    }
    if (videoRef.current && videoRef.current.srcObject) {
      const tracks = videoRef.current.srcObject.getTracks?.() || [];
      tracks.forEach((track) => track.stop());
      videoRef.current.srcObject = null;
    }
  }, []);

  const lookupBarcode = useCallback(
    async (rawCode) => {
      const barcode = (rawCode || '').trim();
      if (!barcode) return;

      if (inFlightRef.current) return;
      inFlightRef.current = true;
      setIsLookingUp(true);

      if (typeof onBarcodeDetected === 'function') {
        onBarcodeDetected(barcode);
      }

      try {
        const params = new URLSearchParams();
        if (organizationId) params.append('organization_id', organizationId);
        if (storeId) params.append('store_id', storeId);

        const url = `${apiBase}/products/by-barcode/${encodeURIComponent(barcode)}?${params.toString()}`;
        const res = await fetch(url);

        if (res.ok) {
          const productData = await res.json();
          const normalized = {
            ...productData,
            name: productData.product_name || productData.name,
            resolved_price: productData.resolved_selling_price ?? productData.resolved_price,
            barcode: productData.scanned_barcode || barcode,
          };

          if (
            productData.available_stock !== null &&
            productData.available_stock !== undefined &&
            Number(productData.available_stock) <= 0
          ) {
            playBeep('error');
            const outMsg = `${normalized.name} (${normalized.sku}) is currently out of stock (0 ${productData.unit_of_measure || 'units'} available).`;
            setScanResult({ type: 'error', message: outMsg, product: productData });
            onScanError(outMsg);
            return;
          }

          playBeep('success');
          setScanResult({
            type: 'success',
            message: `Added ${normalized.name} (${normalized.sku}) to POS cart.`,
            product: productData,
          });
          onScanSuccess(normalized);
        } else if (res.status === 404) {
          playBeep('error');
          const notFoundMsg = 'Product not found. Please register this product or enter its details manually.';
          setScanResult({ type: 'error', message: notFoundMsg });
          onScanError(notFoundMsg);
        } else {
          const errBody = await res.json().catch(() => ({}));
          const errMsg = errBody.detail || `Barcode lookup failed (HTTP ${res.status}).`;
          playBeep('error');
          setScanResult({ type: 'error', message: errMsg });
          onScanError(errMsg);
        }
      } catch (err) {
        playBeep('error');
        const netMsg = `Network error during barcode lookup: ${err.message}`;
        setScanResult({ type: 'error', message: netMsg });
        onScanError(netMsg);
      } finally {
        inFlightRef.current = false;
        setIsLookingUp(false);
      }
    },
    [apiBase, organizationId, storeId, onBarcodeDetected, onScanSuccess, onScanError, playBeep]
  );

  const handleDecodedBarcode = useCallback(
    (code) => {
      const cleaned = (code || '').trim();
      if (!cleaned) return;
      const now = Date.now();
      // Cooldown prevents duplicate scans while barcode stays in camera frame
      if (
        lastDetectedRef.current.code === cleaned &&
        now - lastDetectedRef.current.at < 2200
      ) {
        return;
      }
      lastDetectedRef.current = { code: cleaned, at: now };
      lookupBarcode(cleaned);
    },
    [lookupBarcode]
  );

  const startScanner = useCallback(
    async (explicitDeviceId = '') => {
      stopCamera();
      setCameraError(null);

      if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
        setCameraError(
          'Camera access is unavailable in this browser context. Please use HTTPS or localhost, or enter the barcode manually below.'
        );
        return;
      }

      setIsStartingCamera(true);
      try {
        // Request permission with rear camera preference first so labels are populated
        const initialStream = await navigator.mediaDevices.getUserMedia({
          video: explicitDeviceId
            ? { deviceId: { exact: explicitDeviceId } }
            : { facingMode: { ideal: 'environment' } },
          audio: false,
        });
        initialStream.getTracks().forEach((t) => t.stop());

        const availableDevices = await BrowserMultiFormatReader.listVideoInputDevices();
        setCameras(availableDevices);

        let targetDeviceId = explicitDeviceId;
        if (!targetDeviceId && availableDevices.length > 0) {
          const rearCam = availableDevices.find((d) =>
            /back|rear|environment/i.test(d.label || '')
          );
          targetDeviceId = (rearCam || availableDevices[availableDevices.length - 1]).deviceId;
          setSelectedDeviceId(targetDeviceId);
        }

        if (!videoRef.current) return;

        const codeReader = new BrowserMultiFormatReader();
        const controls = await codeReader.decodeFromVideoDevice(
          targetDeviceId || undefined,
          videoRef.current,
          (result) => {
            if (result) {
              handleDecodedBarcode(result.getText());
            }
          }
        );
        controlsRef.current = controls;
        if (videoRef.current?.srcObject) {
          streamRef.current = videoRef.current.srcObject;
        }
      } catch (err) {
        if (err?.name === 'NotAllowedError' || err?.name === 'PermissionDeniedError') {
          setCameraError(
            'Camera permission was denied. Please allow camera access in your browser settings or use manual barcode entry below.'
          );
        } else if (err?.name === 'NotFoundError' || err?.name === 'DevicesNotFoundError') {
          setCameraError(
            'No camera device was found on this device. Use manual barcode entry below.'
          );
        } else {
          setCameraError(
            `Unable to start camera (${err?.message || 'Unknown error'}). Use manual barcode entry below.`
          );
        }
      } finally {
        setIsStartingCamera(false);
      }
    },
    [stopCamera, handleDecodedBarcode]
  );

  useEffect(() => {
    if (!isOpen) {
      stopCamera();
      return;
    }
    startScanner();
    return () => {
      stopCamera();
    };
  }, [isOpen, startScanner, stopCamera]);

  if (!isOpen) return null;

  const handleSwitchCamera = () => {
    if (cameras.length < 2) return;
    const currentIdx = cameras.findIndex((c) => c.deviceId === selectedDeviceId);
    const nextCam = cameras[(currentIdx + 1) % cameras.length];
    if (nextCam) {
      setSelectedDeviceId(nextCam.deviceId);
      startScanner(nextCam.deviceId);
    }
  };

  const handleManualSubmit = (e) => {
    e.preventDefault();
    if (!manualCode.trim()) return;
    lookupBarcode(manualCode);
    setManualCode('');
  };

  const handleClose = () => {
    stopCamera();
    setScanResult(null);
    setCameraError(null);
    onClose();
  };

  return (
    <div
      style={{
        position: 'fixed',
        inset: 0,
        background: 'rgba(0, 0, 0, 0.72)',
        backdropFilter: 'blur(4px)',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        zIndex: 1100,
        padding: '12px',
        overflowY: 'auto',
      }}
    >
      <div
        className="card"
        style={{
          width: '100%',
          maxWidth: '520px',
          padding: '18px',
          display: 'flex',
          flexDirection: 'column',
          gap: '14px',
        }}
      >
        {/* Header */}
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '8px' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
            <Camera size={20} color="var(--accent)" />
            <h3 style={{ margin: 0, fontSize: '1.05rem', fontWeight: 700 }}>
              Mobile Camera Barcode Scanner
            </h3>
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
            <button
              type="button"
              className="btn btn-secondary"
              onClick={() => setAudioEnabled((v) => !v)}
              title={audioEnabled ? 'Mute scanner beep' : 'Enable scanner beep'}
              style={{ padding: '6px 8px' }}
            >
              {audioEnabled ? <Volume2 size={15} /> : <VolumeX size={15} />}
            </button>
            {cameras.length > 1 && (
              <button
                type="button"
                className="btn btn-secondary"
                onClick={handleSwitchCamera}
                title="Switch Camera"
                style={{ padding: '6px 10px', fontSize: '0.78rem', display: 'flex', alignItems: 'center', gap: '4px' }}
              >
                <SwitchCamera size={15} />
                Switch
              </button>
            )}
            <button
              type="button"
              className="btn"
              onClick={handleClose}
              aria-label="Close scanner"
              style={{ padding: '6px 10px' }}
            >
              <X size={16} />
            </button>
          </div>
        </div>

        {/* Camera Selector (when multiple cameras exist) */}
        {cameras.length > 1 && (
          <select
            value={selectedDeviceId}
            onChange={(e) => {
              setSelectedDeviceId(e.target.value);
              startScanner(e.target.value);
            }}
            style={{
              width: '100%',
              padding: '8px 10px',
              borderRadius: '6px',
              border: '1px solid var(--border)',
              background: 'var(--bg-secondary)',
              color: 'var(--text-main)',
              fontSize: '0.82rem',
            }}
          >
            {cameras.map((cam, idx) => (
              <option key={cam.deviceId || idx} value={cam.deviceId}>
                {cam.label || `Camera ${idx + 1}`}
              </option>
            ))}
          </select>
        )}

        {/* Live Camera Preview & Scanning Frame */}
        <div
          style={{
            position: 'relative',
            width: '100%',
            aspectRatio: '4 / 3',
            background: '#090d16',
            borderRadius: '10px',
            overflow: 'hidden',
            border: '1px solid var(--border)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
          }}
        >
          <video
            ref={videoRef}
            muted
            playsInline
            style={{
              width: '100%',
              height: '100%',
              objectFit: 'cover',
              display: cameraError ? 'none' : 'block',
            }}
          />

          {!cameraError && (
            <>
              {/* Targeting Frame */}
              <div
                style={{
                  position: 'absolute',
                  width: '76%',
                  height: '46%',
                  border: '2px solid var(--accent)',
                  borderRadius: '10px',
                  boxShadow: '0 0 0 9999px rgba(0, 0, 0, 0.35)',
                  pointerEvents: 'none',
                }}
              />
              <div
                style={{
                  position: 'absolute',
                  bottom: '10px',
                  left: '50%',
                  transform: 'translateX(-50%)',
                  background: 'rgba(0, 0, 0, 0.7)',
                  color: '#f8fafc',
                  fontSize: '0.76rem',
                  padding: '4px 10px',
                  borderRadius: '999px',
                  whiteSpace: 'nowrap',
                  pointerEvents: 'none',
                }}
              >
                {isStartingCamera
                  ? 'Starting camera...'
                  : isLookingUp
                  ? 'Looking up product...'
                  : 'Position barcode inside the frame'}
              </div>
            </>
          )}

          {cameraError && (
            <div style={{ padding: '20px', textAlign: 'center', color: '#fca5a5', fontSize: '0.85rem' }}>
              <AlertCircle size={28} style={{ margin: '0 auto 8px' }} />
              <p style={{ margin: '0 0 12px 0' }}>{cameraError}</p>
              <button
                type="button"
                className="btn btn-secondary"
                onClick={() => startScanner(selectedDeviceId)}
                style={{ fontSize: '0.8rem', display: 'inline-flex', alignItems: 'center', gap: '6px' }}
              >
                <RefreshCw size={14} /> Retry Camera
              </button>
            </div>
          )}
        </div>

        {/* Scan Result Banner + Product Details */}
        {scanResult && (
          <div
            style={{
              padding: '12px',
              borderRadius: '8px',
              background:
                scanResult.type === 'success'
                  ? 'rgba(16, 185, 129, 0.12)'
                  : 'rgba(239, 68, 68, 0.12)',
              border: `1px solid ${
                scanResult.type === 'success' ? 'rgba(16, 185, 129, 0.4)' : 'rgba(239, 68, 68, 0.4)'
              }`,
              fontSize: '0.82rem',
            }}
          >
            <div
              style={{
                display: 'flex',
                alignItems: 'center',
                gap: '6px',
                fontWeight: 700,
                color: scanResult.type === 'success' ? '#10b981' : '#f87171',
              }}
            >
              {scanResult.type === 'success' ? <CheckCircle2 size={16} /> : <AlertCircle size={16} />}
              <span>{scanResult.message}</span>
            </div>

            {scanResult.product && (
              <div
                style={{
                  marginTop: '8px',
                  paddingTop: '8px',
                  borderTop: '1px solid var(--border)',
                  display: 'grid',
                  gridTemplateColumns: '1fr 1fr',
                  gap: '4px 10px',
                  fontSize: '0.78rem',
                  color: 'var(--text-main)',
                }}
              >
                <div><strong>Name:</strong> {scanResult.product.product_name}</div>
                <div><strong>SKU:</strong> {scanResult.product.sku}</div>
                <div><strong>Barcode:</strong> {scanResult.product.scanned_barcode}</div>
                <div><strong>Price:</strong> ₹{Number(scanResult.product.resolved_selling_price).toFixed(2)}</div>
                <div><strong>Category:</strong> {scanResult.product.category || 'General'}</div>
                <div>
                  <strong>Stock:</strong>{' '}
                  {scanResult.product.available_stock !== null && scanResult.product.available_stock !== undefined
                    ? `${scanResult.product.available_stock} ${scanResult.product.unit_of_measure || 'units'}`
                    : `Available (${scanResult.product.unit_of_measure || 'units'})`}
                </div>
              </div>
            )}
          </div>
        )}

        {/* Manual Barcode Fallback */}
        <form onSubmit={handleManualSubmit} style={{ display: 'flex', gap: '8px' }}>
          <div style={{ position: 'relative', flex: 1 }}>
            <Barcode
              size={15}
              style={{ position: 'absolute', left: '10px', top: '50%', transform: 'translateY(-50%)', color: 'var(--text-muted)' }}
            />
            <input
              type="text"
              placeholder="Manual barcode fallback..."
              value={manualCode}
              onChange={(e) => setManualCode(e.target.value)}
              style={{
                width: '100%',
                padding: '8px 10px 8px 32px',
                borderRadius: '6px',
                border: '1px solid var(--border)',
                background: 'var(--bg-secondary)',
                color: 'var(--text-main)',
                fontSize: '0.84rem',
              }}
            />
          </div>
          <button type="submit" className="btn btn-primary" disabled={isLookingUp || !manualCode.trim()}>
            Lookup
          </button>
        </form>
      </div>
    </div>
  );
}
