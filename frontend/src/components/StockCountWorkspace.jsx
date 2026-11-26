import React, { useState, useEffect, useCallback, useMemo } from 'react';
import {
  ClipboardCheck,
  Search,
  Barcode,
  CheckCircle2,
  AlertTriangle,
  XCircle,
  RefreshCw,
  Plus,
  Play,
  Check,
  ShieldCheck,
  FileText,
  Save,
  AlertOctagon,
  HelpCircle,
  Layers,
  ArrowRight,
  TrendingDown,
  TrendingUp,
  Ghost,
  History,
  Lock,
  UserCheck
} from 'lucide-react';
import BarcodeScanner from './BarcodeScanner';

/**
 * Stock Count & Physical Reconciliation Workspace (Phase Eight).
 * 
 * Features:
 * - Start new count sessions with automatic live ledger snapshot
 * - Barcode Scanner integration: scan items directly to increment count
 * - Real-time retail discrepancy classification:
 *   * SHRINKAGE (missing / lost inventory)
 *   * SURPLUS (unrecorded receipts)
 *   * GHOST_STOCK_PHANTOM (system showed stock, physical floor is 0)
 *   * MISCLASSIFICATION (bucket condition drift: sellable vs quarantined)
 * - Review against live ledger balances
 * - Manager approval & atomic double-entry ledger adjustment commit
 * - Past audit session history and status tracking
 */
