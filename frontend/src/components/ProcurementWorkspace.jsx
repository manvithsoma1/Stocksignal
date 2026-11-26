import React, { useState, useEffect } from 'react';
import { 
  Truck, 
  FileText, 
  Plus, 
  Search, 
  CheckCircle2, 
  AlertCircle, 
  Calendar, 
  Building2, 
  Store as StoreIcon, 
  X, 
  RefreshCw,
  Eye,
  Trash2,
  Clock,
  ShieldCheck,
  Ban
} from 'lucide-react';

export default function ProcurementWorkspace({ apiBase, organizationId, selectedStore }) {
  const [activeSubTab, setActiveSubTab] = useState('orders'); // 'orders' | 'suppliers'
  
  // Suppliers State
  const [suppliers, setSuppliers] = useState([]);
  const [suppliersLoading, setSuppliersLoading] = useState(false);
  const [supplierSearch, setSupplierSearch] = useState('');
  const [showAddSupplierModal, setShowAddSupplierModal] = useState(false);
  const [supplierFormData, setSupplierFormData] = useState({
    supplier_code: '',
    name: '',
    contact_person: '',
    email: '',
    phone: '',
    address: '',
    gstin: '',
    payment_terms_days: 30
  });

  // Purchase Orders State
  const [orders, setOrders] = useState([]);
  const [ordersLoading, setOrdersLoading] = useState(false);
  const [statusFilter, setStatusFilter] = useState('');
  const [showCreatePOModal, setShowCreatePOModal] = useState(false);
  const [selectedPO, setSelectedPO] = useState(null);
  const [poDetailLoading, setPoDetailLoading] = useState(false);

  // Products Cache for PO Line Creator
  const [catalogProducts, setCatalogProducts] = useState([]);
  const [poFormData, setPoFormData] = useState({
    supplier_id: '',
    store_id: '',
    po_number: '',
    expected_delivery_date: '',
    notes: '',
    lines: []
  });

  const [formError, setFormError] = useState(null);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (organizationId) {
      fetchSuppliers();
      fetchPurchaseOrders();
      fetchCatalogProducts();
    }
  }, [organizationId, selectedStore]);

  const fetchSuppliers = async () => {
    if (!organizationId) return;
    try {
      setSuppliersLoading(true);
      const params = new URLSearchParams({
        organization_id: organizationId,
        limit: '100'
      });
      if (supplierSearch.trim()) params.append('search', supplierSearch.trim());
      const res = await fetch(`${apiBase}/procurement/suppliers?${params.toString()}`);
      if (res.ok) {
        const data = await res.json();
        setSuppliers(data.items || []);
      }
    } catch (err) {
      console.error("Failed to fetch suppliers:", err);
    } finally {
      setSuppliersLoading(false);
    }
  };

  const fetchPurchaseOrders = async () => {
    if (!organizationId) return;
    try {
      setOrdersLoading(true);
      const params = new URLSearchParams({
        organization_id: organizationId,
        limit: '50'
      });
      if (selectedStore?.id) params.append('store_id', selectedStore.id);
      if (statusFilter) params.append('status', statusFilter);

      const res = await fetch(`${apiBase}/procurement/purchase-orders?${params.toString()}`);
      if (res.ok) {
        const data = await res.json();
        setOrders(data.items || []);
      }
    } catch (err) {
      console.error("Failed to fetch purchase orders:", err);
    } finally {
      setOrdersLoading(false);
    }
  };

  const fetchCatalogProducts = async () => {
    if (!organizationId) return;
    try {
      const res = await fetch(`${apiBase}/products?organization_id=${organizationId}&limit=100`);
      if (res.ok) {
        const data = await res.json();
        setCatalogProducts(data.items || []);
      }
    } catch (err) {
      console.error("Failed to load catalog products:", err);
    }
  };

  const handleCreateSupplier = async (e) => {
    e.preventDefault();
    if (!supplierFormData.supplier_code.trim() || !supplierFormData.name.trim()) {
      setFormError("Supplier Code and Name are required.");
      return;
    }

    try {
      setSubmitting(true);
      setFormError(null);
      const res = await fetch(`${apiBase}/procurement/suppliers`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          organization_id: organizationId,
          ...supplierFormData,
          payment_terms_days: parseInt(supplierFormData.payment_terms_days, 10) || 30
        })
      });

      if (res.ok) {
        setShowAddSupplierModal(false);
        setSupplierFormData({
          supplier_code: '',
          name: '',
          contact_person: '',
          email: '',
          phone: '',
          address: '',
          gstin: '',
          payment_terms_days: 30
        });
        fetchSuppliers();
      } else {
        const err = await res.json();
        setFormError(err.detail || "Could not register supplier.");
      }
    } catch (err) {
      setFormError(`Request failed: ${err.message}`);
    } finally {
      setSubmitting(false);
    }
  };

  const handleAddPOLine = () => {
    if (catalogProducts.length === 0) return;
    const defaultProd = catalogProducts[0];
    setPoFormData(prev => ({
      ...prev,
      lines: [
        ...prev.lines,
        {
          product_id: defaultProd.id,
          sku: defaultProd.sku,
          name: defaultProd.name,
          ordered_quantity: 10,
          unit_cost: Number(defaultProd.base_purchase_price || 0),
          tax_rate_pct: Number(defaultProd.tax_rate_pct || 0)
        }
      ]
    }));
  };

  const handleRemovePOLine = (index) => {
    setPoFormData(prev => ({
      ...prev,
      lines: prev.lines.filter((_, i) => i !== index)
    }));
  };

  const handleUpdatePOLine = (index, field, value) => {
    setPoFormData(prev => {
      const updatedLines = [...prev.lines];
      const current = updatedLines[index];
      if (field === 'product_id') {
        const prod = catalogProducts.find(p => p.id === value);
        if (prod) {
          updatedLines[index] = {
            ...current,
            product_id: prod.id,
            sku: prod.sku,
            name: prod.name,
            unit_cost: Number(prod.base_purchase_price || 0),
            tax_rate_pct: Number(prod.tax_rate_pct || 0)
          };
        }
      } else {
        updatedLines[index] = { ...current, [field]: value };
      }
      return { ...prev, lines: updatedLines };
    });
  };

  const handleCreatePO = async (e) => {
    e.preventDefault();
    if (!poFormData.supplier_id) {
      setFormError("Please select a supplier.");
      return;
    }
    if (poFormData.lines.length === 0) {
      setFormError("Please add at least one line item.");
      return;
    }

    try {
      setSubmitting(true);
      setFormError(null);
      const payload = {
        organization_id: organizationId,
        store_id: selectedStore?.id,
        supplier_id: poFormData.supplier_id,
        po_number: poFormData.po_number.trim() || null,
        expected_delivery_date: poFormData.expected_delivery_date || null,
        notes: poFormData.notes.trim() || null,
        lines: poFormData.lines.map(l => ({
          product_id: l.product_id,
          ordered_quantity: Number(l.ordered_quantity).toFixed(3),
          unit_cost: Number(l.unit_cost).toFixed(3),
          tax_rate_pct: Number(l.tax_rate_pct).toFixed(2)
        }))
      };

      const res = await fetch(`${apiBase}/procurement/purchase-orders`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });

      if (res.ok) {
        setShowCreatePOModal(false);
        setPoFormData({
          supplier_id: '',
          store_id: '',
          po_number: '',
          expected_delivery_date: '',
          notes: '',
          lines: []
        });
        fetchPurchaseOrders();
      } else {
        const err = await res.json();
        setFormError(err.detail || "Failed to create Purchase Order.");
      }
    } catch (err) {
      setFormError(`Request failed: ${err.message}`);
    } finally {
      setSubmitting(false);
    }
  };

  const handleViewPODetails = async (poId) => {
    try {
      setPoDetailLoading(true);
      const res = await fetch(`${apiBase}/procurement/purchase-orders/${poId}?organization_id=${organizationId}`);
      if (res.ok) {
        const data = await res.json();
        setSelectedPO(data);
      }
    } catch (err) {
      alert(`Could not load PO details: ${err.message}`);
    } finally {
      setPoDetailLoading(false);
    }
  };

  const handleTransitionStatus = async (poId, targetStatus) => {
    if (!window.confirm(`Are you sure you want to change status to "${targetStatus}"?`)) return;

    try {
      const res = await fetch(`${apiBase}/procurement/purchase-orders/${poId}/status?organization_id=${organizationId}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ status: targetStatus })
      });
      if (res.ok) {
        const updated = await res.json();
        setSelectedPO(updated);
        fetchPurchaseOrders();
      } else {
        const err = await res.json();
        alert(`Status update failed: ${err.detail}`);
      }
    } catch (err) {
      alert(`Error updating status: ${err.message}`);
    }
  };

  // Helper for status badge styling
  const getStatusBadge = (status) => {
    switch (status) {
      case 'DRAFT': return <span className="badge badge-watch">DRAFT</span>;
      case 'ISSUED': return <span className="badge badge-ok">ISSUED</span>;
      case 'PARTIALLY_RECEIVED': return <span className="badge badge-high">PARTIAL</span>;
      case 'COMPLETED': return <span className="badge badge-safe">COMPLETED</span>;
      case 'CANCELLED': return <span className="badge badge-critical">CANCELLED</span>;
      default: return <span className="badge">{status}</span>;
    }
  };

  return (
    <div>
      {/* Top Banner & Navigation Subtabs */}
      <div className="card" style={{ marginBottom: '20px', padding: '16px 20px' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '12px' }}>
          <div>
            <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
              <Truck size={22} color="var(--accent)" />
              <strong style={{ fontSize: '1.2rem' }}>Procurement & Purchase Orders</strong>
              <span className="badge badge-safe">Phase 3: Vendor Contracts</span>
            </div>
            <p style={{ fontSize: '0.8rem', color: 'var(--text-muted)', marginTop: '2px' }}>
              Vendor directory, Purchase Order lifecycle management & automated GST cost computation
            </p>
          </div>

          <div style={{ display: 'flex', gap: '8px' }}>
            {activeSubTab === 'orders' ? (
              <button
                type="button"
                className="btn btn-primary"
                onClick={() => {
                  setShowCreatePOModal(true);
                  if (poFormData.lines.length === 0) handleAddPOLine();
                }}
                style={{ display: 'flex', alignItems: 'center', gap: '6px', fontSize: '0.85rem' }}
              >
                <Plus size={15} />
                <span>Create Purchase Order</span>
              </button>
            ) : (
              <button
                type="button"
                className="btn btn-primary"
                onClick={() => setShowAddSupplierModal(true)}
                style={{ display: 'flex', alignItems: 'center', gap: '6px', fontSize: '0.85rem' }}
              >
                <Plus size={15} />
                <span>Register Supplier</span>
              </button>
            )}
          </div>
        </div>

        {/* Subtabs Bar */}
        <div style={{ display: 'flex', gap: '16px', marginTop: '16px', borderTop: '1px solid var(--border)', paddingTop: '12px' }}>
          <button
            type="button"
            onClick={() => setActiveSubTab('orders')}
            style={{
              background: 'none',
              border: 'none',
              padding: '6px 12px',
              fontSize: '0.9rem',
              fontWeight: 600,
              cursor: 'pointer',
              color: activeSubTab === 'orders' ? 'var(--accent)' : 'var(--text-muted)',
              borderBottom: activeSubTab === 'orders' ? '2px solid var(--accent)' : '2px solid transparent'
            }}
          >
            <FileText size={15} style={{ display: 'inline', marginRight: '6px' }} />
            Purchase Orders ({orders.length})
          </button>

          <button
            type="button"
            onClick={() => setActiveSubTab('suppliers')}
            style={{
              background: 'none',
              border: 'none',
              padding: '6px 12px',
              fontSize: '0.9rem',
              fontWeight: 600,
              cursor: 'pointer',
              color: activeSubTab === 'suppliers' ? 'var(--accent)' : 'var(--text-muted)',
              borderBottom: activeSubTab === 'suppliers' ? '2px solid var(--accent)' : '2px solid transparent'
            }}
          >
            <Building2 size={15} style={{ display: 'inline', marginRight: '6px' }} />
            Suppliers Directory ({suppliers.length})
          </button>
        </div>
      </div>

      {/* SUBTAB 1: PURCHASE ORDERS */}
      {activeSubTab === 'orders' && (
        <div className="card" style={{ padding: '0px', overflow: 'hidden' }}>
          <div style={{ padding: '14px 18px', borderBottom: '1px solid var(--border)', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <div style={{ display: 'flex', gap: '12px', alignItems: 'center' }}>
              <strong style={{ fontSize: '0.95rem' }}>Purchase Orders</strong>
              <select
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                style={{
                  background: 'var(--bg-secondary)',
                  color: 'var(--text-main)',
                  border: '1px solid var(--border)',
                  padding: '4px 8px',
                  borderRadius: '6px',
                  fontSize: '0.8rem'
                }}
              >
                <option value="">All Statuses</option>
                <option value="DRAFT">DRAFT</option>
                <option value="ISSUED">ISSUED</option>
                <option value="COMPLETED">COMPLETED</option>
                <option value="CANCELLED">CANCELLED</option>
              </select>
            </div>

            <button 
              className="btn" 
              onClick={fetchPurchaseOrders} 
              disabled={ordersLoading}
              style={{ padding: '4px 10px', fontSize: '0.78rem', background: 'var(--bg-secondary)', color: 'var(--text-main)', border: '1px solid var(--border)' }}
            >
              <RefreshCw size={12} className={ordersLoading ? 'spin' : ''} style={{ display: 'inline', marginRight: '4px' }} />
              Refresh
            </button>
          </div>

          {ordersLoading ? (
            <div style={{ padding: '40px', textAlign: 'center', color: 'var(--text-muted)' }}>
              Loading purchase orders...
            </div>
          ) : orders.length === 0 ? (
            <div style={{ padding: '40px', textAlign: 'center', color: 'var(--text-muted)' }}>
              <FileText size={32} style={{ display: 'block', margin: '0 auto 8px', opacity: 0.3 }} />
              No purchase orders found. Click "Create Purchase Order" to issue an order to a supplier.
            </div>
          ) : (
            <div style={{ overflowX: 'auto' }}>
              <table>
                <thead>
                  <tr>
                    <th>PO Number</th>
                    <th>Supplier</th>
                    <th>Store</th>
                    <th>Order Date</th>
                    <th>Expected By</th>
                    <th style={{ textAlign: 'center' }}>Lines</th>
                    <th style={{ textAlign: 'right' }}>Total (₹)</th>
                    <th style={{ textAlign: 'center' }}>Status</th>
                    <th style={{ textAlign: 'center' }}>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {orders.map((po) => (
                    <tr key={po.id}>
                      <td>
                        <code style={{ fontWeight: 600, color: 'var(--accent)' }}>{po.po_number}</code>
                      </td>
                      <td>
                        <div style={{ fontWeight: 500 }}>{po.supplier_name || '—'}</div>
                      </td>
                      <td>
                        <span style={{ fontSize: '0.85rem' }}>{po.store_name || '—'}</span>
                      </td>
                      <td>
                        <span style={{ fontSize: '0.85rem', color: 'var(--text-muted)' }}>{po.order_date}</span>
                      </td>
                      <td>
                        <span style={{ fontSize: '0.85rem', color: 'var(--text-muted)' }}>{po.expected_delivery_date || '—'}</span>
                      </td>
                      <td style={{ textAlign: 'center' }}>
                        <span style={{ fontSize: '0.85rem', fontWeight: 600 }}>{po.lines_count}</span>
                      </td>
                      <td style={{ textAlign: 'right', fontWeight: 600 }}>
                        ₹{Number(po.total_amount).toFixed(2)}
                      </td>
                      <td style={{ textAlign: 'center' }}>
                        {getStatusBadge(po.status)}
                      </td>
                      <td style={{ textAlign: 'center' }}>
                        <button
                          type="button"
                          className="btn"
                          onClick={() => handleViewPODetails(po.id)}
                          style={{
                            padding: '3px 8px',
                            fontSize: '0.75rem',
                            background: 'var(--bg-secondary)',
                            color: 'var(--text-main)',
                            border: '1px solid var(--border)'
                          }}
                        >
                          <Eye size={12} style={{ display: 'inline', marginRight: '4px' }} />
                          View
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {/* SUBTAB 2: SUPPLIERS DIRECTORY */}
      {activeSubTab === 'suppliers' && (
        <div className="card" style={{ padding: '0px', overflow: 'hidden' }}>
          <div style={{ padding: '14px 18px', borderBottom: '1px solid var(--border)', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <div style={{ display: 'flex', gap: '8px', alignItems: 'center', width: '300px' }}>
              <Search size={15} color="var(--text-muted)" />
              <input
                type="text"
                placeholder="Search suppliers..."
                value={supplierSearch}
                onChange={(e) => setSupplierSearch(e.target.value)}
                onKeyDown={(e) => e.key === 'Enter' && fetchSuppliers()}
                style={{
                  width: '100%',
                  padding: '4px 8px',
                  borderRadius: '6px',
                  border: '1px solid var(--border)',
                  background: 'var(--bg-secondary)',
                  color: 'var(--text-main)',
                  fontSize: '0.85rem'
                }}
              />
            </div>
            <button 
              className="btn" 
              onClick={fetchSuppliers} 
              disabled={suppliersLoading}
              style={{ padding: '4px 10px', fontSize: '0.78rem', background: 'var(--bg-secondary)', color: 'var(--text-main)', border: '1px solid var(--border)' }}
            >
              <RefreshCw size={12} className={suppliersLoading ? 'spin' : ''} style={{ display: 'inline', marginRight: '4px' }} />
              Refresh
            </button>
          </div>

          {suppliersLoading ? (
            <div style={{ padding: '40px', textAlign: 'center', color: 'var(--text-muted)' }}>
              Loading suppliers...
            </div>
          ) : suppliers.length === 0 ? (
            <div style={{ padding: '40px', textAlign: 'center', color: 'var(--text-muted)' }}>
              <Building2 size={32} style={{ display: 'block', margin: '0 auto 8px', opacity: 0.3 }} />
              No suppliers found. Click "Register Supplier" to create your first vendor.
            </div>
          ) : (
            <div style={{ overflowX: 'auto' }}>
              <table>
                <thead>
                  <tr>
                    <th>Supplier Code</th>
                    <th>Supplier Name</th>
                    <th>Contact Person</th>
                    <th>Contact Phone / Email</th>
                    <th>GSTIN</th>
                    <th style={{ textAlign: 'center' }}>Credit Terms</th>
                    <th style={{ textAlign: 'center' }}>Status</th>
                  </tr>
                </thead>
                <tbody>
                  {suppliers.map((s) => (
                    <tr key={s.id}>
                      <td>
                        <code style={{ fontWeight: 600, color: 'var(--accent)' }}>{s.supplier_code}</code>
                      </td>
                      <td>
                        <div style={{ fontWeight: 500 }}>{s.name}</div>
                      </td>
                      <td>
                        <span>{s.contact_person || '—'}</span>
                      </td>
                      <td>
                        <div style={{ fontSize: '0.82rem' }}>{s.phone || '—'}</div>
                        {s.email && <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>{s.email}</div>}
                      </td>
                      <td>
                        <code>{s.gstin || '—'}</code>
                      </td>
                      <td style={{ textAlign: 'center' }}>
                        <span style={{ fontSize: '0.85rem' }}>{s.payment_terms_days} days</span>
                      </td>
                      <td style={{ textAlign: 'center' }}>
                        <span className={`badge ${s.is_active ? 'badge-safe' : 'badge-watch'}`}>
                          {s.is_active ? 'ACTIVE' : 'INACTIVE'}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {/* CREATE SUPPLIER MODAL */}
      {showAddSupplierModal && (
        <div style={{
          position: 'fixed',
          top: 0, left: 0, right: 0, bottom: 0,
          backgroundColor: 'rgba(0, 0, 0, 0.5)',
          display: 'flex', alignItems: 'center', justifyContent: 'center',
          zIndex: 1000
        }}>
          <div style={{
            background: 'var(--bg-card)',
            borderRadius: '12px',
            border: '1px solid var(--border)',
            width: '100%',
            maxWidth: '520px',
            padding: '24px'
          }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '16px' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                <Building2 size={20} color="var(--accent)" />
                <h3 style={{ fontSize: '1.1rem', fontWeight: 600 }}>Register New Supplier</h3>
              </div>
              <button
                type="button"
                onClick={() => setShowAddSupplierModal(false)}
                style={{ background: 'none', border: 'none', cursor: 'pointer', color: 'var(--text-muted)' }}
              >
                <X size={18} />
              </button>
            </div>

            {formError && (
              <div style={{ padding: '8px 12px', background: 'rgba(220,38,38,0.08)', color: 'var(--danger)', borderRadius: '6px', marginBottom: '14px', fontSize: '0.85rem' }}>
                {formError}
              </div>
            )}

            <form onSubmit={handleCreateSupplier}>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '12px', marginBottom: '12px' }}>
                <div>
                  <label style={{ display: 'block', fontSize: '0.8rem', fontWeight: 500, marginBottom: '4px' }}>
                    Supplier Code *
                  </label>
                  <input
                    type="text"
                    required
                    placeholder="e.g. SUP-AMUL-01"
                    value={supplierFormData.supplier_code}
                    onChange={(e) => setSupplierFormData({...supplierFormData, supplier_code: e.target.value})}
                    style={{ width: '100%', padding: '8px', borderRadius: '6px', border: '1px solid var(--border)', background: 'var(--bg-secondary)', color: 'var(--text-main)' }}
                  />
                </div>
                <div>
                  <label style={{ display: 'block', fontSize: '0.8rem', fontWeight: 500, marginBottom: '4px' }}>
                    Supplier Name *
                  </label>
                  <input
                    type="text"
                    required
                    placeholder="e.g. Gujarat Co-op Milk Federation"
                    value={supplierFormData.name}
                    onChange={(e) => setSupplierFormData({...supplierFormData, name: e.target.value})}
                    style={{ width: '100%', padding: '8px', borderRadius: '6px', border: '1px solid var(--border)', background: 'var(--bg-secondary)', color: 'var(--text-main)' }}
                  />
                </div>
              </div>

              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '12px', marginBottom: '12px' }}>
                <div>
                  <label style={{ display: 'block', fontSize: '0.8rem', fontWeight: 500, marginBottom: '4px' }}>
                    Contact Person
                  </label>
                  <input
                    type="text"
                    placeholder="e.g. Rajesh Kumar"
                    value={supplierFormData.contact_person}
                    onChange={(e) => setSupplierFormData({...supplierFormData, contact_person: e.target.value})}
                    style={{ width: '100%', padding: '8px', borderRadius: '6px', border: '1px solid var(--border)', background: 'var(--bg-secondary)', color: 'var(--text-main)' }}
                  />
                </div>
                <div>
                  <label style={{ display: 'block', fontSize: '0.8rem', fontWeight: 500, marginBottom: '4px' }}>
                    Phone
                  </label>
                  <input
                    type="text"
                    placeholder="e.g. +91 98765 43210"
                    value={supplierFormData.phone}
                    onChange={(e) => setSupplierFormData({...supplierFormData, phone: e.target.value})}
                    style={{ width: '100%', padding: '8px', borderRadius: '6px', border: '1px solid var(--border)', background: 'var(--bg-secondary)', color: 'var(--text-main)' }}
                  />
                </div>
              </div>

              <div style={{ display: 'grid', gridTemplateColumns: '2fr 1fr', gap: '12px', marginBottom: '16px' }}>
                <div>
                  <label style={{ display: 'block', fontSize: '0.8rem', fontWeight: 500, marginBottom: '4px' }}>
                    GSTIN
                  </label>
                  <input
                    type="text"
                    placeholder="e.g. 29AAAAA0000A1Z5"
                    value={supplierFormData.gstin}
                    onChange={(e) => setSupplierFormData({...supplierFormData, gstin: e.target.value})}
                    style={{ width: '100%', padding: '8px', borderRadius: '6px', border: '1px solid var(--border)', background: 'var(--bg-secondary)', color: 'var(--text-main)' }}
                  />
                </div>
                <div>
                  <label style={{ display: 'block', fontSize: '0.8rem', fontWeight: 500, marginBottom: '4px' }}>
                    Payment Terms
                  </label>
                  <input
                    type="number"
                    min="0"
                    value={supplierFormData.payment_terms_days}
                    onChange={(e) => setSupplierFormData({...supplierFormData, payment_terms_days: e.target.value})}
                    style={{ width: '100%', padding: '8px', borderRadius: '6px', border: '1px solid var(--border)', background: 'var(--bg-secondary)', color: 'var(--text-main)' }}
                  />
                </div>
              </div>

              <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '10px' }}>
                <button
                  type="button"
                  className="btn"
                  onClick={() => setShowAddSupplierModal(false)}
                  style={{ background: 'transparent', color: 'var(--text-main)', border: '1px solid var(--border)' }}
                >
                  Cancel
                </button>
                <button type="submit" className="btn btn-primary" disabled={submitting}>
                  {submitting ? 'Registering...' : 'Save Supplier'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* CREATE PURCHASE ORDER MODAL */}
      {showCreatePOModal && (
        <div style={{
          position: 'fixed',
          top: 0, left: 0, right: 0, bottom: 0,
          backgroundColor: 'rgba(0, 0, 0, 0.5)',
          display: 'flex', alignItems: 'center', justifyContent: 'center',
          zIndex: 1000
        }}>
          <div style={{
            background: 'var(--bg-card)',
            borderRadius: '12px',
            border: '1px solid var(--border)',
            width: '100%',
            maxWidth: '750px',
            maxHeight: '90vh',
            overflowY: 'auto',
            padding: '24px'
          }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '16px' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                <FileText size={20} color="var(--accent)" />
                <h3 style={{ fontSize: '1.15rem', fontWeight: 600 }}>Create New Purchase Order</h3>
              </div>
              <button
                type="button"
                onClick={() => setShowCreatePOModal(false)}
                style={{ background: 'none', border: 'none', cursor: 'pointer', color: 'var(--text-muted)' }}
              >
                <X size={18} />
              </button>
            </div>

            {formError && (
              <div style={{ padding: '8px 12px', background: 'rgba(220,38,38,0.08)', color: 'var(--danger)', borderRadius: '6px', marginBottom: '14px', fontSize: '0.85rem' }}>
                {formError}
              </div>
            )}

            <form onSubmit={handleCreatePO}>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: '12px', marginBottom: '14px' }}>
                <div>
                  <label style={{ display: 'block', fontSize: '0.8rem', fontWeight: 500, marginBottom: '4px' }}>
                    Supplier *
                  </label>
                  <select
                    required
                    value={poFormData.supplier_id}
                    onChange={(e) => setPoFormData({...poFormData, supplier_id: e.target.value})}
                    style={{ width: '100%', padding: '8px', borderRadius: '6px', border: '1px solid var(--border)', background: 'var(--bg-secondary)', color: 'var(--text-main)' }}
                  >
                    <option value="">Select Supplier</option>
                    {suppliers.map(s => (
                      <option key={s.id} value={s.id}>{s.name} ({s.supplier_code})</option>
                    ))}
                  </select>
                </div>

                <div>
                  <label style={{ display: 'block', fontSize: '0.8rem', fontWeight: 500, marginBottom: '4px' }}>
                    Destination Store
                  </label>
                  <input
                    type="text"
                    disabled
                    value={selectedStore ? `${selectedStore.name} (${selectedStore.store_code})` : 'Default Store'}
                    style={{ width: '100%', padding: '8px', borderRadius: '6px', border: '1px solid var(--border)', background: 'var(--bg-secondary)', color: 'var(--text-muted)' }}
                  />
                </div>

                <div>
                  <label style={{ display: 'block', fontSize: '0.8rem', fontWeight: 500, marginBottom: '4px' }}>
                    Expected Delivery Date
                  </label>
                  <input
                    type="date"
                    value={poFormData.expected_delivery_date}
                    onChange={(e) => setPoFormData({...poFormData, expected_delivery_date: e.target.value})}
                    style={{ width: '100%', padding: '8px', borderRadius: '6px', border: '1px solid var(--border)', background: 'var(--bg-secondary)', color: 'var(--text-main)' }}
                  />
                </div>
              </div>

              {/* Line Items Creator */}
              <div style={{ borderTop: '1px solid var(--border)', paddingTop: '14px', marginBottom: '16px' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '10px' }}>
                  <strong style={{ fontSize: '0.9rem' }}>Order Line Items ({poFormData.lines.length})</strong>
                  <button
                    type="button"
                    className="btn"
                    onClick={handleAddPOLine}
                    style={{ padding: '4px 10px', fontSize: '0.78rem', background: 'var(--bg-secondary)', color: 'var(--text-main)', border: '1px solid var(--border)' }}
                  >
                    <Plus size={12} style={{ display: 'inline', marginRight: '4px' }} />
                    Add Product Line
                  </button>
                </div>

                {poFormData.lines.map((line, idx) => (
                  <div 
                    key={idx}
                    style={{
                      display: 'grid',
                      gridTemplateColumns: '3fr 1.2fr 1.2fr 1fr 30px',
                      gap: '8px',
                      alignItems: 'center',
                      padding: '8px',
                      background: 'var(--bg-secondary)',
                      borderRadius: '6px',
                      marginBottom: '8px'
                    }}
                  >
                    <select
                      value={line.product_id}
                      onChange={(e) => handleUpdatePOLine(idx, 'product_id', e.target.value)}
                      style={{ padding: '6px', borderRadius: '4px', border: '1px solid var(--border)', background: 'var(--bg-card)', color: 'var(--text-main)', fontSize: '0.85rem' }}
                    >
                      {catalogProducts.map(p => (
                        <option key={p.id} value={p.id}>{p.name} ({p.sku})</option>
                      ))}
                    </select>

                    <div>
                      <input
                        type="number"
                        min="1"
                        placeholder="Qty"
                        value={line.ordered_quantity}
                        onChange={(e) => handleUpdatePOLine(idx, 'ordered_quantity', e.target.value)}
                        style={{ width: '100%', padding: '6px', borderRadius: '4px', border: '1px solid var(--border)', background: 'var(--bg-card)', color: 'var(--text-main)', fontSize: '0.85rem' }}
                      />
                    </div>

                    <div>
                      <input
                        type="number"
                        step="0.01"
                        min="0"
                        placeholder="Cost"
                        value={line.unit_cost}
                        onChange={(e) => handleUpdatePOLine(idx, 'unit_cost', e.target.value)}
                        style={{ width: '100%', padding: '6px', borderRadius: '4px', border: '1px solid var(--border)', background: 'var(--bg-card)', color: 'var(--text-main)', fontSize: '0.85rem' }}
                      />
                    </div>

                    <div style={{ textAlign: 'right', fontSize: '0.85rem', fontWeight: 600 }}>
                      ₹{(Number(line.ordered_quantity) * Number(line.unit_cost) * (1 + Number(line.tax_rate_pct) / 100)).toFixed(2)}
                    </div>

                    <button
                      type="button"
                      onClick={() => handleRemovePOLine(idx)}
                      style={{ background: 'none', border: 'none', cursor: 'pointer', color: 'var(--danger)', opacity: 0.8 }}
                    >
                      <Trash2 size={14} />
                    </button>
                  </div>
                ))}
              </div>

              <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '10px' }}>
                <button
                  type="button"
                  className="btn"
                  onClick={() => setShowCreatePOModal(false)}
                  style={{ background: 'transparent', color: 'var(--text-main)', border: '1px solid var(--border)' }}
                >
                  Cancel
                </button>
                <button type="submit" className="btn btn-primary" disabled={submitting}>
                  {submitting ? 'Generating PO...' : 'Create Purchase Order (Draft)'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* VIEW PO DETAILS MODAL */}
      {selectedPO && (
        <div style={{
          position: 'fixed',
          top: 0, left: 0, right: 0, bottom: 0,
          backgroundColor: 'rgba(0, 0, 0, 0.5)',
          display: 'flex', alignItems: 'center', justifyContent: 'center',
          zIndex: 1000
        }}>
          <div style={{
            background: 'var(--bg-card)',
            borderRadius: '12px',
            border: '1px solid var(--border)',
            width: '100%',
            maxWidth: '680px',
            maxHeight: '90vh',
            overflowY: 'auto',
            padding: '24px'
          }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '16px' }}>
              <div>
                <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
                  <h3 style={{ fontSize: '1.2rem', fontWeight: 700 }}>PO: {selectedPO.po_number}</h3>
                  {getStatusBadge(selectedPO.status)}
                </div>
                <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)', marginTop: '2px' }}>
                  Supplier: <strong>{selectedPO.supplier_name}</strong> • Store: <strong>{selectedPO.store_name}</strong>
                </div>
              </div>
              <button
                type="button"
                onClick={() => setSelectedPO(null)}
                style={{ background: 'none', border: 'none', cursor: 'pointer', color: 'var(--text-muted)' }}
              >
                <X size={20} />
              </button>
            </div>

            {/* Line items table */}
            <div style={{ marginBottom: '16px', overflowX: 'auto' }}>
              <table>
                <thead>
                  <tr>
                    <th>Product / SKU</th>
                    <th style={{ textAlign: 'right' }}>Ordered</th>
                    <th style={{ textAlign: 'right' }}>Unit Cost</th>
                    <th style={{ textAlign: 'center' }}>GST</th>
                    <th style={{ textAlign: 'right' }}>Line Total</th>
                  </tr>
                </thead>
                <tbody>
                  {selectedPO.lines?.map((line) => (
                    <tr key={line.id}>
                      <td>
                        <div style={{ fontWeight: 500 }}>{line.product_name}</div>
                        <code style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>{line.product_sku}</code>
                      </td>
                      <td style={{ textAlign: 'right', fontWeight: 600 }}>
                        {Number(line.ordered_quantity).toFixed(0)}
                      </td>
                      <td style={{ textAlign: 'right' }}>
                        ₹{Number(line.unit_cost).toFixed(2)}
                      </td>
                      <td style={{ textAlign: 'center' }}>
                        {Number(line.tax_rate_pct).toFixed(1)}%
                      </td>
                      <td style={{ textAlign: 'right', fontWeight: 600 }}>
                        ₹{Number(line.line_total).toFixed(2)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {/* Summary */}
            <div style={{ background: 'var(--bg-secondary)', padding: '12px 16px', borderRadius: '8px', marginBottom: '16px', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <span style={{ fontSize: '0.9rem', color: 'var(--text-muted)' }}>Total Procurement Cost:</span>
              <strong style={{ fontSize: '1.2rem', color: 'var(--accent)' }}>₹{Number(selectedPO.total_amount).toFixed(2)}</strong>
            </div>

            {/* Status Actions */}
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', borderTop: '1px solid var(--border)', paddingTop: '16px' }}>
              <div>
                {selectedPO.status === 'DRAFT' && (
                  <button
                    type="button"
                    className="btn btn-primary"
                    onClick={() => handleTransitionStatus(selectedPO.id, 'ISSUED')}
                    style={{ fontSize: '0.85rem' }}
                  >
                    Issue Purchase Order
                  </button>
                )}
                {selectedPO.status === 'ISSUED' && (
                  <span style={{ fontSize: '0.85rem', color: 'var(--success)', display: 'flex', alignItems: 'center', gap: '6px' }}>
                    <CheckCircle2 size={16} />
                    <span>Order Issued to Supplier. Awaiting Goods Receiving (Phase 4).</span>
                  </span>
                )}
              </div>

              <div style={{ display: 'flex', gap: '8px' }}>
                {(selectedPO.status === 'DRAFT' || selectedPO.status === 'ISSUED') && (
                  <button
                    type="button"
                    className="btn"
                    onClick={() => handleTransitionStatus(selectedPO.id, 'CANCELLED')}
                    style={{ background: 'rgba(220,38,38,0.1)', color: 'var(--danger)', border: '1px solid var(--border)', fontSize: '0.85rem' }}
                  >
                    Cancel Order
                  </button>
                )}
                <button
                  type="button"
                  className="btn"
                  onClick={() => setSelectedPO(null)}
                  style={{ background: 'transparent', color: 'var(--text-main)', border: '1px solid var(--border)', fontSize: '0.85rem' }}
                >
                  Close
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

