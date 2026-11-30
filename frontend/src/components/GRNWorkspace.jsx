import React, { useState, useEffect, useCallback } from 'react';
import {
  Inbox,
  PackageCheck,
  CheckCircle2,
  AlertTriangle,
  Barcode,
  Truck,
  Plus,
  Trash2,
  RefreshCw,
  Calendar,
  Layers,
  FileCheck,
  XCircle,
  ShieldCheck,
  Hash
} from 'lucide-react';
import BarcodeScanner from './BarcodeScanner';

export default function GRNWorkspace({ apiBase, organizationId, selectedStore }) {
  const [suppliers, setSuppliers] = useState([]);
  const [purchaseOrders, setPurchaseOrders] = useState([]);
  const [selectedPO, setSelectedPO] = useState('');
  const [supplierId, setSupplierId] = useState('');
  const [supplierInvoiceNumber, setSupplierInvoiceNumber] = useState('');
  const [receivedDate, setReceivedDate] = useState(new Date().toISOString().split('T')[0]);
  const [grnNotes, setGrnNotes] = useState('');

  // Receiving Line items
  const [lines, setLines] = useState([]);

  // GRN History List
  const [recentGRNs, setRecentGRNs] = useState([]);
  const [loading, setLoading] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [statusMessage, setStatusMessage] = useState(null);
  const [editingGrn, setEditingGrn] = useState(null);
  const [editGrnInvoice, setEditGrnInvoice] = useState('');
  const [editGrnDate, setEditGrnDate] = useState('');
  const [editGrnNotes, setEditGrnNotes] = useState('');

  const handleUpdateGrnInvoice = async (e) => {
    e.preventDefault();
    if (!editingGrn || !organizationId) return;
    try {
      setSubmitting(true);
      const res = await fetch(`${apiBase}/grn/${editingGrn.id}?organization_id=${organizationId}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          supplier_invoice_number: editGrnInvoice.trim() || null,
          received_date: editGrnDate || null,
          notes: editGrnNotes.trim() || null,
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Failed to update GRN invoice');
      setEditingGrn(null);
      setStatusMessage({ type: 'success', text: `Updated GRN ${data.grn_number} invoice details.` });
      await loadWorkspaceData();
    } catch (err) {
      setStatusMessage({ type: 'error', text: err.message });
    } finally {
      setSubmitting(false);
    }
  };

  // Fetch suppliers, open POs, and recent GRNs on mount/store change
  const loadWorkspaceData = useCallback(async () => {
    if (!organizationId || !selectedStore) return;
    setLoading(true);
    try {
      // 1. Fetch Suppliers
      const supRes = await fetch(`${apiBase}/procurement/suppliers?organization_id=${organizationId}&limit=100`);
      if (supRes.ok) {
        const supData = await supRes.json();
        setSuppliers(supData.items || []);
        if (supData.items?.length > 0 && !supplierId) {
          setSupplierId(supData.items[0].id);
        }
      }

      // 2. Fetch Open Purchase Orders
      const poRes = await fetch(`${apiBase}/procurement/purchase-orders?organization_id=${organizationId}&store_id=${selectedStore.id}&limit=100`);
      if (poRes.ok) {
        const poData = await poRes.json();
        // Filter for ISSUED or PARTIALLY_RECEIVED
        const openPOs = (poData.items || []).filter(p => p.status === 'ISSUED' || p.status === 'PARTIALLY_RECEIVED');
        setPurchaseOrders(openPOs);
      }

      // 3. Fetch Recent GRNs
      const grnRes = await fetch(`${apiBase}/grn/?organization_id=${organizationId}&store_id=${selectedStore.id}&limit=20`);
      if (grnRes.ok) {
        const grnData = await grnRes.json();
        setRecentGRNs(grnData.items || []);
      }
    } catch (err) {
      console.error('Failed to load GRN workspace data:', err);
      setStatusMessage({ type: 'error', text: 'Failed to connect to procurement backend.' });
    } finally {
      setLoading(false);
    }
  }, [apiBase, organizationId, selectedStore, supplierId]);

  useEffect(() => {
    loadWorkspaceData();
  }, [loadWorkspaceData]);

  // Load PO Lines into GRN Lines
  const handleLoadPOLines = async () => {
    if (!selectedPO) return;
    try {
      setLoading(true);
      const res = await fetch(`${apiBase}/procurement/purchase-orders/${selectedPO}?organization_id=${organizationId}`);
      if (!res.ok) throw new Error('Failed to fetch PO details');
      const poDetail = await res.json();

      setSupplierId(poDetail.supplier_id);
      setGrnNotes(`Received against Purchase Order: ${poDetail.po_number}`);

      const newLines = (poDetail.lines || []).map((pol) => {
        const remainingQty = Math.max(0, parseFloat(pol.ordered_quantity) - parseFloat(pol.received_quantity || 0));
        return {
          product_id: pol.product_id,
          po_line_id: pol.id,
          product_name: pol.product_name,
          sku: pol.product_sku,
          ordered_quantity: parseFloat(pol.ordered_quantity),
          remaining_quantity: remainingQty,
          received_quantity: remainingQty > 0 ? remainingQty : 1,
          rejected_quantity: 0,
          unit_cost: parseFloat(pol.unit_cost),
          tax_rate_pct: parseFloat(pol.tax_rate_pct || 0),
          batch_code: '',
          expiry_date: '',
          notes: ''
        };
      });

      setLines(newLines);
      setStatusMessage({ type: 'success', text: `Loaded ${newLines.length} line items from PO ${poDetail.po_number}.` });
    } catch (err) {
      console.error(err);
      setStatusMessage({ type: 'error', text: 'Error loading purchase order lines.' });
    } finally {
      setLoading(false);
    }
  };

  // Barcode Scanner Integration
  const handleScanSuccess = (scanData) => {
    const existingIndex = lines.findIndex(l => l.product_id === scanData.product_id);
    if (existingIndex >= 0) {
      // Increment existing line
      const updated = [...lines];
      updated[existingIndex].received_quantity += 1;
      setLines(updated);
      setStatusMessage({
        type: 'success',
        text: `Scanned ${scanData.product_name} (+1 qty, total: ${updated[existingIndex].received_quantity})`
      });
    } else {
      // Add new line
      const newLine = {
        product_id: scanData.product_id,
        po_line_id: null,
        product_name: scanData.product_name,
        sku: scanData.sku,
        ordered_quantity: null,
        remaining_quantity: null,
        received_quantity: 1,
        rejected_quantity: 0,
        unit_cost: parseFloat(scanData.base_purchase_price || scanData.resolved_price || 0),
        tax_rate_pct: parseFloat(scanData.tax_rate_pct || 0),
        batch_code: '',
        expiry_date: '',
        notes: ''
      };
      setLines([newLine, ...lines]);
      setStatusMessage({
        type: 'success',
        text: `Scanned & added ${scanData.product_name} to receiving table.`
      });
    }
  };

  const updateLineField = (index, field, value) => {
    const updated = [...lines];
    updated[index][field] = value;
    setLines(updated);
  };

  const removeLine = (index) => {
    setLines(lines.filter((_, i) => i !== index));
  };

  // Calculations
  const totalReceivedUnits = lines.reduce((acc, l) => acc + (parseFloat(l.received_quantity) || 0), 0);
  const totalRejectedUnits = lines.reduce((acc, l) => acc + (parseFloat(l.rejected_quantity) || 0), 0);
  const totalAmount = lines.reduce((acc, l) => {
    const qty = parseFloat(l.received_quantity) || 0;
    const cost = parseFloat(l.unit_cost) || 0;
    const tax = parseFloat(l.tax_rate_pct) || 0;
    const subtotal = qty * cost;
    return acc + (subtotal * (1 + tax / 100));
  }, 0);

  // Submit GRN
  const handleSubmitGRN = async (autoReceive = false) => {
    if (!supplierId) {
      setStatusMessage({ type: 'error', text: 'Please select a supplier.' });
      return;
    }
    if (lines.length === 0) {
      setStatusMessage({ type: 'error', text: 'Cannot create GRN with 0 line items.' });
      return;
    }

    setSubmitting(true);
    setStatusMessage(null);
    try {
      const payload = {
        organization_id: organizationId,
        store_id: selectedStore.id,
        supplier_id: supplierId,
        purchase_order_id: selectedPO || null,
        received_date: receivedDate,
        supplier_invoice_number: supplierInvoiceNumber || null,
        notes: grnNotes || null,
        auto_receive: autoReceive,
        lines: lines.map(l => ({
          product_id: l.product_id,
          po_line_id: l.po_line_id || null,
          received_quantity: parseFloat(l.received_quantity),
          rejected_quantity: parseFloat(l.rejected_quantity || 0),
          unit_cost: parseFloat(l.unit_cost || 0),
          tax_rate_pct: parseFloat(l.tax_rate_pct || 0),
          batch_code: l.batch_code?.trim() || null,
          expiry_date: l.expiry_date || null,
          notes: l.notes || null,
        }))
      };

      const res = await fetch(`${apiBase}/grn/`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });

      if (!res.ok) {
        const errData = await res.json();
        throw new Error(errData.detail || 'Failed to create Goods Receipt Note');
      }

      const created = await res.json();
      setStatusMessage({
        type: 'success',
        text: autoReceive
          ? `GRN ${created.grn_number} RECEIVED & POSTED TO INVENTORY LEDGER!`
          : `Draft GRN ${created.grn_number} created successfully.`
      });

      // Clear form & reload
      setLines([]);
      setSelectedPO('');
      setSupplierInvoiceNumber('');
      setGrnNotes('');
      await loadWorkspaceData();
    } catch (err) {
      console.error(err);
      setStatusMessage({ type: 'error', text: err.message });
    } finally {
      setSubmitting(false);
    }
  };

  // Direct receive from history table
  const handleReceiveDraft = async (grnId) => {
    try {
      setLoading(true);
      const res = await fetch(`${apiBase}/grn/${grnId}/receive?organization_id=${organizationId}`, {
        method: 'POST',
      });
      if (!res.ok) {
        const err = await res.json();
        throw new Error(err.detail || 'Failed to post GRN to ledger');
      }
      const data = await res.json();
      setStatusMessage({ type: 'success', text: data.message });
      await loadWorkspaceData();
    } catch (err) {
      console.error(err);
      setStatusMessage({ type: 'error', text: err.message });
    } finally {
      setLoading(false);
    }
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '20px' }}>
      {/* Top Banner / Metrics */}
      <div className="card" style={{ padding: '16px 20px' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '15px' }}>
          <div>
            <h2 style={{ fontSize: '1.25rem', fontWeight: 600, display: 'flex', alignItems: 'center', gap: '8px', margin: 0 }}>
              <PackageCheck className="text-emerald-400" size={24} />
              Goods Receiving (GRN) & Inbound Ledger Posting
            </h2>
            <p style={{ margin: '4px 0 0', fontSize: '0.85rem', color: 'var(--text-muted)' }}>
              Scan arriving inventory or receive against Purchase Orders. Every confirmed receipt updates the double-entry ledger.
            </p>
          </div>
          <div style={{ display: 'flex', gap: '15px', alignItems: 'center' }}>
            <div style={{ textAlign: 'right' }}>
              <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)', textTransform: 'uppercase' }}>Active Store</div>
              <div style={{ fontWeight: 600, color: 'var(--accent)' }}>{selectedStore?.name || 'Default Store'}</div>
            </div>
            <button
              onClick={loadWorkspaceData}
              className="btn btn-secondary"
              style={{ display: 'flex', alignItems: 'center', gap: '6px' }}
              disabled={loading}
            >
              <RefreshCw size={14} className={loading ? 'animate-spin' : ''} />
              Refresh
            </button>
          </div>
        </div>

        {statusMessage && (
          <div
            style={{
              marginTop: '15px',
              padding: '10px 14px',
              borderRadius: '6px',
              fontSize: '0.875rem',
              display: 'flex',
              alignItems: 'center',
              gap: '8px',
              backgroundColor: statusMessage.type === 'error' ? 'rgba(239, 68, 68, 0.15)' : 'rgba(16, 185, 129, 0.15)',
              border: `1px solid ${statusMessage.type === 'error' ? 'rgba(239, 68, 68, 0.4)' : 'rgba(16, 185, 129, 0.4)'}`,
              color: statusMessage.type === 'error' ? '#fca5a5' : '#6ee7b7'
            }}
          >
            {statusMessage.type === 'error' ? <AlertTriangle size={18} /> : <CheckCircle2 size={18} />}
            <span>{statusMessage.text}</span>
          </div>
        )}
      </div>

      {/* Main Receiving Controls & Scanner */}
      <div style={{ display: 'grid', gridTemplateColumns: '1fr 340px', gap: '20px' }}>
        {/* Left Column: Line Items Table & Reception Controls */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: '20px' }}>
          {/* Header Controls (PO & Supplier Selection) */}
          <div className="card" style={{ padding: '16px' }}>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: '15px' }}>
              <div>
                <label style={{ display: 'block', fontSize: '0.8rem', color: 'var(--text-muted)', marginBottom: '6px' }}>
                  Purchase Order (Optional)
                </label>
                <div style={{ display: 'flex', gap: '8px' }}>
                  <select
                    className="form-control"
                    value={selectedPO}
                    onChange={(e) => setSelectedPO(e.target.value)}
                    style={{ flex: 1, padding: '8px 10px', borderRadius: '6px' }}
                  >
                    <option value="">-- Standalone / Direct GRN --</option>
                    {purchaseOrders.map((po) => (
                      <option key={po.id} value={po.id}>
                        {po.po_number} ({po.supplier_name || 'PO'}) - {po.status}
                      </option>
                    ))}
                  </select>
                  {selectedPO && (
                    <button
                      onClick={handleLoadPOLines}
                      className="btn btn-primary"
                      style={{ padding: '8px 12px', fontSize: '0.8rem', whiteSpace: 'nowrap' }}
                    >
                      Load Items
                    </button>
                  )}
                </div>
              </div>

              <div>
                <label style={{ display: 'block', fontSize: '0.8rem', color: 'var(--text-muted)', marginBottom: '6px' }}>
                  Supplier <span style={{ color: '#ef4444' }}>*</span>
                </label>
                <select
                  className="form-control"
                  value={supplierId}
                  onChange={(e) => setSupplierId(e.target.value)}
                  style={{ width: '100%', padding: '8px 10px', borderRadius: '6px' }}
                >
                  <option value="">-- Select Supplier --</option>
                  {suppliers.map((sup) => (
                    <option key={sup.id} value={sup.id}>
                      {sup.name} ({sup.supplier_code})
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label style={{ display: 'block', fontSize: '0.8rem', color: 'var(--text-muted)', marginBottom: '6px' }}>
                  Supplier Invoice / Challan #
                </label>
                <input
                  type="text"
                  className="form-control"
                  placeholder="e.g. INV-2026-8812"
                  value={supplierInvoiceNumber}
                  onChange={(e) => setSupplierInvoiceNumber(e.target.value)}
                  style={{ width: '100%', padding: '8px 10px', borderRadius: '6px' }}
                />
              </div>

              <div>
                <label style={{ display: 'block', fontSize: '0.8rem', color: 'var(--text-muted)', marginBottom: '6px' }}>
                  Receiving Date
                </label>
                <input
                  type="date"
                  className="form-control"
                  value={receivedDate}
                  onChange={(e) => setReceivedDate(e.target.value)}
                  style={{ width: '100%', padding: '8px 10px', borderRadius: '6px' }}
                />
              </div>
            </div>
          </div>

          {/* Lines Table */}
          <div className="card" style={{ padding: '0', overflow: 'hidden' }}>
            <div style={{ padding: '14px 20px', borderBottom: '1px solid var(--border-color)', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <div style={{ fontWeight: 600, display: 'flex', alignItems: 'center', gap: '8px' }}>
                <Layers size={18} className="text-emerald-400" />
                Inbound Items ({lines.length})
              </div>
              <div style={{ fontSize: '0.85rem', color: 'var(--text-muted)' }}>
                Accepted Units: <strong style={{ color: 'var(--text-primary)' }}>{totalReceivedUnits.toFixed(3)}</strong>
                {totalRejectedUnits > 0 && (
                  <span style={{ marginLeft: '12px', color: '#fca5a5' }}>
                    Damaged: <strong>{totalRejectedUnits.toFixed(3)}</strong>
                  </span>
                )}
              </div>
            </div>

            {lines.length === 0 ? (
              <div style={{ padding: '40px 20px', textAlign: 'center', color: 'var(--text-muted)' }}>
                <Barcode size={36} style={{ margin: '0 auto 10px', opacity: 0.5 }} />
                <p style={{ margin: 0, fontWeight: 500 }}>No items in inbound receipt yet.</p>
                <p style={{ margin: '4px 0 0', fontSize: '0.8rem' }}>
                  Scan product barcodes with the scanner on the right, or select a Purchase Order to load lines.
                </p>
              </div>
            ) : (
              <div style={{ overflowX: 'auto' }}>
                <table style={{ width: '100%', borderCollapse: 'collapse', textAlign: 'left', fontSize: '0.85rem' }}>
                  <thead>
                    <tr style={{ borderBottom: '1px solid var(--border-color)', backgroundColor: 'var(--bg-card-header, rgba(255,255,255,0.02))' }}>
                      <th style={{ padding: '10px 14px' }}>Product</th>
                      <th style={{ padding: '10px 14px', width: '90px' }}>Recv Qty</th>
                      <th style={{ padding: '10px 14px', width: '90px' }}>Dmg Qty</th>
                      <th style={{ padding: '10px 14px', width: '100px' }}>Unit Cost</th>
                      <th style={{ padding: '10px 14px', width: '120px' }}>Batch / Lot</th>
                      <th style={{ padding: '10px 14px', width: '130px' }}>Expiry Date</th>
                      <th style={{ padding: '10px 14px', width: '100px' }}>Total</th>
                      <th style={{ padding: '10px 14px', width: '40px' }}></th>
                    </tr>
                  </thead>
                  <tbody>
                    {lines.map((line, idx) => {
                      const lineSubtotal = (parseFloat(line.received_quantity) || 0) * (parseFloat(line.unit_cost) || 0);
                      const lineTax = lineSubtotal * ((parseFloat(line.tax_rate_pct) || 0) / 100);
                      const lineTotal = lineSubtotal + lineTax;

                      return (
                        <tr key={idx} style={{ borderBottom: '1px solid var(--border-color)' }}>
                          <td style={{ padding: '10px 14px' }}>
                            <div style={{ fontWeight: 600 }}>{line.product_name}</div>
                            <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>
                              SKU: {line.sku}
                              {line.ordered_quantity !== null && (
                                <span style={{ marginLeft: '8px', color: 'var(--accent)' }}>
                                  (PO Ordered: {line.ordered_quantity})
                                </span>
                              )}
                            </div>
                          </td>
                          <td style={{ padding: '8px 10px' }}>
                            <input
                              type="number"
                              min="0.001"
                              step="1"
                              className="form-control"
                              value={line.received_quantity}
                              onChange={(e) => updateLineField(idx, 'received_quantity', parseFloat(e.target.value) || 0)}
                              style={{ width: '100%', padding: '6px 8px', borderRadius: '4px' }}
                            />
                          </td>
                          <td style={{ padding: '8px 10px' }}>
                            <input
                              type="number"
                              min="0"
                              step="1"
                              className="form-control"
                              value={line.rejected_quantity}
                              onChange={(e) => updateLineField(idx, 'rejected_quantity', parseFloat(e.target.value) || 0)}
                              style={{ width: '100%', padding: '6px 8px', borderRadius: '4px', borderColor: line.rejected_quantity > 0 ? '#ef4444' : undefined }}
                              title="Damaged / Defective units sent to QUARANTINED bucket"
                            />
                          </td>
                          <td style={{ padding: '8px 10px' }}>
                            <input
                              type="number"
                              min="0"
                              step="0.01"
                              className="form-control"
                              value={line.unit_cost}
                              onChange={(e) => updateLineField(idx, 'unit_cost', parseFloat(e.target.value) || 0)}
                              style={{ width: '100%', padding: '6px 8px', borderRadius: '4px' }}
                            />
                          </td>
                          <td style={{ padding: '8px 10px' }}>
                            <input
                              type="text"
                              placeholder="Lot Code"
                              className="form-control"
                              value={line.batch_code}
                              onChange={(e) => updateLineField(idx, 'batch_code', e.target.value)}
                              style={{ width: '100%', padding: '6px 8px', borderRadius: '4px', fontSize: '0.75rem' }}
                            />
                          </td>
                          <td style={{ padding: '8px 10px' }}>
                            <input
                              type="date"
                              className="form-control"
                              value={line.expiry_date}
                              onChange={(e) => updateLineField(idx, 'expiry_date', e.target.value)}
                              style={{ width: '100%', padding: '6px 8px', borderRadius: '4px', fontSize: '0.75rem' }}
                            />
                          </td>
                          <td style={{ padding: '10px 14px', fontWeight: 600 }}>
                            ₹{lineTotal.toFixed(2)}
                          </td>
                          <td style={{ padding: '10px 14px' }}>
                            <button
                              onClick={() => removeLine(idx)}
                              style={{ background: 'transparent', border: 'none', color: '#ef4444', cursor: 'pointer' }}
                              title="Remove item"
                            >
                              <Trash2 size={16} />
                            </button>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}

            {/* Bottom Actions */}
            {lines.length > 0 && (
              <div style={{ padding: '16px 20px', borderTop: '1px solid var(--border-color)', display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '15px' }}>
                <div>
                  <span style={{ fontSize: '0.85rem', color: 'var(--text-muted)' }}>Estimated Inbound Total:</span>
                  <div style={{ fontSize: '1.4rem', fontWeight: 700, color: 'var(--accent)' }}>
                    ₹{totalAmount.toFixed(2)}
                  </div>
                </div>

                <div style={{ display: 'flex', gap: '10px' }}>
                  <button
                    onClick={() => handleSubmitGRN(false)}
                    className="btn btn-secondary"
                    disabled={submitting}
                  >
                    Save as Draft GRN
                  </button>
                  <button
                    onClick={() => handleSubmitGRN(true)}
                    className="btn btn-primary"
                    style={{ display: 'flex', alignItems: 'center', gap: '8px', backgroundColor: '#059669', borderColor: '#047857' }}
                    disabled={submitting}
                  >
                    <ShieldCheck size={18} />
                    Commit & Post to Inventory Ledger
                  </button>
                </div>
              </div>
            )}
          </div>
        </div>

        {/* Right Column: Reusable Barcode Scanner & Quick Stats */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: '20px' }}>
          {/* Barcode Scanner Component */}
          <div className="card" style={{ padding: '16px' }}>
            <h3 style={{ fontSize: '0.95rem', fontWeight: 600, display: 'flex', alignItems: 'center', gap: '8px', marginBottom: '12px' }}>
              <Barcode size={18} className="text-emerald-400" />
              Inbound Barcode Scanner
            </h3>
            <p style={{ fontSize: '0.75rem', color: 'var(--text-muted)', marginBottom: '12px' }}>
              Connect a USB scanner or type SKU barcode to immediately log received cartons.
            </p>
            <BarcodeScanner
              apiBase={apiBase}
              organizationId={organizationId}
              storeId={selectedStore?.id}
              onScanSuccess={handleScanSuccess}
              onScanError={(err) => setStatusMessage({ type: 'error', text: err })}
              placeholder="Scan barcode for receiving..."
            />
          </div>

          {/* Inbound Checklist / Ledger Guarantee Card */}
          <div className="card" style={{ padding: '16px' }}>
            <h4 style={{ fontSize: '0.85rem', fontWeight: 600, marginBottom: '8px', display: 'flex', alignItems: 'center', gap: '6px' }}>
              <CheckCircle2 size={16} className="text-emerald-400" />
              Single-Source Inventory Guarantee
            </h4>
            <ul style={{ fontSize: '0.75rem', color: 'var(--text-muted)', paddingLeft: '18px', margin: 0, lineHeight: 1.6 }}>
              <li>Received quantities post directly to <strong style={{ color: 'var(--text-primary)' }}>SELLABLE</strong> stock.</li>
              <li>Damaged units post to <strong style={{ color: 'var(--text-primary)' }}>QUARANTINED</strong> bucket.</li>
              <li>Perishables automatically register lot numbers and expiry dates for FEFO intelligence.</li>
              <li>Purchase Order statuses update automatically (<span style={{ color: 'var(--accent)' }}>PARTIALLY_RECEIVED</span> / <span style={{ color: '#10b981' }}>COMPLETED</span>).</li>
            </ul>
          </div>
        </div>
      </div>

      {/* Recent Goods Receipt Notes History */}
      <div className="card" style={{ padding: '16px 20px' }}>
        <h3 style={{ fontSize: '1rem', fontWeight: 600, marginBottom: '12px', display: 'flex', alignItems: 'center', gap: '8px' }}>
          <FileCheck size={18} className="text-emerald-400" />
          Recent Inbound Goods Receipts
        </h3>

        {recentGRNs.length === 0 ? (
          <div style={{ textAlign: 'center', padding: '24px', color: 'var(--text-muted)', fontSize: '0.85rem' }}>
            No goods receipt records found for this store.
          </div>
        ) : (
          <div style={{ overflowX: 'auto' }}>
            <table style={{ width: '100%', borderCollapse: 'collapse', textAlign: 'left', fontSize: '0.85rem' }}>
              <thead>
                <tr style={{ borderBottom: '1px solid var(--border-color)', color: 'var(--text-muted)' }}>
                  <th style={{ padding: '8px 12px' }}>GRN #</th>
                  <th style={{ padding: '8px 12px' }}>Date</th>
                  <th style={{ padding: '8px 12px' }}>Supplier</th>
                  <th style={{ padding: '8px 12px' }}>PO Reference</th>
                  <th style={{ padding: '8px 12px' }}>Accepted Units</th>
                  <th style={{ padding: '8px 12px' }}>Rejected Units</th>
                  <th style={{ padding: '8px 12px' }}>Total Amount</th>
                  <th style={{ padding: '8px 12px' }}>Status</th>
                  <th style={{ padding: '8px 12px', textAlign: 'right' }}>Actions</th>
                </tr>
              </thead>
              <tbody>
                {recentGRNs.map((g) => (
                  <tr key={g.id} style={{ borderBottom: '1px solid var(--border-color)' }}>
                    <td style={{ padding: '10px 12px', fontWeight: 600, fontFamily: 'monospace' }}>
                      {g.grn_number}
                    </td>
                    <td style={{ padding: '10px 12px' }}>{g.received_date}</td>
                    <td style={{ padding: '10px 12px' }}>{g.supplier_name || 'Supplier'}</td>
                    <td style={{ padding: '10px 12px', color: 'var(--accent)' }}>
                      {g.po_number || 'Direct GRN'}
                    </td>
                    <td style={{ padding: '10px 12px', fontWeight: 600, color: '#10b981' }}>
                      {parseFloat(g.total_received_units).toFixed(3)}
                    </td>
                    <td style={{ padding: '10px 12px', color: parseFloat(g.total_rejected_units) > 0 ? '#ef4444' : 'var(--text-muted)' }}>
                      {parseFloat(g.total_rejected_units).toFixed(3)}
                    </td>
                    <td style={{ padding: '10px 12px', fontWeight: 600 }}>
                      ₹{parseFloat(g.total_received_amount).toFixed(2)}
                    </td>
                    <td style={{ padding: '10px 12px' }}>
                      <span
                        className="badge"
                        style={{
                          backgroundColor:
                            g.status === 'RECEIVED'
                              ? 'rgba(16, 185, 129, 0.2)'
                              : g.status === 'CANCELLED'
                              ? 'rgba(239, 68, 68, 0.2)'
                              : 'rgba(245, 158, 11, 0.2)',
                          color:
                            g.status === 'RECEIVED'
                              ? '#34d399'
                              : g.status === 'CANCELLED'
                              ? '#f87171'
                              : '#fbbf24',
                          border: `1px solid ${
                            g.status === 'RECEIVED'
                              ? 'rgba(16, 185, 129, 0.4)'
                              : g.status === 'CANCELLED'
                              ? 'rgba(239, 68, 68, 0.4)'
                              : 'rgba(245, 158, 11, 0.4)'
                          }`
                        }}
                      >
                        {g.status}
                      </span>
                    </td>
                    <td style={{ padding: '10px 12px', textAlign: 'right' }}>
                      <div style={{ display: 'flex', gap: '6px', justifyContent: 'flex-end', alignItems: 'center' }}>
                        <button
                          type="button"
                          onClick={() => {
                            setEditingGrn(g);
                            setEditGrnInvoice(g.supplier_invoice_number || '');
                            setEditGrnDate(g.received_date || '');
                            setEditGrnNotes(g.notes || '');
                          }}
                          className="btn"
                          style={{ fontSize: '0.72rem', padding: '4px 8px' }}
                        >
                          Edit Invoice
                        </button>
                        {g.status === 'DRAFT' && (
                          <button
                            onClick={() => handleReceiveDraft(g.id)}
                            className="btn btn-primary"
                            style={{ fontSize: '0.75rem', padding: '4px 8px', backgroundColor: '#059669' }}
                          >
                            Post to Ledger
                          </button>
                        )}
                        {g.status === 'RECEIVED' && (
                          <span style={{ fontSize: '0.75rem', color: '#10b981', display: 'flex', alignItems: 'center', gap: '4px' }}>
                            <CheckCircle2 size={14} /> Ledger Posted
                          </span>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {editingGrn && (
        <div style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.6)', display: 'flex', alignItems: 'center', justifyContent: 'center', zIndex: 1000, padding: '20px' }}>
          <div className="card" style={{ maxWidth: '440px', width: '100%', padding: '24px' }}>
            <h3 style={{ margin: '0 0 14px 0', fontSize: '1.1rem' }}>Update GRN Invoice: {editingGrn.grn_number}</h3>
            <form onSubmit={handleUpdateGrnInvoice} style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
              <div>
                <label style={{ display: 'block', fontSize: '0.8rem', marginBottom: '4px' }}>Supplier Invoice Number</label>
                <input
                  type="text"
                  value={editGrnInvoice}
                  onChange={(e) => setEditGrnInvoice(e.target.value)}
                  placeholder="e.g. INV-SUP-2026-009"
                  style={{ width: '100%', padding: '8px 10px', borderRadius: '6px', border: '1px solid var(--border)', background: 'var(--bg-secondary)', color: 'var(--text-main)' }}
                />
              </div>
              <div>
                <label style={{ display: 'block', fontSize: '0.8rem', marginBottom: '4px' }}>Received Date</label>
                <input
                  type="date"
                  value={editGrnDate}
                  onChange={(e) => setEditGrnDate(e.target.value)}
                  style={{ width: '100%', padding: '8px 10px', borderRadius: '6px', border: '1px solid var(--border)', background: 'var(--bg-secondary)', color: 'var(--text-main)' }}
                />
              </div>
              <div>
                <label style={{ display: 'block', fontSize: '0.8rem', marginBottom: '4px' }}>Notes</label>
                <textarea
                  rows={3}
                  value={editGrnNotes}
                  onChange={(e) => setEditGrnNotes(e.target.value)}
                  style={{ width: '100%', padding: '8px 10px', borderRadius: '6px', border: '1px solid var(--border)', background: 'var(--bg-secondary)', color: 'var(--text-main)' }}
                />
              </div>
              <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '8px', marginTop: '8px' }}>
                <button type="button" className="btn" onClick={() => setEditingGrn(null)}>Cancel</button>
                <button type="submit" className="btn btn-primary" disabled={submitting}>Save Invoice</button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