export default function StockCountWorkspace({ apiBase, organizationId, selectedStore }) {
  const [sessions, setSessions] = useState([]);
  const [activeSession, setActiveSession] = useState(null);
  const [loading, setLoading] = useState(false);
  const [actionLoading, setActionLoading] = useState(false);
  const [statusMessage, setStatusMessage] = useState(null);

  // New session modal state
  const [isNewSessionModalOpen, setIsNewSessionModalOpen] = useState(false);
  const [newAuditorName, setNewAuditorName] = useState('Inventory Auditor 01');
  const [newSessionNotes, setNewSessionNotes] = useState('');

  // Commit modal state
  const [isCommitModalOpen, setIsCommitModalOpen] = useState(false);
  const [approverName, setApproverName] = useState('Store Manager');
  const [approvalNotes, setApprovalNotes] = useState('');

  // Scanner modal state
  const [isScannerOpen, setIsScannerOpen] = useState(false);
  const [scanIncrementMode, setScanIncrementMode] = useState('SELLABLE'); // SELLABLE or QUARANTINED
  const [highlightedProductId, setHighlightedProductId] = useState(null);

  // Filter & Search state
  const [filterQuery, setFilterQuery] = useState('');
  const [discrepancyFilter, setDiscrepancyFilter] = useState('ALL'); // ALL, DISCREPANCIES_ONLY, SHRINKAGE, SURPLUS, MISCLASSIFICATION, GHOST

  // Local editable items draft: { [itemId]: { counted_sellable, counted_quarantined, notes, dirty: boolean } }
  const [itemsDraft, setItemsDraft] = useState({});

  // 1. Load Sessions for store
  const loadSessions = useCallback(async () => {
    if (!organizationId || !selectedStore) return;
    try {
      setLoading(true);
      const res = await fetch(`${apiBase}/stock-counts/sessions?organization_id=${organizationId}&store_id=${selectedStore.id}&limit=50`);
      if (res.ok) {
        const data = await res.json();
        setSessions(data.items || []);
        // Auto-select latest open or first session if none selected
        if (!activeSession && data.items && data.items.length > 0) {
          const openSession = data.items.find(s => s.status !== 'COMMITTED' && s.status !== 'CANCELLED') || data.items[0];
          loadSessionDetails(openSession.id);
        }
      }
    } catch (err) {
      console.error('Failed to load count sessions:', err);
    } finally {
      setLoading(false);
    }
  }, [apiBase, organizationId, selectedStore, activeSession]);

  // 2. Load Single Session Details
  const loadSessionDetails = async (sessionId) => {
    if (!organizationId) return;
    try {
      setActionLoading(true);
      const res = await fetch(`${apiBase}/stock-counts/sessions/${sessionId}?organization_id=${organizationId}`);
      if (res.ok) {
        const data = await res.json();
        setActiveSession(data);
        // Initialize editable draft
        const draft = {};
        (data.items || []).forEach(it => {
          draft[it.id] = {
            counted_sellable: Number(it.counted_sellable),
            counted_quarantined: Number(it.counted_quarantined),
            notes: it.notes || '',
            dirty: false,
          };
        });
        setItemsDraft(draft);
      }
    } catch (err) {
      console.error('Failed to load session details:', err);
    } finally {
      setActionLoading(false);
    }
  };

  useEffect(() => {
    loadSessions();
  }, [organizationId, selectedStore]);

  // 3. Create New Count Session
  const handleCreateSession = async () => {
    if (!organizationId || !selectedStore) return;
    try {
      setActionLoading(true);
      setStatusMessage(null);
      const res = await fetch(`${apiBase}/stock-counts/sessions`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          organization_id: organizationId,
          store_id: selectedStore.id,
          counted_by: newAuditorName,
          notes: newSessionNotes || undefined,
        }),
      });

      if (!res.ok) {
        const err = await res.json();
        throw new Error(err.detail || 'Failed to create count session');
      }

      const created = await res.json();
      setIsNewSessionModalOpen(false);
      setNewSessionNotes('');
      setStatusMessage({ type: 'success', text: `✓ Count Session ${created.session_code} initiated with ${created.total_items_count} items!` });
      await loadSessions();
      await loadSessionDetails(created.id);
    } catch (err) {
      setStatusMessage({ type: 'error', text: `Failed: ${err.message}` });
    } finally {
      setActionLoading(false);
    }
  };

  // 4. Update item count in draft
  const handleQuantityChange = (itemId, bucket, val) => {
    const num = Math.max(0, parseFloat(val) || 0);
    setItemsDraft(prev => ({
      ...prev,
      [itemId]: {
        ...prev[itemId],
        [bucket]: num,
        dirty: true,
      }
    }));
  };

  // 5. Handle Barcode Scanned
  const handleBarcodeScanned = (productData) => {
    if (!activeSession || activeSession.status === 'COMMITTED' || activeSession.status === 'CANCELLED') return;
    const scannedProdId = productData.product_id;

    // Find item in session
    const matchedItem = activeSession.items.find(it => it.product_id === scannedProdId);
    if (matchedItem) {
      const currentDraft = itemsDraft[matchedItem.id] || {
        counted_sellable: Number(matchedItem.counted_sellable),
        counted_quarantined: Number(matchedItem.counted_quarantined),
      };
      const key = scanIncrementMode === 'SELLABLE' ? 'counted_sellable' : 'counted_quarantined';
      const newQty = (currentDraft[key] || 0) + 1;

      setItemsDraft(prev => ({
        ...prev,
        [matchedItem.id]: {
          ...prev[matchedItem.id],
          [key]: newQty,
          dirty: true,
        }
      }));

      setHighlightedProductId(scannedProdId);
      setTimeout(() => setHighlightedProductId(null), 2500);
      setStatusMessage({
        type: 'success',
        text: `+1 added to ${scanIncrementMode} for ${matchedItem.product_name} (${matchedItem.product_sku}). Current: ${newQty}`
      });
    } else {
      setStatusMessage({
        type: 'warning',
        text: `Product "${productData.product_name}" (${productData.sku}) was scanned. Save and Review to add unlisted items.`
      });
    }
  };

  // 6. Save Item Counts to Backend
  const handleSaveCounts = async () => {
    if (!activeSession || !organizationId) return;
    try {
      setActionLoading(true);
      setStatusMessage(null);

      const itemsPayload = activeSession.items.map(it => {
        const draft = itemsDraft[it.id] || {};
        return {
          product_id: it.product_id,
          batch_id: it.batch_id,
          counted_sellable: draft.counted_sellable !== undefined ? draft.counted_sellable : Number(it.counted_sellable),
          counted_quarantined: draft.counted_quarantined !== undefined ? draft.counted_quarantined : Number(it.counted_quarantined),
          notes: draft.notes !== undefined ? draft.notes : it.notes,
        };
      });

      const res = await fetch(`${apiBase}/stock-counts/sessions/${activeSession.id}/items?organization_id=${organizationId}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ items: itemsPayload }),
      });

      if (!res.ok) {
        const err = await res.json();
        throw new Error(err.detail || 'Failed to save counts');
      }

      const updated = await res.json();
      setActiveSession(updated);
      // reset dirty flags
      const draft = {};
      updated.items.forEach(it => {
        draft[it.id] = {
          counted_sellable: Number(it.counted_sellable),
          counted_quarantined: Number(it.counted_quarantined),
          notes: it.notes || '',
          dirty: false,
        };
      });
      setItemsDraft(draft);
      setStatusMessage({ type: 'success', text: `✓ Count entries successfully saved for ${updated.session_code}.` });
      await loadSessions();
    } catch (err) {
      setStatusMessage({ type: 'error', text: `Save failed: ${err.message}` });
    } finally {
      setActionLoading(false);
    }
  };

  // 7. Review & Snapshot Live Ledger
  const handleReviewSession = async () => {
    if (!activeSession || !organizationId) return;
    try {
      setActionLoading(true);
      setStatusMessage(null);

      // First save any dirty counts
      const hasDirty = Object.values(itemsDraft).some(d => d.dirty);
      if (hasDirty) {
        await handleSaveCounts();
      }

      const res = await fetch(`${apiBase}/stock-counts/sessions/${activeSession.id}/review?organization_id=${organizationId}`, {
        method: 'POST',
      });

      if (!res.ok) {
        const err = await res.json();
        throw new Error(err.detail || 'Failed to review session');
      }

      const reviewed = await res.json();
      setActiveSession(reviewed);
      setStatusMessage({
        type: 'success',
        text: `✓ Audit Review Complete: Live system balances updated. ${reviewed.discrepancy_count} discrepancies identified.`
      });
      await loadSessions();
    } catch (err) {
      setStatusMessage({ type: 'error', text: `Review failed: ${err.message}` });
    } finally {
      setActionLoading(false);
    }
  };

  // 8. Commit Session & Adjust Ledger
  const handleCommitSession = async () => {
    if (!activeSession || !organizationId) return;
    try {
      setActionLoading(true);
      setStatusMessage(null);

      const res = await fetch(`${apiBase}/stock-counts/sessions/${activeSession.id}/commit?organization_id=${organizationId}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          approved_by: approverName,
          notes: approvalNotes || undefined,
        }),
      });

      if (!res.ok) {
        const err = await res.json();
        throw new Error(err.detail || 'Failed to commit stock count');
      }

      const committed = await res.json();
      setActiveSession(committed);
      setIsCommitModalOpen(false);
      setApprovalNotes('');
      setStatusMessage({
        type: 'success',
        text: `✓ Audit Reconciled & Committed! Double-entry ledger adjustments posted for ${committed.session_code}. Approved by ${committed.approved_by}.`
      });
      await loadSessions();
    } catch (err) {
      setStatusMessage({ type: 'error', text: `Commit failed: ${err.message}` });
    } finally {
      setActionLoading(false);
    }
  };

  // 9. Cancel Session
  const handleCancelSession = async () => {
    if (!activeSession || !organizationId) return;
    if (!window.confirm(`Are you sure you want to cancel session ${activeSession.session_code}? No inventory adjustments will be made.`)) {
      return;
    }
    try {
      setActionLoading(true);
      const res = await fetch(`${apiBase}/stock-counts/sessions/${activeSession.id}/cancel?organization_id=${organizationId}`, {
        method: 'POST',
      });
      if (!res.ok) {
        const err = await res.json();
        throw new Error(err.detail || 'Failed to cancel session');
      }
      const cancelled = await res.json();
      setActiveSession(cancelled);
      setStatusMessage({ type: 'warning', text: `Session ${cancelled.session_code} has been cancelled.` });
      await loadSessions();
    } catch (err) {
      setStatusMessage({ type: 'error', text: `Cancel failed: ${err.message}` });
    } finally {
      setActionLoading(false);
    }
  };

  // KPI Calculations
  const kpis = useMemo(() => {
    if (!activeSession || !activeSession.items) {
      return { total: 0, discrepancies: 0, shrinkageUnits: 0, surplusUnits: 0, ghostCount: 0 };
    }
    let shrinkage = 0;
    let surplus = 0;
    let ghost = 0;
    let discrepancies = 0;

    activeSession.items.forEach(it => {
      const draft = itemsDraft[it.id];
      const cSell = draft ? draft.counted_sellable : Number(it.counted_sellable);
      const cQuar = draft ? draft.counted_quarantined : Number(it.counted_quarantined);
      const sSell = Number(it.system_sellable);
      const sQuar = Number(it.system_quarantined);

      const varSell = cSell - sSell;
      const varQuar = cQuar - sQuar;

      if (varSell !== 0 || varQuar !== 0) {
        discrepancies++;
      }
      if (sSell > 0 && cSell === 0 && sQuar === 0 && cQuar === 0) {
        ghost++;
      }
      if (varSell < 0) shrinkage += Math.abs(varSell);
      if (varQuar < 0) shrinkage += Math.abs(varQuar);
      if (varSell > 0) surplus += varSell;
      if (varQuar > 0) surplus += varQuar;
    });

    return {
      total: activeSession.items.length,
      discrepancies,
      shrinkageUnits: shrinkage,
      surplusUnits: surplus,
      ghostCount: ghost,
    };
  }, [activeSession, itemsDraft]);

  // Filtered Items Table
  const filteredItems = useMemo(() => {
    if (!activeSession || !activeSession.items) return [];

    return activeSession.items.filter(it => {
      // Query filter
      const q = filterQuery.toLowerCase().trim();
      const matchQuery = !q || (
        (it.product_name && it.product_name.toLowerCase().includes(q)) ||
        (it.product_sku && it.product_sku.toLowerCase().includes(q)) ||
        (it.product_barcode && it.product_barcode.toLowerCase().includes(q))
      );

      // Discrepancy class filter
      const draft = itemsDraft[it.id];
      const cSell = draft ? draft.counted_sellable : Number(it.counted_sellable);
      const cQuar = draft ? draft.counted_quarantined : Number(it.counted_quarantined);
      const sSell = Number(it.system_sellable);
      const sQuar = Number(it.system_quarantined);
      const varSell = cSell - sSell;
      const varQuar = cQuar - sQuar;
      const hasDiscrepancy = varSell !== 0 || varQuar !== 0;

      if (discrepancyFilter === 'DISCREPANCIES_ONLY' && !hasDiscrepancy) return false;
      if (discrepancyFilter === 'SHRINKAGE' && (varSell >= 0 && varQuar >= 0)) return false;
      if (discrepancyFilter === 'SURPLUS' && (varSell <= 0 && varQuar <= 0)) return false;
      if (discrepancyFilter === 'GHOST' && !(sSell > 0 && cSell === 0 && sQuar === 0 && cQuar === 0)) return false;
      if (discrepancyFilter === 'MISCLASSIFICATION' && !(varSell < 0 && varQuar > 0 && (varSell + varQuar === 0))) return false;

      return matchQuery;
    });
  }, [activeSession, itemsDraft, filterQuery, discrepancyFilter]);

  const renderDiscrepancyBadge = (item) => {
    const draft = itemsDraft[item.id];
    const cSell = draft ? draft.counted_sellable : Number(item.counted_sellable);
    const cQuar = draft ? draft.counted_quarantined : Number(item.counted_quarantined);
    const sSell = Number(item.system_sellable);
    const sQuar = Number(item.system_quarantined);
    const varSell = cSell - sSell;
    const varQuar = cQuar - sQuar;

    if (varSell === 0 && varQuar === 0) {
      return (
        <span style={{ display: 'inline-flex', alignItems: 'center', gap: '4px', padding: '3px 8px', borderRadius: '12px', fontSize: '0.75rem', fontWeight: 600, background: 'rgba(34, 197, 94, 0.15)', color: 'var(--success)' }}>
          <CheckCircle2 size={12} /> Balanced
        </span>
      );
    }
    if (sSell > 0 && cSell === 0 && sQuar === 0 && cQuar === 0) {
      return (
        <span style={{ display: 'inline-flex', alignItems: 'center', gap: '4px', padding: '3px 8px', borderRadius: '12px', fontSize: '0.75rem', fontWeight: 600, background: 'rgba(168, 85, 247, 0.2)', color: '#c084fc' }}>
          <Ghost size={12} /> Ghost Stock
        </span>
      );
    }
    if (varSell < 0 && varQuar > 0 && (varSell + varQuar === 0)) {
      return (
        <span style={{ display: 'inline-flex', alignItems: 'center', gap: '4px', padding: '3px 8px', borderRadius: '12px', fontSize: '0.75rem', fontWeight: 600, background: 'rgba(245, 158, 11, 0.15)', color: 'var(--warning)' }}>
          <Layers size={12} /> Misclassification
        </span>
      );
    }
    if (varSell < 0 || varQuar < 0) {
      return (
        <span style={{ display: 'inline-flex', alignItems: 'center', gap: '4px', padding: '3px 8px', borderRadius: '12px', fontSize: '0.75rem', fontWeight: 600, background: 'rgba(239, 68, 68, 0.15)', color: 'var(--danger)' }}>
          <TrendingDown size={12} /> Shrinkage
        </span>
      );
    }
    return (
      <span style={{ display: 'inline-flex', alignItems: 'center', gap: '4px', padding: '3px 8px', borderRadius: '12px', fontSize: '0.75rem', fontWeight: 600, background: 'rgba(59, 130, 246, 0.15)', color: 'var(--accent)' }}>
        <TrendingUp size={12} /> Surplus
      </span>
    );
  };

  const getStatusBadge = (status) => {
    switch (status) {
      case 'OPEN':
        return <span style={{ padding: '3px 8px', borderRadius: '12px', fontSize: '0.75rem', fontWeight: 600, background: 'rgba(59, 130, 246, 0.15)', color: 'var(--accent)' }}>OPEN COUNT</span>;
      case 'COUNTED':
        return <span style={{ padding: '3px 8px', borderRadius: '12px', fontSize: '0.75rem', fontWeight: 600, background: 'rgba(245, 158, 11, 0.15)', color: 'var(--warning)' }}>COUNTED (PENDING REVIEW)</span>;
      case 'REVIEWED':
        return <span style={{ padding: '3px 8px', borderRadius: '12px', fontSize: '0.75rem', fontWeight: 600, background: 'rgba(168, 85, 247, 0.2)', color: '#c084fc' }}>REVIEWED (AWAITING APPROVAL)</span>;
      case 'COMMITTED':
        return <span style={{ padding: '3px 8px', borderRadius: '12px', fontSize: '0.75rem', fontWeight: 600, background: 'rgba(34, 197, 94, 0.15)', color: 'var(--success)' }}>COMMITTED TO LEDGER</span>;
      case 'CANCELLED':
        return <span style={{ padding: '3px 8px', borderRadius: '12px', fontSize: '0.75rem', fontWeight: 600, background: 'rgba(156, 163, 175, 0.2)', color: 'var(--text-muted)' }}>CANCELLED</span>;
      default:
        return <span>{status}</span>;
    }
  };

  const isSessionEditable = activeSession && activeSession.status !== 'COMMITTED' && activeSession.status !== 'CANCELLED';

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '20px' }}>
      {/* Top Banner & Session Selector */}
      <div className="card" style={{ padding: '16px 20px' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '12px' }}>
          <div>
            <h2 style={{ fontSize: '1.25rem', fontWeight: 700, margin: 0, display: 'flex', alignItems: 'center', gap: '8px' }}>
              <ClipboardCheck size={24} color="var(--accent)" />
              Physical Stock Count & Discrepancy Reconciliation
            </h2>
            <p style={{ margin: '4px 0 0 0', fontSize: '0.85rem', color: 'var(--text-muted)' }}>
              Retail Floor Audits, Barcode Scanning, Shrinkage Detection & Manager Double-Entry Ledger Commitments
            </p>
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
            <button
              className="btn btn-primary"
              onClick={() => setIsNewSessionModalOpen(true)}
              style={{ display: 'flex', alignItems: 'center', gap: '6px' }}
            >
              <Plus size={16} /> Start New Count Session
            </button>

            <button
              className="btn"
              onClick={loadSessions}
              disabled={loading}
              title="Refresh sessions"
              style={{ padding: '8px' }}
            >
              <RefreshCw size={16} className={loading ? 'spin' : ''} />
            </button>
          </div>
        </div>

        {/* Sessions Horizontal Selector Pill Bar */}
        <div style={{ display: 'flex', alignItems: 'center', gap: '8px', marginTop: '16px', overflowX: 'auto', paddingBottom: '4px' }}>
          <span style={{ fontSize: '0.8rem', fontWeight: 600, color: 'var(--text-muted)', whiteSpace: 'nowrap' }}>
            Sessions:
          </span>
          {sessions.length === 0 ? (
            <span style={{ fontSize: '0.8rem', color: 'var(--text-muted)', fontStyle: 'italic' }}>No audit sessions yet</span>
          ) : (
            sessions.map(s => {
              const isSelected = activeSession && activeSession.id === s.id;
              return (
                <button
                  key={s.id}
                  onClick={() => loadSessionDetails(s.id)}
                  style={{
                    padding: '6px 12px',
                    borderRadius: '6px',
                    border: isSelected ? '1px solid var(--accent)' : '1px solid var(--border)',
                    background: isSelected ? 'rgba(59, 130, 246, 0.15)' : 'var(--bg-secondary)',
                    color: isSelected ? 'var(--accent)' : 'var(--text-main)',
                    fontSize: '0.8rem',
                    cursor: 'pointer',
                    display: 'flex',
                    alignItems: 'center',
                    gap: '6px',
                    whiteSpace: 'nowrap',
                  }}
                >
                  <span style={{ fontWeight: 600 }}>{s.session_code}</span>
                  <span style={{ fontSize: '0.7rem', opacity: 0.8 }}>({s.status})</span>
                </button>
              );
            })
          )}
        </div>
      </div>

      {/* Status Alert Banner */}
      {statusMessage && (
        <div style={{
          padding: '12px 16px',
          borderRadius: '8px',
          display: 'flex',
          alignItems: 'center',
          gap: '8px',
          fontSize: '0.875rem',
          background: statusMessage.type === 'success' ? 'rgba(34, 197, 94, 0.15)' : statusMessage.type === 'warning' ? 'rgba(245, 158, 11, 0.15)' : 'rgba(239, 68, 68, 0.15)',
          color: statusMessage.type === 'success' ? 'var(--success)' : statusMessage.type === 'warning' ? 'var(--warning)' : 'var(--danger)',
          border: `1px solid ${statusMessage.type === 'success' ? 'var(--success)' : statusMessage.type === 'warning' ? 'var(--warning)' : 'var(--danger)'}`,
        }}>
          {statusMessage.type === 'success' && <CheckCircle2 size={18} />}
          {statusMessage.type === 'warning' && <AlertTriangle size={18} />}
          {statusMessage.type === 'error' && <XCircle size={18} />}
          <span>{statusMessage.text}</span>
          <button
            onClick={() => setStatusMessage(null)}
            style={{ marginLeft: 'auto', background: 'none', border: 'none', cursor: 'pointer', color: 'inherit' }}
          >
            ✕
          </button>
        </div>
      )}

      {/* Main Active Session View */}
      {activeSession ? (
        <>
          {/* Active Session Header Info & Action Toolbar */}
          <div className="card" style={{ padding: '16px 20px' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexWrap: 'wrap', gap: '16px' }}>
              <div>
                <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
                  <h3 style={{ fontSize: '1.15rem', fontWeight: 700, margin: 0 }}>
                    Session: {activeSession.session_code}
                  </h3>
                  {getStatusBadge(activeSession.status)}
                </div>
                <div style={{ display: 'flex', gap: '16px', marginTop: '6px', fontSize: '0.8rem', color: 'var(--text-muted)' }}>
                  <span>Auditor: <strong>{activeSession.counted_by || 'Unassigned'}</strong></span>
                  <span>Started: <strong>{new Date(activeSession.created_at).toLocaleString()}</strong></span>
                  {activeSession.approved_by && (
                    <span>Approved By: <strong>{activeSession.approved_by}</strong></span>
                  )}
                  {activeSession.completed_at && (
                    <span>Reconciled: <strong>{new Date(activeSession.completed_at).toLocaleString()}</strong></span>
                  )}
                </div>
                {activeSession.notes && (
                  <p style={{ margin: '6px 0 0 0', fontSize: '0.8rem', color: 'var(--text-muted)', fontStyle: 'italic' }}>
                    Note: {activeSession.notes}
                  </p>
                )}
              </div>

              {/* Action Buttons */}
              <div style={{ display: 'flex', alignItems: 'center', gap: '10px', flexWrap: 'wrap' }}>
                {isSessionEditable && (
                  <>
                    <button
                      className="btn"
                      onClick={() => setIsScannerOpen(!isScannerOpen)}
                      style={{
                        display: 'flex',
                        alignItems: 'center',
                        gap: '6px',
                        background: isScannerOpen ? 'rgba(59, 130, 246, 0.2)' : 'var(--bg-secondary)',
                        borderColor: isScannerOpen ? 'var(--accent)' : 'var(--border)',
                      }}
                    >
                      <Barcode size={16} /> {isScannerOpen ? 'Hide Barcode Scanner' : 'Open Barcode Scanner'}
                    </button>

                    <button
                      className="btn"
                      onClick={handleSaveCounts}
                      disabled={actionLoading}
                      style={{ display: 'flex', alignItems: 'center', gap: '6px' }}
                    >
                      <Save size={16} /> Save Count Sheet
                    </button>

                    <button
                      className="btn"
                      onClick={handleReviewSession}
                      disabled={actionLoading}
                      style={{ display: 'flex', alignItems: 'center', gap: '6px' }}
                    >
                      <FileText size={16} /> Review & Snapshot Live Stock
                    </button>

                    <button
                      className="btn btn-primary"
                      onClick={() => setIsCommitModalOpen(true)}
                      disabled={actionLoading}
                      style={{
                        display: 'flex',
                        alignItems: 'center',
                        gap: '6px',
                        background: 'var(--success)',
                        borderColor: 'var(--success)',
                      }}
                    >
                      <Lock size={16} /> Manager Commit to Ledger
                    </button>

                    <button
                      className="btn"
                      onClick={handleCancelSession}
                      disabled={actionLoading}
                      style={{ color: 'var(--danger)', borderColor: 'rgba(239, 68, 68, 0.4)' }}
                    >
                      Cancel Session
                    </button>
                  </>
                )}

                {activeSession.status === 'COMMITTED' && (
                  <div style={{ display: 'flex', alignItems: 'center', gap: '6px', color: 'var(--success)', fontWeight: 600, fontSize: '0.85rem' }}>
                    <ShieldCheck size={18} /> Reconciled into Immutable Ledger
                  </div>
                )}
              </div>
            </div>

            {/* Embedded Barcode Scanner Drawer when toggled */}
            {isScannerOpen && isSessionEditable && (
              <div style={{ marginTop: '16px', padding: '16px', background: 'var(--bg-secondary)', borderRadius: '8px', border: '1px solid var(--border)' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '12px' }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                    <Barcode size={18} color="var(--accent)" />
                    <span style={{ fontWeight: 600, fontSize: '0.9rem' }}>Live Hardware Barcode Scanning Engine</span>
                  </div>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '8px', fontSize: '0.8rem' }}>
                    <span style={{ color: 'var(--text-muted)' }}>Increment Target:</span>
                    <button
                      onClick={() => setScanIncrementMode('SELLABLE')}
                      style={{
                        padding: '4px 10px',
                        borderRadius: '4px',
                        fontSize: '0.75rem',
                        fontWeight: 600,
                        cursor: 'pointer',
                        border: '1px solid',
                        background: scanIncrementMode === 'SELLABLE' ? 'var(--accent)' : 'transparent',
                        borderColor: scanIncrementMode === 'SELLABLE' ? 'var(--accent)' : 'var(--border)',
                        color: scanIncrementMode === 'SELLABLE' ? '#fff' : 'var(--text-main)',
                      }}
                    >
                      Sellable Shelf (+1)
                    </button>
                    <button
                      onClick={() => setScanIncrementMode('QUARANTINED')}
                      style={{
                        padding: '4px 10px',
                        borderRadius: '4px',
                        fontSize: '0.75rem',
                        fontWeight: 600,
                        cursor: 'pointer',
                        border: '1px solid',
                        background: scanIncrementMode === 'QUARANTINED' ? 'var(--warning)' : 'transparent',
                        borderColor: scanIncrementMode === 'QUARANTINED' ? 'var(--warning)' : 'var(--border)',
                        color: scanIncrementMode === 'QUARANTINED' ? '#000' : 'var(--text-main)',
                      }}
                    >
                      Damaged / Quarantined (+1)
                    </button>
                  </div>
                </div>

                <BarcodeScanner
                  apiBase={apiBase}
                  organizationId={organizationId}
                  storeId={selectedStore.id}
                  onScanSuccess={handleBarcodeScanned}
                  placeholder="Scan product barcode (USB Scanner or type EAN-13)..."
                />
              </div>
            )}
          </div>

          {/* Real-time KPI Stats Cards */}
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: '16px' }}>
            <div className="card" style={{ padding: '16px' }}>
              <div style={{ fontSize: '0.75rem', fontWeight: 600, color: 'var(--text-muted)', textTransform: 'uppercase' }}>
                Items Audited
              </div>
              <div style={{ fontSize: '1.75rem', fontWeight: 800, marginTop: '4px' }}>
                {kpis.total}
              </div>
              <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)', marginTop: '4px' }}>
                Products in store catalog
              </div>
            </div>

            <div className="card" style={{ padding: '16px' }}>
              <div style={{ fontSize: '0.75rem', fontWeight: 600, color: 'var(--text-muted)', textTransform: 'uppercase' }}>
                Discrepancies
              </div>
              <div style={{ fontSize: '1.75rem', fontWeight: 800, marginTop: '4px', color: kpis.discrepancies > 0 ? 'var(--warning)' : 'var(--success)' }}>
                {kpis.discrepancies}
              </div>
              <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)', marginTop: '4px' }}>
                {kpis.discrepancies === 0 ? 'Physical matches ledger' : 'Items with variance'}
              </div>
            </div>

            <div className="card" style={{ padding: '16px' }}>
              <div style={{ fontSize: '0.75rem', fontWeight: 600, color: 'var(--text-muted)', textTransform: 'uppercase' }}>
                Shrinkage Deficit
              </div>
              <div style={{ fontSize: '1.75rem', fontWeight: 800, marginTop: '4px', color: kpis.shrinkageUnits > 0 ? 'var(--danger)' : 'var(--text-main)' }}>
                -{kpis.shrinkageUnits.toFixed(0)} <span style={{ fontSize: '0.9rem', fontWeight: 400 }}>units</span>
              </div>
              <div style={{ fontSize: '0.75rem', color: 'var(--danger)', marginTop: '4px' }}>
                Missing floor inventory
              </div>
            </div>

            <div className="card" style={{ padding: '16px' }}>
              <div style={{ fontSize: '0.75rem', fontWeight: 600, color: 'var(--text-muted)', textTransform: 'uppercase' }}>
                Surplus Units
              </div>
              <div style={{ fontSize: '1.75rem', fontWeight: 800, marginTop: '4px', color: kpis.surplusUnits > 0 ? 'var(--accent)' : 'var(--text-main)' }}>
                +{kpis.surplusUnits.toFixed(0)} <span style={{ fontSize: '0.9rem', fontWeight: 400 }}>units</span>
              </div>
              <div style={{ fontSize: '0.75rem', color: 'var(--accent)', marginTop: '4px' }}>
                Unrecorded floor stock
              </div>
            </div>

            <div className="card" style={{ padding: '16px' }}>
              <div style={{ fontSize: '0.75rem', fontWeight: 600, color: 'var(--text-muted)', textTransform: 'uppercase' }}>
                Ghost Stock Phantoms
              </div>
              <div style={{ fontSize: '1.75rem', fontWeight: 800, marginTop: '4px', color: kpis.ghostCount > 0 ? '#c084fc' : 'var(--text-main)' }}>
                {kpis.ghostCount}
              </div>
              <div style={{ fontSize: '0.75rem', color: '#c084fc', marginTop: '4px' }}>
                System &gt; 0, Count = 0
              </div>
            </div>
          </div>

          {/* Count Sheet Table Card */}
          <div className="card" style={{ padding: '20px' }}>
            {/* Filter Toolbar */}
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '12px', marginBottom: '16px' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '10px', flex: 1, minWidth: '240px' }}>
                <div style={{ position: 'relative', width: '100%', maxWidth: '320px' }}>
                  <Search size={16} style={{ position: 'absolute', left: '10px', top: '50%', transform: 'translateY(-50%)', color: 'var(--text-muted)' }} />
                  <input
                    type="text"
                    placeholder="Search by SKU, Product name, or Barcode..."
                    value={filterQuery}
                    onChange={(e) => setFilterQuery(e.target.value)}
                    style={{
                      width: '100%',
                      padding: '8px 12px 8px 32px',
                      borderRadius: '6px',
                      border: '1px solid var(--border)',
                      background: 'var(--bg-secondary)',
                      color: 'var(--text-main)',
                      fontSize: '0.85rem',
                    }}
                  />
                </div>
              </div>

              {/* Discrepancy Filter Buttons */}
              <div style={{ display: 'flex', alignItems: 'center', gap: '6px', flexWrap: 'wrap' }}>
                {[
                  { id: 'ALL', label: 'All Items' },
                  { id: 'DISCREPANCIES_ONLY', label: `Discrepancies (${kpis.discrepancies})` },
                  { id: 'SHRINKAGE', label: 'Shrinkage' },
                  { id: 'SURPLUS', label: 'Surplus' },
                  { id: 'GHOST', label: `Ghost Stock (${kpis.ghostCount})` },
                  { id: 'MISCLASSIFICATION', label: 'Misclassifications' },
                ].map(tab => (
                  <button
                    key={tab.id}
                    onClick={() => setDiscrepancyFilter(tab.id)}
                    style={{
                      padding: '5px 10px',
                      borderRadius: '6px',
                      fontSize: '0.75rem',
                      fontWeight: 600,
                      cursor: 'pointer',
                      border: '1px solid',
                      background: discrepancyFilter === tab.id ? 'var(--accent)' : 'var(--bg-secondary)',
                      borderColor: discrepancyFilter === tab.id ? 'var(--accent)' : 'var(--border)',
                      color: discrepancyFilter === tab.id ? '#fff' : 'var(--text-muted)',
                    }}
                  >
                    {tab.label}
                  </button>
                ))}
              </div>
            </div>

            {/* Table */}
            <div style={{ overflowX: 'auto' }}>
              <table style={{ width: '100%', borderCollapse: 'collapse', textAlign: 'left', fontSize: '0.85rem' }}>
                <thead>
                  <tr style={{ borderBottom: '2px solid var(--border)', color: 'var(--text-muted)' }}>
                    <th style={{ padding: '10px 12px' }}>Product & Barcode</th>
                    <th style={{ padding: '10px 12px', textAlign: 'right' }}>System Snapshot</th>
                    <th style={{ padding: '10px 12px', textAlign: 'center', width: '220px' }}>
                      Physically Counted
                    </th>
                    <th style={{ padding: '10px 12px', textAlign: 'right' }}>Variance</th>
                    <th style={{ padding: '10px 12px', textAlign: 'center' }}>Classification</th>
                    <th style={{ padding: '10px 12px' }}>Auditor Notes</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredItems.length === 0 ? (
                    <tr>
                      <td colSpan={6} style={{ padding: '24px', textAlign: 'center', color: 'var(--text-muted)' }}>
                        No items match the current filters.
                      </td>
                    </tr>
                  ) : (
                    filteredItems.map(item => {
                      const draft = itemsDraft[item.id] || {
                        counted_sellable: Number(item.counted_sellable),
                        counted_quarantined: Number(item.counted_quarantined),
                        notes: item.notes || '',
                        dirty: false,
                      };
                      const sSell = Number(item.system_sellable);
                      const sQuar = Number(item.system_quarantined);
                      const varSell = draft.counted_sellable - sSell;
                      const varQuar = draft.counted_quarantined - sQuar;
                      const isHighlighted = highlightedProductId === item.product_id;

                      return (
                        <tr
                          key={item.id}
                          style={{
                            borderBottom: '1px solid var(--border)',
                            background: isHighlighted ? 'rgba(59, 130, 246, 0.15)' : draft.dirty ? 'rgba(245, 158, 11, 0.05)' : 'transparent',
                            transition: 'background 0.3s ease',
                          }}
                        >
                          {/* Product Info */}
                          <td style={{ padding: '10px 12px' }}>
                            <div style={{ fontWeight: 600 }}>{item.product_name || 'Unknown Product'}</div>
                            <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)', display: 'flex', gap: '8px', marginTop: '2px' }}>
                              <span>SKU: {item.product_sku || 'N/A'}</span>
                              {item.product_barcode && (
                                <span style={{ fontFamily: 'monospace' }}>🏷️ {item.product_barcode}</span>
                              )}
                            </div>
                          </td>

                          {/* System Snapshot */}
                          <td style={{ padding: '10px 12px', textAlign: 'right', whiteSpace: 'nowrap' }}>
                            <div title="Sellable Shelf Stock">
                              <strong>{sSell.toFixed(0)}</strong> <span style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>sellable</span>
                            </div>
                            {sQuar > 0 && (
                              <div style={{ fontSize: '0.75rem', color: 'var(--warning)' }}>
                                {sQuar.toFixed(0)} quarantined
                              </div>
                            )}
                          </td>

                          {/* Physical Count Inputs */}
                          <td style={{ padding: '10px 12px', textAlign: 'center' }}>
                            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', gap: '8px' }}>
                              {/* Sellable Count Input */}
                              <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center' }}>
                                <label style={{ fontSize: '0.65rem', color: 'var(--text-muted)', marginBottom: '2px' }}>Sellable</label>
                                <input
                                  type="number"
                                  min="0"
                                  step="1"
                                  disabled={!isSessionEditable}
                                  value={draft.counted_sellable}
                                  onChange={(e) => handleQuantityChange(item.id, 'counted_sellable', e.target.value)}
                                  style={{
                                    width: '72px',
                                    padding: '6px 8px',
                                    borderRadius: '4px',
                                    border: '1px solid var(--border)',
                                    background: 'var(--bg-secondary)',
                                    color: 'var(--text-main)',
                                    textAlign: 'center',
                                    fontSize: '0.85rem',
                                    fontWeight: 600,
                                  }}
                                />
                              </div>

                              {/* Quarantined Count Input */}
                              <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center' }}>
                                <label style={{ fontSize: '0.65rem', color: 'var(--text-muted)', marginBottom: '2px' }}>Damaged</label>
                                <input
                                  type="number"
                                  min="0"
                                  step="1"
                                  disabled={!isSessionEditable}
                                  value={draft.counted_quarantined}
                                  onChange={(e) => handleQuantityChange(item.id, 'counted_quarantined', e.target.value)}
                                  style={{
                                    width: '64px',
                                    padding: '6px 8px',
                                    borderRadius: '4px',
                                    border: '1px solid var(--border)',
                                    background: 'var(--bg-secondary)',
                                    color: 'var(--text-main)',
                                    textAlign: 'center',
                                    fontSize: '0.85rem',
                                    fontWeight: 500,
                                  }}
                                />
                              </div>
                            </div>
                          </td>

                          {/* Variance */}
                          <td style={{ padding: '10px 12px', textAlign: 'right', whiteSpace: 'nowrap' }}>
                            <div>
                              <span style={{
                                fontWeight: 700,
                                color: varSell > 0 ? 'var(--accent)' : varSell < 0 ? 'var(--danger)' : 'var(--text-muted)',
                              }}>
                                {varSell > 0 ? `+${varSell.toFixed(0)}` : varSell.toFixed(0)}
                              </span>
                              <span style={{ fontSize: '0.75rem', color: 'var(--text-muted)', marginLeft: '4px' }}>sell</span>
                            </div>
                            {varQuar !== 0 && (
                              <div style={{ fontSize: '0.75rem', color: varQuar > 0 ? 'var(--accent)' : 'var(--danger)' }}>
                                {varQuar > 0 ? `+${varQuar.toFixed(0)}` : varQuar.toFixed(0)} quar
                              </div>
                            )}
                          </td>

                          {/* Discrepancy Classification Badge */}
                          <td style={{ padding: '10px 12px', textAlign: 'center' }}>
                            {renderDiscrepancyBadge(item)}
                          </td>

                          {/* Notes */}
                          <td style={{ padding: '10px 12px' }}>
                            <input
                              type="text"
                              disabled={!isSessionEditable}
                              placeholder="Auditor notes..."
                              value={draft.notes}
                              onChange={(e) => {
                                const val = e.target.value;
                                setItemsDraft(prev => ({
                                  ...prev,
                                  [item.id]: {
                                    ...prev[item.id],
                                    notes: val,
                                    dirty: true,
                                  }
                                }));
                              }}
                              style={{
                                width: '100%',
                                minWidth: '130px',
                                padding: '4px 8px',
                                borderRadius: '4px',
                                border: '1px solid var(--border)',
                                background: 'transparent',
                                color: 'var(--text-main)',
                                fontSize: '0.8rem',
                              }}
                            />
                          </td>
                        </tr>
                      );
                    })
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </>
      ) : (
        <div className="card" style={{ padding: '48px 24px', textAlign: 'center' }}>
          <ClipboardCheck size={48} color="var(--accent)" style={{ margin: '0 auto 16px auto' }} />
          <h3 style={{ fontSize: '1.25rem', fontWeight: 700, marginBottom: '8px' }}>
            No Stock Count Session Selected
          </h3>
          <p style={{ color: 'var(--text-muted)', maxWidth: '480px', margin: '0 auto 20px auto', fontSize: '0.9rem' }}>
            Initiate a physical floor count audit to snapshot system ledger balances, verify physical inventory via barcode scanning, and record reconciliation adjustments.
          </p>
          <button
            className="btn btn-primary"
            onClick={() => setIsNewSessionModalOpen(true)}
            style={{ display: 'inline-flex', alignItems: 'center', gap: '8px' }}
          >
            <Plus size={16} /> Start New Count Session
          </button>
        </div>
      )}

      {/* MODAL: Start New Count Session */}
      {isNewSessionModalOpen && (
        <div style={{
          position: 'fixed',
          inset: 0,
          background: 'rgba(0,0,0,0.6)',
          backdropFilter: 'blur(3px)',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          zIndex: 1000,
          padding: '20px',
        }}>
          <div className="card" style={{ maxWidth: '480px', width: '100%', padding: '24px' }}>
            <h3 style={{ fontSize: '1.2rem', fontWeight: 700, margin: '0 0 12px 0', display: 'flex', alignItems: 'center', gap: '8px' }}>
              <Play size={20} color="var(--accent)" />
              Initiate Stock Count Session
            </h3>
            <p style={{ fontSize: '0.85rem', color: 'var(--text-muted)', marginBottom: '20px' }}>
              Store: <strong>{selectedStore ? selectedStore.name : 'Unknown Store'}</strong>. All active products will be snapshotted with current ledger balances.
            </p>

            <div style={{ display: 'flex', flexDirection: 'column', gap: '14px' }}>
              <div>
                <label style={{ display: 'block', fontSize: '0.8rem', fontWeight: 600, marginBottom: '6px' }}>
                  Count Auditor Name
                </label>
                <input
                  type="text"
                  value={newAuditorName}
                  onChange={(e) => setNewAuditorName(e.target.value)}
                  placeholder="e.g. Inventory Lead Alex"
                  style={{
                    width: '100%',
                    padding: '8px 12px',
                    borderRadius: '6px',
                    border: '1px solid var(--border)',
                    background: 'var(--bg-secondary)',
                    color: 'var(--text-main)',
                    fontSize: '0.85rem',
                  }}
                />
              </div>

              <div>
                <label style={{ display: 'block', fontSize: '0.8rem', fontWeight: 600, marginBottom: '6px' }}>
                  Audit Purpose / Notes (Optional)
                </label>
                <textarea
                  rows={3}
                  value={newSessionNotes}
                  onChange={(e) => setNewSessionNotes(e.target.value)}
                  placeholder="e.g. End of Month Full Floor Cycle Count..."
                  style={{
                    width: '100%',
                    padding: '8px 12px',
                    borderRadius: '6px',
                    border: '1px solid var(--border)',
                    background: 'var(--bg-secondary)',
                    color: 'var(--text-main)',
                    fontSize: '0.85rem',
                    resize: 'vertical',
                  }}
                />
              </div>
            </div>

            <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '10px', marginTop: '24px' }}>
              <button
                className="btn"
                onClick={() => setIsNewSessionModalOpen(false)}
                disabled={actionLoading}
              >
                Cancel
              </button>
              <button
                className="btn btn-primary"
                onClick={handleCreateSession}
                disabled={actionLoading}
                style={{ display: 'flex', alignItems: 'center', gap: '6px' }}
              >
                <Play size={16} /> Begin Count Session
              </button>
            </div>
          </div>
        </div>
      )}

      {/* MODAL: Manager Ledger Commit Approval */}
      {isCommitModalOpen && activeSession && (
        <div style={{
          position: 'fixed',
          inset: 0,
          background: 'rgba(0,0,0,0.6)',
          backdropFilter: 'blur(3px)',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          zIndex: 1000,
          padding: '20px',
        }}>
          <div className="card" style={{ maxWidth: '520px', width: '100%', padding: '24px' }}>
            <h3 style={{ fontSize: '1.2rem', fontWeight: 700, margin: '0 0 12px 0', display: 'flex', alignItems: 'center', gap: '8px' }}>
              <UserCheck size={20} color="var(--success)" />
              Manager Audit Reconciliation & Ledger Commit
            </h3>
            <p style={{ fontSize: '0.85rem', color: 'var(--text-muted)', marginBottom: '16px' }}>
              Committing session <strong>{activeSession.session_code}</strong> will permanently post double-entry ledger adjustment movements (<code style={{ color: 'var(--accent)' }}>PHYSICAL_COUNT_ADJUSTMENT</code>) to bring system inventory into exact agreement with the physical floor counts.
            </p>

            {/* Reconciliation Discrepancy Summary Box */}
            <div style={{ padding: '14px', background: 'var(--bg-secondary)', borderRadius: '8px', border: '1px solid var(--border)', marginBottom: '16px' }}>
              <div style={{ fontSize: '0.8rem', fontWeight: 600, marginBottom: '8px', color: 'var(--text-main)' }}>
                Ledger Adjustments to be Applied:
              </div>
              <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.8rem', marginBottom: '4px' }}>
                <span style={{ color: 'var(--text-muted)' }}>Shrinkage Write-offs:</span>
                <span style={{ fontWeight: 700, color: 'var(--danger)' }}>-{kpis.shrinkageUnits.toFixed(0)} units</span>
              </div>
              <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.8rem', marginBottom: '4px' }}>
                <span style={{ color: 'var(--text-muted)' }}>Surplus Inventory Postings:</span>
                <span style={{ fontWeight: 700, color: 'var(--accent)' }}>+{kpis.surplusUnits.toFixed(0)} units</span>
              </div>
              <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.8rem' }}>
                <span style={{ color: 'var(--text-muted)' }}>Ghost Stock Phantoms Resolved:</span>
                <span style={{ fontWeight: 700, color: '#c084fc' }}>{kpis.ghostCount} items</span>
              </div>
            </div>

            <div style={{ display: 'flex', flexDirection: 'column', gap: '14px' }}>
              <div>
                <label style={{ display: 'block', fontSize: '0.8rem', fontWeight: 600, marginBottom: '6px' }}>
                  Authorizing Manager Name
                </label>
                <input
                  type="text"
                  value={approverName}
                  onChange={(e) => setApproverName(e.target.value)}
                  placeholder="e.g. Store Manager Priya"
                  style={{
                    width: '100%',
                    padding: '8px 12px',
                    borderRadius: '6px',
                    border: '1px solid var(--border)',
                    background: 'var(--bg-secondary)',
                    color: 'var(--text-main)',
                    fontSize: '0.85rem',
                  }}
                />
              </div>

              <div>
                <label style={{ display: 'block', fontSize: '0.8rem', fontWeight: 600, marginBottom: '6px' }}>
                  Approval Audit Trail Notes (Optional)
                </label>
                <textarea
                  rows={2}
                  value={approvalNotes}
                  onChange={(e) => setApprovalNotes(e.target.value)}
                  placeholder="e.g. Verified shrinkage against security logs and stock write-off authority..."
                  style={{
                    width: '100%',
                    padding: '8px 12px',
                    borderRadius: '6px',
                    border: '1px solid var(--border)',
                    background: 'var(--bg-secondary)',
                    color: 'var(--text-main)',
                    fontSize: '0.85rem',
                    resize: 'vertical',
                  }}
                />
              </div>
            </div>

            <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '10px', marginTop: '24px' }}>
              <button
                className="btn"
                onClick={() => setIsCommitModalOpen(false)}
                disabled={actionLoading}
              >
                Back
              </button>
              <button
                className="btn btn-primary"
                onClick={handleCommitSession}
                disabled={actionLoading}
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: '6px',
                  background: 'var(--success)',
                  borderColor: 'var(--success)',
                }}
              >
                <ShieldCheck size={16} /> Authorize & Commit to Ledger
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
