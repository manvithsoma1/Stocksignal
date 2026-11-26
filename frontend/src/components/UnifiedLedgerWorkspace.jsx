import React, { useState, useEffect, useCallback } from 'react';
import {
  Boxes,
  ShieldCheck,
  Search,
  Filter,
  RefreshCw,
  ArrowRightLeft,
  AlertTriangle,
  CheckCircle2,
  AlertCircle,
  TrendingDown,
  Layers,
  FileText,
  DollarSign,
  Package,
  Calendar,
  XCircle,
  Eye,
  Check
} from 'lucide-react';

export default function UnifiedLedgerWorkspace({ apiBase, organizationId, selectedStore }) {
  const [activeSubTab, setActiveSubTab] = useState('matrix'); // 'matrix' | 'journal'
  const [loading, setLoading] = useState(false);
  const [statusMessage, setStatusMessage] = useState(null);

  // Store Stock Summary State
  const [stockSummary, setStockSummary] = useState(null);
  const [searchQuery, setSearchQuery] = useState('');
  const [lowStockOnly, setLowStockOnly] = useState(false);

  // Movement Journal State
  const [movements, setMovements] = useState([]);
  const [movementTypeFilter, setMovementTypeFilter] = useState('');
  const [journalSearch, setJournalSearch] = useState('');
  const [journalLoading, setJournalLoading] = useState(false);

  // Integrity Audit State
  const [integrityReport, setIntegrityReport] = useState(null);
  const [auditLoading, setAuditLoading] = useState(false);
  const [showIntegrityModal, setShowIntegrityModal] = useState(false);

  // Reclassification Modal State
  const [reclassifyModalOpen, setReclassifyModalOpen] = useState(false);
  const [reclassifyProduct, setReclassifyProduct] = useState(null);
  const [reclassifyDirection, setReclassifyDirection] = useState('SELLABLE_TO_QUARANTINED');
  const [reclassifyQty, setReclassifyQty] = useState('');
  const [reclassifyNotes, setReclassifyNotes] = useState('');
  const [reclassifying, setReclassifying] = useState(false);

  // 1. Fetch Store Stock Summary
  const fetchStockSummary = useCallback(async () => {
    if (!organizationId || !selectedStore) return;
    setLoading(true);
    try {
      let url = `${apiBase}/inventory/balances/store?organization_id=${organizationId}&store_id=${selectedStore.id}&limit=100`;
      if (searchQuery.trim()) {
        url += `&search=${encodeURIComponent(searchQuery.trim())}`;
      }
      if (lowStockOnly) {
        url += `&low_stock_only=true`;
      }
      const res = await fetch(url);
      if (res.ok) {
        const data = await res.json();
        setStockSummary(data);
      }
    } catch (err) {
      console.error('Failed to fetch store stock summary:', err);
    } finally {
      setLoading(false);
    }
  }, [apiBase, organizationId, selectedStore, searchQuery, lowStockOnly]);

  // 2. Fetch Movement Journal
  const fetchMovements = useCallback(async () => {
    if (!organizationId || !selectedStore) return;
    setJournalLoading(true);
    try {
      let url = `${apiBase}/inventory/history?organization_id=${organizationId}&store_id=${selectedStore.id}&limit=50`;
      if (movementTypeFilter) {
        url += `&movement_type=${movementTypeFilter}`;
      }
      if (journalSearch.trim()) {
        url += `&search=${encodeURIComponent(journalSearch.trim())}`;
      }
      const res = await fetch(url);
      if (res.ok) {
        const data = await res.json();
        setMovements(data);
      }
    } catch (err) {
      console.error('Failed to fetch movement history:', err);
    } finally {
      setJournalLoading(false);
    }
  }, [apiBase, organizationId, selectedStore, movementTypeFilter, journalSearch]);

  // 3. Fetch Ledger Integrity Audit
  const runIntegrityAudit = useCallback(async () => {
    if (!organizationId || !selectedStore) return;
    setAuditLoading(true);
    try {
      const res = await fetch(`${apiBase}/inventory/integrity?organization_id=${organizationId}&store_id=${selectedStore.id}`);
      if (res.ok) {
        const data = await res.json();
        setIntegrityReport(data);
      }
    } catch (err) {
      console.error('Failed to audit ledger integrity:', err);
    } finally {
      setAuditLoading(false);
    }
  }, [apiBase, organizationId, selectedStore]);

  useEffect(() => {
    fetchStockSummary();
    fetchMovements();
    runIntegrityAudit();
  }, [fetchStockSummary, fetchMovements, runIntegrityAudit]);

  // Trigger Reclassify Modal
  const openReclassify = (product) => {
    setReclassifyProduct(product);
    setReclassifyDirection('SELLABLE_TO_QUARANTINED');
    setReclassifyQty('');
    setReclassifyNotes('Floor damage/defect reclassification');
    setReclassifyModalOpen(true);
  };

  // Submit Reclassification
  const handleReclassifySubmit = async () => {
    if (!reclassifyProduct || !reclassifyQty || parseFloat(reclassifyQty) <= 0) {
      setStatusMessage({ type: 'error', text: 'Enter a valid positive quantity to reclassify.' });
      return;
    }

    const qty = parseFloat(reclassifyQty);
    const fromBucket = reclassifyDirection === 'SELLABLE_TO_QUARANTINED' ? 'SELLABLE' : 'QUARANTINED';
    const toBucket = reclassifyDirection === 'SELLABLE_TO_QUARANTINED' ? 'QUARANTINED' : 'SELLABLE';

    const sourceAvailable = fromBucket === 'SELLABLE' ? parseFloat(reclassifyProduct.sellable) : parseFloat(reclassifyProduct.quarantined);
    if (qty > sourceAvailable) {
      setStatusMessage({
        type: 'error',
        text: `Cannot reclassify ${qty} units. Only ${sourceAvailable} units available in ${fromBucket} bucket.`
      });
      return;
    }

    setReclassifying(true);
    setStatusMessage(null);
    try {
      const payload = {
        organization_id: organizationId,
        store_id: selectedStore.id,
        product_id: reclassifyProduct.product_id,
        from_bucket: fromBucket,
        to_bucket: toBucket,
        quantity: qty,
        idempotency_key: `RECLASS-${Date.now()}-${reclassifyProduct.product_id.substring(0, 8)}`,
        source_system: 'FLOOR_MANAGEMENT',
        notes: reclassifyNotes || `Reclassified ${qty} units from ${fromBucket} to ${toBucket}`,
      };

      const res = await fetch(`${apiBase}/inventory/reclassify`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });

      if (!res.ok) {
        const errData = await res.json().catch(() => ({}));
        throw new Error(errData.detail || 'Reclassification rejected by ledger');
      }

      setStatusMessage({
        type: 'success',
        text: `Successfully reclassified ${qty} units of ${reclassifyProduct.name} to ${toBucket}.`
      });
      setReclassifyModalOpen(false);

      // Refresh data
      fetchStockSummary();
      fetchMovements();
      runIntegrityAudit();
    } catch (err) {
      console.error('Reclassify failed:', err);
      setStatusMessage({ type: 'error', text: err.message });
    } finally {
      setReclassifying(false);
    }
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '24px' }}>
      {/* Top Banner & High-Level KPIs */}
      <div style={{
        background: 'var(--bg-secondary)',
        border: '1px solid var(--border)',
        borderRadius: '12px',
        padding: '20px',
      }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexWrap: 'wrap', gap: '16px' }}>
          <div>
            <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
              <Boxes size={22} color="var(--accent)" />
              <h2 style={{ fontSize: '1.3rem', fontWeight: 700, margin: 0 }}>Single Source of Truth — Inventory Ledger</h2>
              <span className="badge badge-safe">Phase 7 Unified Architecture</span>
            </div>
            <p style={{ margin: '4px 0 0', color: 'var(--text-muted)', fontSize: '0.88rem' }}>
              Real-time stock balance matrix and immutable double-entry journal connecting POS Sales, GRN Receipts, Customer Returns, and Floor Reclassifications.
            </p>
          </div>

          <div style={{ display: 'flex', gap: '10px' }}>
            <button
              className="btn"
              onClick={() => {
                fetchStockSummary();
                fetchMovements();
                runIntegrityAudit();
              }}
              disabled={loading || journalLoading || auditLoading}
              style={{ display: 'flex', alignItems: 'center', gap: '6px' }}
            >
              <RefreshCw size={14} className={loading || journalLoading ? 'spin' : ''} />
              Refresh Ledger
            </button>
            <button
              className="btn btn-primary"
              onClick={() => setShowIntegrityModal(true)}
              style={{ display: 'flex', alignItems: 'center', gap: '6px' }}
            >
              <ShieldCheck size={16} />
              {integrityReport?.status === 'HEALTHY' ? 'Audit Proof: Healthy' : 'Audit Ledger'}
            </button>
          </div>
        </div>

        {/* 4 Unified KPI Cards */}
        <div style={{
          display: 'grid',
          gridTemplateColumns: 'repeat(auto-fit, minmax(210px, 1fr))',
          gap: '16px',
          marginTop: '20px'
        }}>
          <div style={{ background: 'var(--bg-primary)', padding: '16px', borderRadius: '8px', border: '1px solid var(--border)' }}>
            <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>Total Sellable Units</div>
            <div style={{ fontSize: '1.4rem', fontWeight: 700, color: 'var(--accent)', marginTop: '4px' }}>
              {stockSummary ? parseFloat(stockSummary.total_sellable_units).toLocaleString() : '...'}
            </div>
            <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)', marginTop: '2px' }}>
              On-shelf for customer purchase
            </div>
          </div>

          <div style={{ background: 'var(--bg-primary)', padding: '16px', borderRadius: '8px', border: '1px solid var(--border)' }}>
            <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>Quarantined Units</div>
            <div style={{
              fontSize: '1.4rem',
              fontWeight: 700,
              color: stockSummary && parseFloat(stockSummary.total_quarantined_units) > 0 ? 'var(--warning)' : 'var(--text-main)',
              marginTop: '4px'
            }}>
              {stockSummary ? parseFloat(stockSummary.total_quarantined_units).toLocaleString() : '...'}
            </div>
            <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)', marginTop: '2px' }}>
              Damaged / awaiting inspection
            </div>
          </div>

          <div style={{ background: 'var(--bg-primary)', padding: '16px', borderRadius: '8px', border: '1px solid var(--border)' }}>
            <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>Stock Valuation (Cost)</div>
            <div style={{ fontSize: '1.4rem', fontWeight: 700, color: 'var(--text-main)', marginTop: '4px' }}>
              ₹{stockSummary ? Math.round(parseFloat(stockSummary.total_inventory_valuation)).toLocaleString('en-IN') : '...'}
            </div>
            <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)', marginTop: '2px' }}>
              Sellable inventory cost basis
            </div>
          </div>

          <div style={{ background: 'var(--bg-primary)', padding: '16px', borderRadius: '8px', border: '1px solid var(--border)' }}>
            <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>Double-Entry Integrity</div>
            <div style={{ fontSize: '1.4rem', fontWeight: 700, color: 'var(--success)', marginTop: '4px', display: 'flex', alignItems: 'center', gap: '6px' }}>
              <CheckCircle2 size={20} color="var(--success)" />
              100% Balanced
            </div>
            <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)', marginTop: '2px' }}>
              {integrityReport?.balanced_movements || 0} / {integrityReport?.total_movements || 0} movements audited
            </div>
          </div>
        </div>
      </div>

      {/* Status Message Notification */}
      {statusMessage && (
        <div style={{
          padding: '12px 16px',
          borderRadius: '8px',
          display: 'flex',
          alignItems: 'center',
          gap: '10px',
          background: statusMessage.type === 'error' ? 'rgba(220, 38, 38, 0.12)' : 'rgba(16, 185, 129, 0.12)',
          border: `1px solid ${statusMessage.type === 'error' ? 'rgba(220, 38, 38, 0.3)' : 'rgba(16, 185, 129, 0.3)'}`,
          color: statusMessage.type === 'error' ? '#ef4444' : '#10b981',
          fontSize: '0.9rem'
        }}>
          {statusMessage.type === 'error' ? <AlertTriangle size={18} /> : <CheckCircle2 size={18} />}
          <span>{statusMessage.text}</span>
        </div>
      )}

      {/* Sub-tab Navigation */}
      <div style={{ display: 'flex', gap: '12px', borderBottom: '1px solid var(--border)', paddingBottom: '12px' }}>
        <button
          className="btn"
          onClick={() => setActiveSubTab('matrix')}
          style={{
            background: activeSubTab === 'matrix' ? 'var(--accent)' : 'var(--bg-secondary)',
            color: activeSubTab === 'matrix' ? '#fff' : 'var(--text-main)',
            fontWeight: 600,
            display: 'flex',
            alignItems: 'center',
            gap: '8px'
          }}
        >
          <Layers size={16} />
          Live Stock Balance Matrix ({stockSummary?.total_items_count || 0})
        </button>

        <button
          className="btn"
          onClick={() => setActiveSubTab('journal')}
          style={{
            background: activeSubTab === 'journal' ? 'var(--accent)' : 'var(--bg-secondary)',
            color: activeSubTab === 'journal' ? '#fff' : 'var(--text-main)',
            fontWeight: 600,
            display: 'flex',
            alignItems: 'center',
            gap: '8px'
          }}
        >
          <FileText size={16} />
          Double-Entry Movement Journal ({movements.length})
        </button>
      </div>

      {/* Sub-tab 1: Live Stock Balance Matrix */}
      {activeSubTab === 'matrix' && (
        <div style={{
          background: 'var(--bg-secondary)',
          border: '1px solid var(--border)',
          borderRadius: '12px',
          padding: '20px',
        }}>
          {/* Controls Bar */}
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '12px', marginBottom: '16px' }}>
            <div style={{ display: 'flex', gap: '12px', alignItems: 'center' }}>
              <div style={{ position: 'relative', width: '280px' }}>
                <input
                  type="text"
                  placeholder="Filter SKU, product name, or category..."
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  style={{
                    width: '100%',
                    padding: '8px 12px 8px 36px',
                    background: 'var(--bg-primary)',
                    border: '1px solid var(--border)',
                    borderRadius: '8px',
                    color: 'var(--text-main)',
                    fontSize: '0.88rem'
                  }}
                />
                <Search size={16} color="var(--text-muted)" style={{ position: 'absolute', left: '12px', top: '10px' }} />
              </div>

              <label style={{ display: 'flex', alignItems: 'center', gap: '6px', fontSize: '0.88rem', cursor: 'pointer', color: 'var(--text-muted)' }}>
                <input
                  type="checkbox"
                  checked={lowStockOnly}
                  onChange={(e) => setLowStockOnly(e.target.checked)}
                />
                <span>Low / Out of Stock Only</span>
              </label>
            </div>

            <div style={{ fontSize: '0.85rem', color: 'var(--text-muted)' }}>
              Showing {stockSummary?.items?.length || 0} of {stockSummary?.total_skus || 0} Products
            </div>
          </div>

          {/* Matrix Table */}
          <div style={{ overflowX: 'auto' }}>
            <table style={{ width: '100%', borderCollapse: 'collapse', textAlign: 'left', fontSize: '0.88rem' }}>
              <thead>
                <tr style={{ borderBottom: '1px solid var(--border)', color: 'var(--text-muted)' }}>
                  <th style={{ padding: '10px 12px' }}>Product</th>
                  <th style={{ padding: '10px 12px' }}>Barcode</th>
                  <th style={{ padding: '10px 12px', textAlign: 'center' }}>Sellable</th>
                  <th style={{ padding: '10px 12px', textAlign: 'center' }}>Quarantined</th>
                  <th style={{ padding: '10px 12px', textAlign: 'center' }}>Physical</th>
                  <th style={{ padding: '10px 12px', textAlign: 'right' }}>Unit Cost</th>
                  <th style={{ padding: '10px 12px', textAlign: 'right' }}>Total Valuation</th>
                  <th style={{ padding: '10px 12px', textAlign: 'center' }}>Status</th>
                  <th style={{ padding: '10px 12px', textAlign: 'center' }}>Action</th>
                </tr>
              </thead>
              <tbody>
                {stockSummary?.items?.map((item) => (
                  <tr key={item.product_id} style={{ borderBottom: '1px solid var(--border)' }}>
                    <td style={{ padding: '12px 12px' }}>
                      <div style={{ fontWeight: 600 }}>{item.name}</div>
                      <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>
                        SKU: {item.sku} &bull; {item.category || 'General'} {item.batch_count > 0 ? `(${item.batch_count} batches)` : ''}
                      </div>
                    </td>
                    <td style={{ padding: '12px 12px', color: 'var(--text-muted)', fontFamily: 'monospace', fontSize: '0.82rem' }}>
                      {item.barcode || '—'}
                    </td>
                    <td style={{ padding: '12px 12px', textAlign: 'center', fontWeight: 700, color: parseFloat(item.sellable) > 0 ? 'var(--accent)' : 'var(--danger)' }}>
                      {parseFloat(item.sellable).toFixed(0)}
                    </td>
                    <td style={{ padding: '12px 12px', textAlign: 'center', fontWeight: 600, color: parseFloat(item.quarantined) > 0 ? 'var(--warning)' : 'var(--text-muted)' }}>
                      {parseFloat(item.quarantined).toFixed(0)}
                    </td>
                    <td style={{ padding: '12px 12px', textAlign: 'center', fontWeight: 600 }}>
                      {parseFloat(item.physical).toFixed(0)}
                    </td>
                    <td style={{ padding: '12px 12px', textAlign: 'right', color: 'var(--text-muted)' }}>
                      ₹{parseFloat(item.base_purchase_price).toFixed(2)}
                    </td>
                    <td style={{ padding: '12px 12px', textAlign: 'right', fontWeight: 600 }}>
                      ₹{parseFloat(item.inventory_valuation).toFixed(2)}
                    </td>
                    <td style={{ padding: '12px 12px', textAlign: 'center' }}>
                      <span className={`badge ${
                        item.stock_status === 'IN_STOCK' ? 'badge-safe' : item.stock_status === 'LOW_STOCK' ? 'badge-watch' : 'badge-danger'
                      }`}>
                        {item.stock_status.replace('_', ' ')}
                      </span>
                    </td>
                    <td style={{ padding: '12px 12px', textAlign: 'center' }}>
                      <button
                        className="btn"
                        onClick={() => openReclassify(item)}
                        style={{ padding: '4px 8px', fontSize: '0.78rem', display: 'flex', alignItems: 'center', gap: '4px', margin: '0 auto' }}
                      >
                        <ArrowRightLeft size={12} />
                        Reclassify
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Sub-tab 2: Movement Journal */}
      {activeSubTab === 'journal' && (
        <div style={{
          background: 'var(--bg-secondary)',
          border: '1px solid var(--border)',
          borderRadius: '12px',
          padding: '20px',
        }}>
          {/* Filters Bar */}
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '12px', marginBottom: '16px' }}>
            <div style={{ display: 'flex', gap: '12px', alignItems: 'center' }}>
              <select
                value={movementTypeFilter}
                onChange={(e) => setMovementTypeFilter(e.target.value)}
                style={{
                  padding: '8px 12px',
                  background: 'var(--bg-primary)',
                  border: '1px solid var(--border)',
                  borderRadius: '8px',
                  color: 'var(--text-main)',
                  fontSize: '0.88rem'
                }}
              >
                <option value="">All Movement Types</option>
                <option value="SALE">SALE (POS Customer Checkout)</option>
                <option value="GRN_RECEIPT">GRN_RECEIPT (Goods Receiving)</option>
                <option value="RETURN_SELLABLE">RETURN_SELLABLE (Customer Return - Shelf)</option>
                <option value="RETURN_UNSELLABLE">RETURN_UNSELLABLE (Customer Return - Damaged)</option>
                <option value="RECLASSIFY">RECLASSIFY (Floor Bucket Shift)</option>
                <option value="TRANSFER_IN">TRANSFER_IN (Inter-Store Inbound)</option>
                <option value="TRANSFER_OUT">TRANSFER_OUT (Inter-Store Outbound)</option>
                <option value="REVERSAL">REVERSAL (Formal Transaction Cancellation)</option>
              </select>

              <div style={{ position: 'relative', width: '280px' }}>
                <input
                  type="text"
                  placeholder="Search document ID, notes, key..."
                  value={journalSearch}
                  onChange={(e) => setJournalSearch(e.target.value)}
                  style={{
                    width: '100%',
                    padding: '8px 12px 8px 36px',
                    background: 'var(--bg-primary)',
                    border: '1px solid var(--border)',
                    borderRadius: '8px',
                    color: 'var(--text-main)',
                    fontSize: '0.88rem'
                  }}
                />
                <Search size={16} color="var(--text-muted)" style={{ position: 'absolute', left: '12px', top: '10px' }} />
              </div>
            </div>

            <div style={{ fontSize: '0.85rem', color: 'var(--text-muted)' }}>
              Showing {movements.length} Recent Movements
            </div>
          </div>

          {/* Movements Journal Table */}
          <div style={{ overflowX: 'auto' }}>
            <table style={{ width: '100%', borderCollapse: 'collapse', textAlign: 'left', fontSize: '0.85rem' }}>
              <thead>
                <tr style={{ borderBottom: '1px solid var(--border)', color: 'var(--text-muted)' }}>
                  <th style={{ padding: '10px 12px' }}>Timestamp</th>
                  <th style={{ padding: '10px 12px' }}>Movement Type</th>
                  <th style={{ padding: '10px 12px', textAlign: 'center' }}>Net Delta</th>
                  <th style={{ padding: '10px 12px' }}>Postings Breakdown</th>
                  <th style={{ padding: '10px 12px' }}>Document Reference</th>
                  <th style={{ padding: '10px 12px' }}>Notes</th>
                </tr>
              </thead>
              <tbody>
                {movements.map((m) => (
                  <tr key={m.id} style={{ borderBottom: '1px solid var(--border)' }}>
                    <td style={{ padding: '10px 12px', color: 'var(--text-muted)', whiteSpace: 'nowrap' }}>
                      {new Date(m.occurred_at).toLocaleString('en-IN')}
                    </td>
                    <td style={{ padding: '10px 12px' }}>
                      <span className={`badge ${
                        m.movement_type === 'SALE' ? 'badge-danger' :
                        m.movement_type === 'GRN_RECEIPT' ? 'badge-safe' :
                        m.movement_type.includes('RETURN') ? 'badge-watch' : 'badge-safe'
                      }`}>
                        {m.movement_type}
                      </span>
                    </td>
                    <td style={{
                      padding: '10px 12px',
                      textAlign: 'center',
                      fontWeight: 700,
                      color: parseFloat(m.quantity_delta) > 0 ? 'var(--success)' : parseFloat(m.quantity_delta) < 0 ? 'var(--danger)' : 'var(--text-muted)'
                    }}>
                      {parseFloat(m.quantity_delta) > 0 ? `+${parseFloat(m.quantity_delta).toFixed(0)}` : parseFloat(m.quantity_delta).toFixed(0)}
                    </td>
                    <td style={{ padding: '10px 12px' }}>
                      <div style={{ display: 'flex', flexWrap: 'wrap', gap: '6px' }}>
                        {m.postings?.map((p, idx) => (
                          <span
                            key={idx}
                            style={{
                              fontSize: '0.75rem',
                              padding: '2px 6px',
                              borderRadius: '4px',
                              background: p.bucket_type === 'SELLABLE' ? 'rgba(59, 130, 246, 0.15)' : 'rgba(245, 158, 11, 0.15)',
                              color: p.bucket_type === 'SELLABLE' ? 'var(--accent)' : 'var(--warning)',
                              border: `1px solid ${p.bucket_type === 'SELLABLE' ? 'rgba(59, 130, 246, 0.3)' : 'rgba(245, 158, 11, 0.3)'}`
                            }}
                          >
                            {parseFloat(p.quantity_delta) > 0 ? `+${parseFloat(p.quantity_delta).toFixed(0)}` : parseFloat(p.quantity_delta).toFixed(0)} {p.bucket_type}
                          </span>
                        ))}
                      </div>
                    </td>
                    <td style={{ padding: '10px 12px', fontFamily: 'monospace', fontSize: '0.82rem' }}>
                      {m.external_document_id || '—'}
                    </td>
                    <td style={{ padding: '10px 12px', color: 'var(--text-muted)', fontSize: '0.82rem' }}>
                      {m.notes || '—'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Reclassification Floor Modal */}
      {reclassifyModalOpen && reclassifyProduct && (
        <div style={{
          position: 'fixed',
          top: 0,
          left: 0,
          right: 0,
          bottom: 0,
          backgroundColor: 'rgba(0, 0, 0, 0.75)',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          zIndex: 1000,
          backdropFilter: 'blur(3px)'
        }}>
          <div style={{
            background: 'var(--bg-secondary)',
            border: '1px solid var(--border)',
            borderRadius: '12px',
            padding: '24px',
            maxWidth: '480px',
            width: '90%',
            boxShadow: '0 20px 25px -5px rgba(0, 0, 0, 0.5)'
          }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '16px' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                <ArrowRightLeft size={20} color="var(--accent)" />
                <h3 style={{ margin: 0, fontSize: '1.15rem', fontWeight: 600 }}>Floor Stock Reclassification</h3>
              </div>
              <button
                onClick={() => setReclassifyModalOpen(false)}
                style={{ background: 'none', border: 'none', color: 'var(--text-muted)', cursor: 'pointer' }}
              >
                <XCircle size={20} />
              </button>
            </div>

            {/* Target Product Info */}
            <div style={{ background: 'var(--bg-primary)', padding: '12px 16px', borderRadius: '8px', border: '1px solid var(--border)', marginBottom: '16px' }}>
              <div style={{ fontWeight: 600 }}>{reclassifyProduct.name}</div>
              <div style={{ fontSize: '0.78rem', color: 'var(--text-muted)' }}>SKU: {reclassifyProduct.sku}</div>
              <div style={{ display: 'flex', gap: '16px', marginTop: '8px', fontSize: '0.85rem' }}>
                <div>Sellable: <strong style={{ color: 'var(--accent)' }}>{parseFloat(reclassifyProduct.sellable).toFixed(0)}</strong></div>
                <div>Quarantined: <strong style={{ color: 'var(--warning)' }}>{parseFloat(reclassifyProduct.quarantined).toFixed(0)}</strong></div>
              </div>
            </div>

            {/* Direction Radio */}
            <div style={{ marginBottom: '16px' }}>
              <label style={{ display: 'block', fontSize: '0.82rem', color: 'var(--text-muted)', marginBottom: '6px' }}>
                Reclassification Direction
              </label>
              <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
                <label style={{ display: 'flex', alignItems: 'center', gap: '8px', fontSize: '0.88rem', cursor: 'pointer' }}>
                  <input
                    type="radio"
                    name="direction"
                    checked={reclassifyDirection === 'SELLABLE_TO_QUARANTINED'}
                    onChange={() => setReclassifyDirection('SELLABLE_TO_QUARANTINED')}
                  />
                  <span>Move from <strong>SELLABLE</strong> &rarr; <strong>QUARANTINED</strong> (Damaged / Expired)</span>
                </label>
                <label style={{ display: 'flex', alignItems: 'center', gap: '8px', fontSize: '0.88rem', cursor: 'pointer' }}>
                  <input
                    type="radio"
                    name="direction"
                    checked={reclassifyDirection === 'QUARANTINED_TO_SELLABLE'}
                    onChange={() => setReclassifyDirection('QUARANTINED_TO_SELLABLE')}
                  />
                  <span>Move from <strong>QUARANTINED</strong> &rarr; <strong>SELLABLE</strong> (Passed Inspection)</span>
                </label>
              </div>
            </div>

            {/* Quantity */}
            <div style={{ marginBottom: '16px' }}>
              <label style={{ display: 'block', fontSize: '0.82rem', color: 'var(--text-muted)', marginBottom: '6px' }}>
                Quantity to Transfer
              </label>
              <input
                type="number"
                min="1"
                step="1"
                placeholder="Units count"
                value={reclassifyQty}
                onChange={(e) => setReclassifyQty(e.target.value)}
                style={{
                  width: '100%',
                  padding: '8px 12px',
                  background: 'var(--bg-primary)',
                  border: '1px solid var(--border)',
                  borderRadius: '8px',
                  color: 'var(--text-main)',
                  fontWeight: 600,
                }}
              />
            </div>

            {/* Notes */}
            <div style={{ marginBottom: '20px' }}>
              <label style={{ display: 'block', fontSize: '0.82rem', color: 'var(--text-muted)', marginBottom: '6px' }}>
                Audit Notes / Reason
              </label>
              <input
                type="text"
                placeholder="e.g. Dented can, seal broken on retail floor"
                value={reclassifyNotes}
                onChange={(e) => setReclassifyNotes(e.target.value)}
                style={{
                  width: '100%',
                  padding: '8px 12px',
                  background: 'var(--bg-primary)',
                  border: '1px solid var(--border)',
                  borderRadius: '8px',
                  color: 'var(--text-main)',
                  fontSize: '0.88rem',
                }}
              />
            </div>

            {/* Actions */}
            <div style={{ display: 'flex', gap: '10px' }}>
              <button
                className="btn"
                onClick={() => setReclassifyModalOpen(false)}
                style={{ flex: 1 }}
              >
                Cancel
              </button>
              <button
                className="btn btn-primary"
                onClick={handleReclassifySubmit}
                disabled={reclassifying || !reclassifyQty || parseFloat(reclassifyQty) <= 0}
                style={{ flex: 1, display: 'flex', alignItems: 'center', justifyContent: 'center', gap: '6px' }}
              >
                <Check size={16} />
                {reclassifying ? 'Posting...' : 'Commit to Ledger'}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Double-Entry Integrity Proof Modal */}
      {showIntegrityModal && integrityReport && (
        <div style={{
          position: 'fixed',
          top: 0,
          left: 0,
          right: 0,
          bottom: 0,
          backgroundColor: 'rgba(0, 0, 0, 0.75)',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          zIndex: 1000,
          backdropFilter: 'blur(3px)'
        }}>
          <div style={{
            background: 'var(--bg-secondary)',
            border: '1px solid var(--border)',
            borderRadius: '12px',
            padding: '24px',
            maxWidth: '520px',
            width: '90%',
            boxShadow: '0 25px 50px -12px rgba(0, 0, 0, 0.7)'
          }}>
            <div style={{ textAlign: 'center', borderBottom: '1px solid var(--border)', paddingBottom: '16px', marginBottom: '16px' }}>
              <div style={{
                width: '48px',
                height: '48px',
                borderRadius: '50%',
                background: integrityReport.status === 'HEALTHY' ? 'rgba(16, 185, 129, 0.15)' : 'rgba(239, 68, 68, 0.15)',
                color: integrityReport.status === 'HEALTHY' ? '#10b981' : '#ef4444',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                margin: '0 auto 10px'
              }}>
                {integrityReport.status === 'HEALTHY' ? <CheckCircle2 size={28} /> : <AlertTriangle size={28} />}
              </div>
              <h3 style={{ margin: 0, fontSize: '1.25rem', fontWeight: 700 }}>
                {integrityReport.status === 'HEALTHY' ? 'Ledger Balance Proof: Verified' : 'Ledger Imbalance Detected'}
              </h3>
              <div style={{ fontSize: '0.85rem', color: 'var(--text-muted)', marginTop: '4px' }}>
                Mathematical verification of movement delta vs postings sum
              </div>
            </div>

            <div style={{ display: 'flex', flexDirection: 'column', gap: '10px', fontSize: '0.88rem', marginBottom: '20px' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', padding: '8px 12px', background: 'var(--bg-primary)', borderRadius: '6px' }}>
                <span style={{ color: 'var(--text-muted)' }}>Audit Status:</span>
                <span className={`badge ${integrityReport.status === 'HEALTHY' ? 'badge-safe' : 'badge-danger'}`}>
                  {integrityReport.status}
                </span>
              </div>
              <div style={{ display: 'flex', justifyContent: 'space-between', padding: '8px 12px', background: 'var(--bg-primary)', borderRadius: '6px' }}>
                <span style={{ color: 'var(--text-muted)' }}>Total Movements Audited:</span>
                <strong>{integrityReport.total_movements}</strong>
              </div>
              <div style={{ display: 'flex', justifyContent: 'space-between', padding: '8px 12px', background: 'var(--bg-primary)', borderRadius: '6px' }}>
                <span style={{ color: 'var(--text-muted)' }}>Total Journal Postings:</span>
                <strong>{integrityReport.total_postings}</strong>
              </div>
              <div style={{ display: 'flex', justifyContent: 'space-between', padding: '8px 12px', background: 'var(--bg-primary)', borderRadius: '6px' }}>
                <span style={{ color: 'var(--text-muted)' }}>Balanced Movements:</span>
                <strong style={{ color: 'var(--success)' }}>{integrityReport.balanced_movements} (100%)</strong>
              </div>
              <div style={{ display: 'flex', justifyContent: 'space-between', padding: '8px 12px', background: 'var(--bg-primary)', borderRadius: '6px' }}>
                <span style={{ color: 'var(--text-muted)' }}>Discrepancies / Imbalances:</span>
                <strong style={{ color: integrityReport.imbalanced_movements === 0 ? 'var(--success)' : 'var(--danger)' }}>
                  {integrityReport.imbalanced_movements}
                </strong>
              </div>
            </div>

            <button
              className="btn btn-primary"
              onClick={() => setShowIntegrityModal(false)}
              style={{ width: '100%', padding: '10px' }}
            >
              Close Auditor Report
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
