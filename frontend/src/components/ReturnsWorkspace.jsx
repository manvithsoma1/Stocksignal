import React, { useState, useEffect, useCallback } from 'react';
import {
  RotateCcw,
  Search,
  Barcode,
  CheckCircle2,
  AlertTriangle,
  FileText,
  DollarSign,
  Printer,
  XCircle,
  RefreshCw,
  Calendar,
  Layers,
  ArrowRight,
  ShieldAlert,
  Archive,
  Receipt
} from 'lucide-react';
import BarcodeScanner from './BarcodeScanner';

export default function ReturnsWorkspace({ apiBase, organizationId, selectedStore }) {
  const [invoiceQuery, setInvoiceQuery] = useState('');
  const [loading, setLoading] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [statusMessage, setStatusMessage] = useState(null);

  // Active Loaded Invoice State
  const [loadedInvoice, setLoadedInvoice] = useState(null);
  // Return items map: { [invoiceLineId]: { quantity: number, condition: 'SELLABLE' | 'DAMAGED_UNSELLABLE', reason: string, selected: boolean } }
  const [returnDraft, setReturnDraft] = useState({});

  // Refund Settlement State
  const [refundMethod, setRefundMethod] = useState('CASH');
  const [returnReason, setReturnReason] = useState('Customer Return');
  const [returnNotes, setReturnNotes] = useState('');
  const [processedBy, setProcessedBy] = useState('Cashier 01');

  // Scanner modal toggle
  const [isScannerOpen, setIsScannerOpen] = useState(false);

  // Completed Return Credit Note Modal
  const [completedReturn, setCompletedReturn] = useState(null);

  // Recent Returns History
  const [recentReturns, setRecentReturns] = useState([]);

  // Fetch recent returns
  const loadRecentReturns = useCallback(async () => {
    if (!organizationId || !selectedStore) return;
    try {
      const res = await fetch(`${apiBase}/returns/?organization_id=${organizationId}&store_id=${selectedStore.id}&limit=20`);
      if (res.ok) {
        const data = await res.json();
        setRecentReturns(data.items || []);
      }
    } catch (err) {
      console.error('Failed to load recent returns:', err);
    }
  }, [apiBase, organizationId, selectedStore]);

  useEffect(() => {
    loadRecentReturns();
  }, [loadRecentReturns]);

  // Lookup Invoice
  const handleLookupInvoice = async (queryToUse) => {
    const q = (queryToUse || invoiceQuery).trim();
    if (!q || !organizationId) return;

    setLoading(true);
    setStatusMessage(null);
    try {
      const res = await fetch(`${apiBase}/returns/lookup-invoice/${encodeURIComponent(q)}?organization_id=${organizationId}`);
      if (!res.ok) {
        const errData = await res.json().catch(() => ({}));
        throw new Error(errData.detail || `Invoice '${q}' not found in this organization.`);
      }
      const data = await res.json();
      setLoadedInvoice(data);

      // Initialize draft items
      const initialDraft = {};
      data.items.forEach((item) => {
        initialDraft[item.invoice_line_id] = {
          selected: false,
          quantity: parseFloat(item.returnable_quantity) > 0 ? 1 : 0,
          condition: 'SELLABLE',
          reason: 'Customer return',
        };
      });
      setReturnDraft(initialDraft);
      setStatusMessage({ type: 'success', text: `Invoice ${data.invoice_number} loaded successfully.` });
    } catch (err) {
      console.error('Lookup failed:', err);
      setStatusMessage({ type: 'error', text: err.message });
      setLoadedInvoice(null);
    } finally {
      setLoading(false);
    }
  };

  // Barcode scanned callback
  const handleBarcodeScanned = (barcode) => {
    setInvoiceQuery(barcode);
    setIsScannerOpen(false);
    handleLookupInvoice(barcode);
  };

  // Toggle item selection
  const handleToggleSelect = (lineId) => {
    setReturnDraft((prev) => ({
      ...prev,
      [lineId]: {
        ...prev[lineId],
        selected: !prev[lineId]?.selected,
      },
    }));
  };

  // Change return quantity
  const handleQuantityChange = (lineId, maxReturnable, val) => {
    const num = parseFloat(val) || 0;
    const clamped = Math.max(0, Math.min(num, maxReturnable));
    setReturnDraft((prev) => ({
      ...prev,
      [lineId]: {
        ...prev[lineId],
        quantity: clamped,
        selected: clamped > 0,
      },
    }));
  };

  // Change condition
  const handleConditionChange = (lineId, condition) => {
    setReturnDraft((prev) => ({
      ...prev,
      [lineId]: {
        ...prev[lineId],
        condition,
      },
    }));
  };

  // Calculate live refund totals
  const calculateRefundSummary = () => {
    if (!loadedInvoice) return { subtotal: 0, tax: 0, total: 0, itemsCount: 0 };

    let subtotal = 0;
    let tax = 0;
    let itemsCount = 0;

    loadedInvoice.items.forEach((item) => {
      const draft = returnDraft[item.invoice_line_id];
      if (draft && draft.selected && draft.quantity > 0) {
        itemsCount += 1;
        const lineSub = parseFloat(item.unit_price) * draft.quantity;
        const lineTax = lineSub * (parseFloat(item.tax_rate_pct) / 100);
        subtotal += lineSub;
        tax += lineTax;
      }
    });

    return {
      subtotal,
      tax,
      total: subtotal + tax,
      itemsCount,
    };
  };

  const refundSummary = calculateRefundSummary();

  // Submit Process Return
  const handleProcessReturn = async () => {
    if (!loadedInvoice || refundSummary.itemsCount === 0 || !selectedStore) {
      setStatusMessage({ type: 'error', text: 'Select at least one item to return with quantity > 0.' });
      return;
    }

    setSubmitting(true);
    setStatusMessage(null);

    const returnItems = [];
    loadedInvoice.items.forEach((item) => {
      const draft = returnDraft[item.invoice_line_id];
      if (draft && draft.selected && draft.quantity > 0) {
        returnItems.push({
          original_invoice_line_id: item.invoice_line_id,
          quantity: draft.quantity,
          condition: draft.condition,
          reason: draft.reason || returnReason,
        });
      }
    });

    const payload = {
      organization_id: organizationId,
      store_id: selectedStore.id,
      original_invoice_id: loadedInvoice.invoice_id,
      items: returnItems,
      refund_method: refundMethod,
      reason: returnReason,
      notes: returnNotes,
      processed_by: processedBy,
    };

    try {
      const res = await fetch(`${apiBase}/returns/`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });

      if (!res.ok) {
        const errData = await res.json().catch(() => ({}));
        throw new Error(errData.detail || 'Failed to process return order');
      }

      const returnOrder = await res.json();
      setCompletedReturn(returnOrder);
      setStatusMessage({ type: 'success', text: `Return order ${returnOrder.return_number} processed successfully.` });

      // Refresh invoice lookup to show updated returnable quantities
      handleLookupInvoice(loadedInvoice.invoice_number);
      loadRecentReturns();
    } catch (err) {
      console.error('Return processing error:', err);
      setStatusMessage({ type: 'error', text: err.message });
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '24px' }}>
      {/* Top Banner / Controls */}
      <div style={{
        background: 'var(--bg-secondary)',
        border: '1px solid var(--border)',
        borderRadius: '12px',
        padding: '20px',
        display: 'flex',
        flexWrap: 'wrap',
        justifyContent: 'space-between',
        alignItems: 'center',
        gap: '16px'
      }}>
        <div>
          <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
            <RotateCcw size={22} color="var(--accent)" />
            <h2 style={{ fontSize: '1.3rem', fontWeight: 700, margin: 0 }}>Returns & Refunds Center</h2>
            <span className="badge badge-safe">Phase 6 Invariant Compliant</span>
          </div>
          <p style={{ margin: '4px 0 0', color: 'var(--text-muted)', fontSize: '0.88rem' }}>
            Process customer sales returns with automated double-entry ledger restocking (Sellable &rarr; Sellable bucket, Damaged &rarr; Quarantined bucket).
          </p>
        </div>

        {/* Invoice Lookup Input + Scanner Button */}
        <div style={{ display: 'flex', gap: '10px', alignItems: 'center' }}>
          <div style={{ position: 'relative', width: '280px' }}>
            <input
              type="text"
              placeholder="Enter Invoice # (e.g. INV-2026...)"
              value={invoiceQuery}
              onChange={(e) => setInvoiceQuery(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && handleLookupInvoice()}
              style={{
                width: '100%',
                padding: '8px 12px 8px 36px',
                background: 'var(--bg-primary)',
                border: '1px solid var(--border)',
                borderRadius: '8px',
                color: 'var(--text-main)',
                fontSize: '0.9rem'
              }}
            />
            <Search size={16} color="var(--text-muted)" style={{ position: 'absolute', left: '12px', top: '11px' }} />
          </div>

          <button
            className="btn btn-primary"
            onClick={() => handleLookupInvoice()}
            disabled={loading || !invoiceQuery.trim()}
            style={{ display: 'flex', alignItems: 'center', gap: '6px' }}
          >
            <Search size={16} />
            {loading ? 'Finding...' : 'Lookup Bill'}
          </button>

          <button
            className="btn"
            onClick={() => setIsScannerOpen(true)}
            style={{ display: 'flex', alignItems: 'center', gap: '6px', background: 'var(--bg-card)' }}
          >
            <Barcode size={16} />
            Scan Bill
          </button>
        </div>
      </div>

      {/* Barcode Scanner Modal */}
      {isScannerOpen && (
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
            maxWidth: '540px',
            width: '90%',
            boxShadow: '0 20px 25px -5px rgba(0, 0, 0, 0.5)'
          }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '16px' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                <Barcode size={20} color="var(--accent)" />
                <h3 style={{ margin: 0, fontSize: '1.1rem', fontWeight: 600 }}>Scan Receipt / Bill Barcode</h3>
              </div>
              <button
                onClick={() => setIsScannerOpen(false)}
                style={{ background: 'none', border: 'none', color: 'var(--text-muted)', cursor: 'pointer' }}
              >
                <XCircle size={20} />
              </button>
            </div>
            <BarcodeScanner
              onBarcodeScanned={handleBarcodeScanned}
              placeholderText="Scan invoice barcode or type invoice number..."
              disabled={false}
            />
          </div>
        </div>
      )}

      {/* Status Alert Notification */}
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

      {/* Main Returns Workflow Area */}
      {loadedInvoice ? (
        <div style={{ display: 'grid', gridTemplateColumns: '2fr 1fr', gap: '20px', alignItems: 'start' }}>
          {/* Left Column: Invoice Header & Items Grid */}
          <div style={{ display: 'flex', flexDirection: 'column', gap: '20px' }}>
            {/* Invoice Header Card */}
            <div style={{
              background: 'var(--bg-secondary)',
              border: '1px solid var(--border)',
              borderRadius: '12px',
              padding: '18px 20px',
            }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: '12px' }}>
                <div>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                    <Receipt size={18} color="var(--accent)" />
                    <span style={{ fontSize: '1.15rem', fontWeight: 700 }}>{loadedInvoice.invoice_number}</span>
                    <span className="badge badge-safe">Verified Sale</span>
                  </div>
                  <div style={{ fontSize: '0.82rem', color: 'var(--text-muted)', marginTop: '4px' }}>
                    Date: {new Date(loadedInvoice.sale_datetime).toLocaleString('en-IN')} | Original Payment: {loadedInvoice.payment_method}
                  </div>
                </div>
                <div style={{ textAlign: 'right' }}>
                  <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>Original Bill Total</div>
                  <div style={{ fontSize: '1.25rem', fontWeight: 700, color: 'var(--text-main)' }}>
                    ₹{parseFloat(loadedInvoice.total_amount).toFixed(2)}
                  </div>
                </div>
              </div>

              <div style={{ display: 'flex', gap: '24px', fontSize: '0.85rem', color: 'var(--text-muted)', borderTop: '1px solid var(--border)', paddingTop: '10px' }}>
                <div>Customer: <strong style={{ color: 'var(--text-main)' }}>{loadedInvoice.customer_name || 'Walk-in Customer'}</strong></div>
                {loadedInvoice.customer_phone && <div>Phone: <strong style={{ color: 'var(--text-main)' }}>{loadedInvoice.customer_phone}</strong></div>}
              </div>
            </div>

            {/* Line Items Table */}
            <div style={{
              background: 'var(--bg-secondary)',
              border: '1px solid var(--border)',
              borderRadius: '12px',
              padding: '20px',
            }}>
              <h3 style={{ fontSize: '1.05rem', fontWeight: 600, margin: '0 0 16px', display: 'flex', alignItems: 'center', gap: '8px' }}>
                <Layers size={18} color="var(--accent)" />
                Select Items to Return
              </h3>

              <div style={{ overflowX: 'auto' }}>
                <table style={{ width: '100%', borderCollapse: 'collapse', textAlign: 'left', fontSize: '0.88rem' }}>
                  <thead>
                    <tr style={{ borderBottom: '1px solid var(--border)', color: 'var(--text-muted)' }}>
                      <th style={{ padding: '8px 10px', width: '36px' }}>Select</th>
                      <th style={{ padding: '8px 10px' }}>Product</th>
                      <th style={{ padding: '8px 10px', textAlign: 'center' }}>Invoiced</th>
                      <th style={{ padding: '8px 10px', textAlign: 'center' }}>Returnable</th>
                      <th style={{ padding: '8px 10px', width: '90px', textAlign: 'center' }}>Return Qty</th>
                      <th style={{ padding: '8px 10px' }}>Condition / Restock Target</th>
                      <th style={{ padding: '8px 10px', textAlign: 'right' }}>Refund Subtotal</th>
                    </tr>
                  </thead>
                  <tbody>
                    {loadedInvoice.items.map((item) => {
                      const maxReturnable = parseFloat(item.returnable_quantity);
                      const draft = returnDraft[item.invoice_line_id] || { selected: false, quantity: 0, condition: 'SELLABLE' };
                      const isExhausted = maxReturnable <= 0;
                      const lineRefund = (parseFloat(item.unit_price) * (draft.selected ? draft.quantity : 0)) * (1 + parseFloat(item.tax_rate_pct) / 100);

                      return (
                        <tr
                          key={item.invoice_line_id}
                          style={{
                            borderBottom: '1px solid var(--border)',
                            background: draft.selected ? 'rgba(59, 130, 246, 0.05)' : 'transparent',
                            opacity: isExhausted ? 0.5 : 1,
                          }}
                        >
                          <td style={{ padding: '12px 10px' }}>
                            <input
                              type="checkbox"
                              checked={draft.selected}
                              disabled={isExhausted}
                              onChange={() => handleToggleSelect(item.invoice_line_id)}
                              style={{ cursor: isExhausted ? 'not-allowed' : 'pointer' }}
                            />
                          </td>
                          <td style={{ padding: '12px 10px' }}>
                            <div style={{ fontWeight: 600 }}>{item.product_name}</div>
                            <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>
                              SKU: {item.product_sku} {item.batch_id ? '• Batch tracked' : ''}
                            </div>
                          </td>
                          <td style={{ padding: '12px 10px', textAlign: 'center' }}>
                            {parseFloat(item.original_quantity).toFixed(0)}
                          </td>
                          <td style={{ padding: '12px 10px', textAlign: 'center' }}>
                            <span style={{
                              fontWeight: 600,
                              color: maxReturnable > 0 ? 'var(--text-main)' : 'var(--danger)'
                            }}>
                              {maxReturnable.toFixed(0)}
                            </span>
                            {parseFloat(item.already_returned_quantity) > 0 && (
                              <div style={{ fontSize: '0.72rem', color: 'var(--text-muted)' }}>
                                ({parseFloat(item.already_returned_quantity).toFixed(0)} ret)
                              </div>
                            )}
                          </td>
                          <td style={{ padding: '12px 10px', textAlign: 'center' }}>
                            <input
                              type="number"
                              min="0"
                              max={maxReturnable}
                              step="1"
                              value={draft.quantity}
                              disabled={isExhausted}
                              onChange={(e) => handleQuantityChange(item.invoice_line_id, maxReturnable, e.target.value)}
                              style={{
                                width: '70px',
                                padding: '4px 6px',
                                textAlign: 'center',
                                background: 'var(--bg-primary)',
                                border: '1px solid var(--border)',
                                borderRadius: '6px',
                                color: 'var(--text-main)',
                              }}
                            />
                          </td>
                          <td style={{ padding: '12px 10px' }}>
                            <select
                              value={draft.condition}
                              disabled={isExhausted || !draft.selected}
                              onChange={(e) => handleConditionChange(item.invoice_line_id, e.target.value)}
                              style={{
                                padding: '4px 8px',
                                background: 'var(--bg-primary)',
                                border: '1px solid var(--border)',
                                borderRadius: '6px',
                                color: draft.condition === 'SELLABLE' ? 'var(--accent)' : 'var(--danger)',
                                fontSize: '0.82rem',
                                fontWeight: 600
                              }}
                            >
                              <option value="SELLABLE">✓ Sellable (Restock to Shelf)</option>
                              <option value="DAMAGED_UNSELLABLE">⚠ Damaged (Quarantine Bucket)</option>
                            </select>
                          </td>
                          <td style={{ padding: '12px 10px', textAlign: 'right', fontWeight: 600 }}>
                            ₹{lineRefund.toFixed(2)}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </div>
          </div>

          {/* Right Column: Refund Settlement Box */}
          <div style={{
            background: 'var(--bg-secondary)',
            border: '1px solid var(--border)',
            borderRadius: '12px',
            padding: '20px',
            display: 'flex',
            flexDirection: 'column',
            gap: '16px',
          }}>
            <h3 style={{ fontSize: '1.1rem', fontWeight: 700, margin: 0, display: 'flex', alignItems: 'center', gap: '8px' }}>
              <DollarSign size={20} color="var(--accent)" />
              Refund Settlement
            </h3>

            {/* Calculations Breakdown */}
            <div style={{
              background: 'var(--bg-primary)',
              borderRadius: '8px',
              padding: '16px',
              border: '1px solid var(--border)',
              display: 'flex',
              flexDirection: 'column',
              gap: '8px'
            }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.88rem', color: 'var(--text-muted)' }}>
                <span>Selected Items:</span>
                <span style={{ color: 'var(--text-main)', fontWeight: 600 }}>{refundSummary.itemsCount} line(s)</span>
              </div>
              <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.88rem', color: 'var(--text-muted)' }}>
                <span>Refund Subtotal:</span>
                <span style={{ color: 'var(--text-main)' }}>₹{refundSummary.subtotal.toFixed(2)}</span>
              </div>
              <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.88rem', color: 'var(--text-muted)' }}>
                <span>Tax Refund:</span>
                <span style={{ color: 'var(--text-main)' }}>₹{refundSummary.tax.toFixed(2)}</span>
              </div>
              <div style={{
                display: 'flex',
                justifyContent: 'space-between',
                fontSize: '1.2rem',
                fontWeight: 700,
                borderTop: '1px solid var(--border)',
                paddingTop: '10px',
                marginTop: '4px',
                color: 'var(--accent)'
              }}>
                <span>Total Refund:</span>
                <span>₹{refundSummary.total.toFixed(2)}</span>
              </div>
            </div>

            {/* Refund Method Selector */}
            <div>
              <label style={{ display: 'block', fontSize: '0.82rem', color: 'var(--text-muted)', marginBottom: '6px' }}>
                Refund Method
              </label>
              <select
                value={refundMethod}
                onChange={(e) => setRefundMethod(e.target.value)}
                style={{
                  width: '100%',
                  padding: '8px 12px',
                  background: 'var(--bg-primary)',
                  border: '1px solid var(--border)',
                  borderRadius: '8px',
                  color: 'var(--text-main)',
                  fontWeight: 600,
                }}
              >
                <option value="CASH">Cash Refund</option>
                <option value="ORIGINAL_PAYMENT">Original Payment Method</option>
                <option value="STORE_CREDIT">Store Credit / Voucher</option>
                <option value="UPI">UPI Instant Refund</option>
                <option value="CARD">Credit/Debit Card Reversal</option>
              </select>
            </div>

            {/* Return Reason */}
            <div>
              <label style={{ display: 'block', fontSize: '0.82rem', color: 'var(--text-muted)', marginBottom: '6px' }}>
                Return Reason
              </label>
              <input
                type="text"
                value={returnReason}
                onChange={(e) => setReturnReason(e.target.value)}
                placeholder="e.g. Defective item, wrong size, changed mind"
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

            {/* Cashier / Associate */}
            <div>
              <label style={{ display: 'block', fontSize: '0.82rem', color: 'var(--text-muted)', marginBottom: '6px' }}>
                Processed By (Cashier)
              </label>
              <input
                type="text"
                value={processedBy}
                onChange={(e) => setProcessedBy(e.target.value)}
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

            {/* Process Refund Action Button */}
            <button
              className="btn btn-primary"
              onClick={handleProcessReturn}
              disabled={submitting || refundSummary.itemsCount === 0 || refundSummary.total <= 0}
              style={{
                width: '100%',
                padding: '12px',
                fontSize: '1rem',
                fontWeight: 700,
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                gap: '8px',
                marginTop: '8px'
              }}
            >
              <CheckCircle2 size={18} />
              {submitting ? 'Processing Refund...' : `Issue Refund (₹${refundSummary.total.toFixed(2)})`}
            </button>
          </div>
        </div>
      ) : (
        /* Empty State / Search Prompt */
        <div style={{
          background: 'var(--bg-secondary)',
          border: '1px dashed var(--border)',
          borderRadius: '12px',
          padding: '48px 24px',
          textAlign: 'center',
          color: 'var(--text-muted)',
        }}>
          <Receipt size={48} color="var(--border)" style={{ margin: '0 auto 16px' }} />
          <h3 style={{ fontSize: '1.2rem', color: 'var(--text-main)', margin: '0 0 8px' }}>
            No Invoice Selected
          </h3>
          <p style={{ maxWidth: '440px', margin: '0 auto 20px', fontSize: '0.9rem' }}>
            Enter an invoice number above or scan a thermal receipt barcode to retrieve purchased items and start a return.
          </p>
        </div>
      )}

      {/* Credit Note / Refund Receipt Modal */}
      {completedReturn && (
        <div style={{
          position: 'fixed',
          top: 0,
          left: 0,
          right: 0,
          bottom: 0,
          backgroundColor: 'rgba(0, 0, 0, 0.8)',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          zIndex: 1000,
          backdropFilter: 'blur(4px)'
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
            {/* Header */}
            <div style={{ textAlign: 'center', borderBottom: '1px solid var(--border)', paddingBottom: '16px', marginBottom: '16px' }}>
              <div style={{
                width: '48px',
                height: '48px',
                borderRadius: '50%',
                background: 'rgba(16, 185, 129, 0.15)',
                color: '#10b981',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                margin: '0 auto 10px'
              }}>
                <CheckCircle2 size={28} />
              </div>
              <h3 style={{ margin: 0, fontSize: '1.25rem', fontWeight: 700 }}>Sales Return & Credit Voucher</h3>
              <div style={{ fontSize: '0.85rem', color: 'var(--text-muted)', marginTop: '4px' }}>
                StockSignal Retail Systems • Ledger Restocked
              </div>
            </div>

            {/* Voucher Details */}
            <div style={{ display: 'flex', flexDirection: 'column', gap: '8px', fontSize: '0.88rem', marginBottom: '16px' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                <span style={{ color: 'var(--text-muted)' }}>Return Order:</span>
                <strong>{completedReturn.return_number}</strong>
              </div>
              <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                <span style={{ color: 'var(--text-muted)' }}>Original Invoice:</span>
                <span>{completedReturn.original_invoice_number}</span>
              </div>
              <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                <span style={{ color: 'var(--text-muted)' }}>Date & Time:</span>
                <span>{new Date(completedReturn.return_datetime).toLocaleString('en-IN')}</span>
              </div>
              <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                <span style={{ color: 'var(--text-muted)' }}>Refund Method:</span>
                <span className="badge badge-safe">{completedReturn.refund_method}</span>
              </div>
              <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                <span style={{ color: 'var(--text-muted)' }}>Cashier:</span>
                <span>{completedReturn.processed_by || 'Cashier 01'}</span>
              </div>
            </div>

            {/* Returned Items List */}
            <div style={{
              background: 'var(--bg-primary)',
              borderRadius: '8px',
              padding: '12px',
              border: '1px solid var(--border)',
              marginBottom: '16px',
              maxHeight: '160px',
              overflowY: 'auto'
            }}>
              {completedReturn.lines?.map((line, idx) => (
                <div key={idx} style={{
                  display: 'flex',
                  justifyContent: 'space-between',
                  alignItems: 'center',
                  fontSize: '0.82rem',
                  padding: '6px 0',
                  borderBottom: idx < completedReturn.lines.length - 1 ? '1px dashed var(--border)' : 'none'
                }}>
                  <div>
                    <div style={{ fontWeight: 600 }}>{line.product_name || line.product_sku || 'Product'}</div>
                    <div style={{ fontSize: '0.72rem', color: line.condition === 'SELLABLE' ? 'var(--accent)' : 'var(--danger)' }}>
                      {parseFloat(line.quantity).toFixed(0)} units &bull; {line.condition === 'SELLABLE' ? 'Shelf Restocked' : 'Quarantined'}
                    </div>
                  </div>
                  <strong style={{ color: 'var(--text-main)' }}>₹{parseFloat(line.line_refund_total).toFixed(2)}</strong>
                </div>
              ))}
            </div>

            {/* Total Refund Banner */}
            <div style={{
              background: 'rgba(59, 130, 246, 0.1)',
              border: '1px solid rgba(59, 130, 246, 0.3)',
              borderRadius: '8px',
              padding: '12px 16px',
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'center',
              marginBottom: '20px'
            }}>
              <span style={{ fontWeight: 600 }}>Total Refund Paid</span>
              <span style={{ fontSize: '1.3rem', fontWeight: 700, color: 'var(--accent)' }}>
                ₹{parseFloat(completedReturn.total_refund_amount).toFixed(2)}
              </span>
            </div>

            {/* Modal Actions */}
            <div style={{ display: 'flex', gap: '10px' }}>
              <button
                className="btn"
                onClick={() => window.print()}
                style={{ flex: 1, display: 'flex', alignItems: 'center', justifyContent: 'center', gap: '6px' }}
              >
                <Printer size={16} />
                Print Voucher
              </button>
              <button
                className="btn btn-primary"
                onClick={() => setCompletedReturn(null)}
                style={{ flex: 1 }}
              >
                Close & Next Return
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Recent Returns Table */}
      <div style={{
        background: 'var(--bg-secondary)',
        border: '1px solid var(--border)',
        borderRadius: '12px',
        padding: '20px',
      }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '16px' }}>
          <h3 style={{ fontSize: '1.05rem', fontWeight: 600, margin: 0, display: 'flex', alignItems: 'center', gap: '8px' }}>
            <FileText size={18} color="var(--accent)" />
            Recent Return Orders & Credit Notes
          </h3>
          <button
            className="btn"
            onClick={loadRecentReturns}
            style={{ display: 'flex', alignItems: 'center', gap: '6px', fontSize: '0.82rem', padding: '4px 10px' }}
          >
            <RefreshCw size={14} />
            Refresh
          </button>
        </div>

        {recentReturns.length > 0 ? (
          <div style={{ overflowX: 'auto' }}>
            <table style={{ width: '100%', borderCollapse: 'collapse', textAlign: 'left', fontSize: '0.85rem' }}>
              <thead>
                <tr style={{ borderBottom: '1px solid var(--border)', color: 'var(--text-muted)' }}>
                  <th style={{ padding: '8px 12px' }}>Return Number</th>
                  <th style={{ padding: '8px 12px' }}>Original Invoice</th>
                  <th style={{ padding: '8px 12px' }}>Date & Time</th>
                  <th style={{ padding: '8px 12px' }}>Method</th>
                  <th style={{ padding: '8px 12px', textAlign: 'center' }}>Items</th>
                  <th style={{ padding: '8px 12px', textAlign: 'right' }}>Refund Total</th>
                  <th style={{ padding: '8px 12px', textAlign: 'center' }}>Status</th>
                </tr>
              </thead>
              <tbody>
                {recentReturns.map((ret) => (
                  <tr key={ret.id} style={{ borderBottom: '1px solid var(--border)' }}>
                    <td style={{ padding: '10px 12px', fontWeight: 600 }}>{ret.return_number}</td>
                    <td style={{ padding: '10px 12px', color: 'var(--text-muted)' }}>{ret.original_invoice_number || 'INV'}</td>
                    <td style={{ padding: '10px 12px' }}>{new Date(ret.return_datetime).toLocaleString('en-IN')}</td>
                    <td style={{ padding: '10px 12px' }}>
                      <span className="badge badge-safe">{ret.refund_method}</span>
                    </td>
                    <td style={{ padding: '10px 12px', textAlign: 'center' }}>
                      {ret.lines?.length || 0}
                    </td>
                    <td style={{ padding: '10px 12px', textAlign: 'right', fontWeight: 600 }}>
                      ₹{parseFloat(ret.total_refund_amount).toFixed(2)}
                    </td>
                    <td style={{ padding: '10px 12px', textAlign: 'center' }}>
                      <span className="badge badge-safe">{ret.status}</span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div style={{ textAlign: 'center', padding: '24px', color: 'var(--text-muted)', fontSize: '0.88rem' }}>
            No returns processed yet for this store.
          </div>
        )}
      </div>
    </div>
  );
}
