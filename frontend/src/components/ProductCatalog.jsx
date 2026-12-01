import React, { useState, useEffect } from 'react';
import { 
  Package, 
  Search, 
  Plus, 
  Barcode as BarcodeIcon, 
  CheckCircle2, 
  AlertCircle, 
  RefreshCw, 
  SlidersHorizontal,
  Tag,
  DollarSign,
  Store as StoreIcon,
  X
} from 'lucide-react';

export default function ProductCatalog({ apiBase, organizationId, selectedStore }) {
  const [products, setProducts] = useState([]);
  const [totalProducts, setTotalProducts] = useState(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  // Filters & Pagination
  const [searchQuery, setSearchQuery] = useState('');
  const [categoryFilter, setCategoryFilter] = useState('');
  const [page, setPage] = useState(0);
  const pageSize = 15;

  // Modals
  const [showCreateModal, setShowCreateModal] = useState(false);
  const [selectedProductForBarcodes, setSelectedProductForBarcodes] = useState(null);
  const [orgStores, setOrgStores] = useState([]);

  // Quick Barcode Lookup / Price Resolver
  const [testBarcode, setTestBarcode] = useState('');
  const [lookupResult, setLookupResult] = useState(null);
  const [lookupLoading, setLookupLoading] = useState(false);
  const [lookupError, setLookupError] = useState(null);

  // New Product Form State
  const [formData, setFormData] = useState({
    sku: '',
    name: '',
    category: '',
    brand: '',
    base_purchase_price: '0.000',
    base_selling_price: '0.000',
    tax_rate_pct: '18.00',
    initial_barcode: '',
    barcode_type: 'EAN13',
    target_store_id: selectedStore?.id || 'ALL'
  });
  const [formSubmitting, setFormSubmitting] = useState(false);
  const [formError, setFormError] = useState(null);

  // New Barcode Form State (for existing product)
  const [newBarcodeVal, setNewBarcodeVal] = useState('');
  const [newBarcodeType, setNewBarcodeType] = useState('EAN13');
  const [newBarcodePrimary, setNewBarcodePrimary] = useState(false);
  const [barcodeActionLoading, setBarcodeActionLoading] = useState(false);
  const [barcodeActionError, setBarcodeActionError] = useState(null);

  // Edit Product Modal State
  const [editingProduct, setEditingProduct] = useState(null);
  const [editFormData, setEditFormData] = useState({
    name: '',
    category: '',
    brand: '',
    unit_of_measure: 'unit',
    base_purchase_price: '0.000',
    base_selling_price: '0.000',
    tax_rate_pct: '18.00',
    status: 'ACTIVE'
  });
  const [editSubmitting, setEditSubmitting] = useState(false);
  const [editError, setEditError] = useState(null);

  const handleOpenEditModal = (p) => {
    setEditingProduct(p);
    setEditFormData({
      name: p.name || '',
      category: p.category || '',
      brand: p.brand || '',
      unit_of_measure: p.unit_of_measure || 'unit',
      base_purchase_price: String(p.base_purchase_price || '0.000'),
      base_selling_price: String(p.base_selling_price || '0.000'),
      tax_rate_pct: String(p.tax_rate_pct || '18.00'),
      status: p.status || 'ACTIVE'
    });
    setEditError(null);
  };

  const handleSaveEditProduct = async (e) => {
    e.preventDefault();
    if (!editingProduct || !organizationId) return;

    try {
      setEditSubmitting(true);
      setEditError(null);

      const res = await fetch(`${apiBase}/products/${editingProduct.id}?organization_id=${organizationId}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          name: editFormData.name.trim(),
          category: editFormData.category.trim() || undefined,
          brand: editFormData.brand.trim() || undefined,
          unit_of_measure: editFormData.unit_of_measure.trim() || 'unit',
          base_purchase_price: parseFloat(editFormData.base_purchase_price) || 0,
          base_selling_price: parseFloat(editFormData.base_selling_price) || 0,
          tax_rate_pct: parseFloat(editFormData.tax_rate_pct) || 0,
          status: editFormData.status
        })
      });

      if (!res.ok) {
        const err = await res.json();
        throw new Error(err.detail || 'Failed to update product details');
      }

      setEditingProduct(null);
      fetchProducts();
    } catch (err) {
      setEditError(err.message);
    } finally {
      setEditSubmitting(false);
    }
  };


  useEffect(() => {
    if (organizationId) {
      fetchProducts();
    }
  }, [organizationId, searchQuery, categoryFilter, page]);

  const fetchProducts = async () => {
    if (!organizationId) return;
    try {
      setLoading(true);
      setError(null);
      const params = new URLSearchParams({
        organization_id: organizationId,
        limit: pageSize.toString(),
        offset: (page * pageSize).toString()
      });
      if (searchQuery.trim()) params.append('search', searchQuery.trim());
      if (categoryFilter.trim()) params.append('category', categoryFilter.trim());

      const res = await fetch(`${apiBase}/products?${params.toString()}`);
      if (res.ok) {
        const data = await res.json();
        setProducts(data.items || []);
        setTotalProducts(data.total || 0);
      } else {
        const err = await res.json();
        setError(err.detail || 'Failed to load product catalogue.');
      }
    } catch (err) {
      setError(`Network error: ${err.message}`);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (!organizationId) return;
    fetch(`${apiBase}/auth/stores?organization_id=${organizationId}`)
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => {
        if (d?.items) setOrgStores(d.items);
      })
      .catch(() => {});
  }, [apiBase, organizationId]);

  const handleCreateProduct = async (e) => {
    e.preventDefault();
    setFormError(null);

    // Validation
    if (!formData.sku.trim() || !formData.name.trim()) {
      setFormError('SKU and Product Name are required.');
      return;
    }
    if (Number(formData.base_purchase_price) < 0 || Number(formData.base_selling_price) < 0) {
      setFormError('Purchase and selling prices cannot be negative.');
      return;
    }
    const tax = Number(formData.tax_rate_pct);
    if (isNaN(tax) || tax < 0 || tax > 100) {
      setFormError('Tax rate must be between 0.00% and 100.00%.');
      return;
    }

    try {
      setFormSubmitting(true);
      const payload = {
        organization_id: organizationId,
        sku: formData.sku.trim().toUpperCase(),
        name: formData.name.trim(),
        category: formData.category.trim() || null,
        brand: formData.brand.trim() || null,
        base_purchase_price: Number(formData.base_purchase_price).toFixed(3),
        base_selling_price: Number(formData.base_selling_price).toFixed(3),
        tax_rate_pct: Number(formData.tax_rate_pct).toFixed(2),
        initial_barcode: formData.initial_barcode.trim() || null,
        barcode_type: formData.barcode_type || 'EAN13',
        store_id: formData.target_store_id && formData.target_store_id !== 'ALL' ? formData.target_store_id : null,
        map_to_all_stores: !formData.target_store_id || formData.target_store_id === 'ALL'
      };

      const res = await fetch(`${apiBase}/products`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });

      if (res.ok) {
        setShowCreateModal(false);
        setFormData({
          sku: '',
          name: '',
          category: '',
          brand: '',
          base_purchase_price: '0.000',
          base_selling_price: '0.000',
          tax_rate_pct: '18.00',
          initial_barcode: '',
          barcode_type: 'EAN13',
          target_store_id: selectedStore?.id || 'ALL'
        });
        fetchProducts();
      } else {
        const err = await res.json();
        setFormError(err.detail || 'Could not create product.');
      }
    } catch (err) {
      setFormError(`Request failed: ${err.message}`);
    } finally {
      setFormSubmitting(false);
    }
  };

  const handleAddBarcode = async (e) => {
    e.preventDefault();
    if (!selectedProductForBarcodes || !newBarcodeVal.trim()) return;

    try {
      setBarcodeActionLoading(true);
      setBarcodeActionError(null);

      const res = await fetch(`${apiBase}/products/${selectedProductForBarcodes.id}/barcodes`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          barcode: newBarcodeVal.trim(),
          barcode_type: newBarcodeType,
          is_primary: newBarcodePrimary
        })
      });

      if (res.ok) {
        setNewBarcodeVal('');
        setNewBarcodePrimary(false);
        // Refresh this product's barcodes
        const updatedProdRes = await fetch(`${apiBase}/products/${selectedProductForBarcodes.id}?organization_id=${organizationId}`);
        if (updatedProdRes.ok) {
          const updatedProd = await updatedProdRes.json();
          setSelectedProductForBarcodes(updatedProd);
        }
        fetchProducts();
      } else {
        const err = await res.json();
        setBarcodeActionError(err.detail || 'Failed to add barcode.');
      }
    } catch (err) {
      setBarcodeActionError(`Network error: ${err.message}`);
    } finally {
      setBarcodeActionLoading(false);
    }
  };

  const handleUpdateBarcodeStatus = async (barcodeId, isActive, isPrimary) => {
    if (!selectedProductForBarcodes) return;
    try {
      setBarcodeActionLoading(true);
      setBarcodeActionError(null);

      const res = await fetch(`${apiBase}/products/${selectedProductForBarcodes.id}/barcodes/${barcodeId}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          is_active: isActive,
          is_primary: isPrimary
        })
      });

      if (res.ok) {
        const updatedProdRes = await fetch(`${apiBase}/products/${selectedProductForBarcodes.id}?organization_id=${organizationId}`);
        if (updatedProdRes.ok) {
          const updatedProd = await updatedProdRes.json();
          setSelectedProductForBarcodes(updatedProd);
        }
        fetchProducts();
      } else {
        const err = await res.json();
        setBarcodeActionError(err.detail || 'Failed to update barcode.');
      }
    } catch (err) {
      setBarcodeActionError(`Error: ${err.message}`);
    } finally {
      setBarcodeActionLoading(false);
    }
  };

  const handleBarcodeLookup = async (e) => {
    e.preventDefault();
    if (!testBarcode.trim()) return;

    try {
      setLookupLoading(true);
      setLookupError(null);
      setLookupResult(null);

      const params = new URLSearchParams({ organization_id: organizationId });
      if (selectedStore?.id) {
        params.append('store_id', selectedStore.id);
      }

      const res = await fetch(`${apiBase}/products/by-barcode/${encodeURIComponent(testBarcode.trim())}?${params.toString()}`);
      if (res.ok) {
        const data = await res.json();
        setLookupResult(data);
      } else {
        const err = await res.json();
        setLookupError(err.detail || 'Barcode not found.');
      }
    } catch (err) {
      setLookupError(`Lookup failed: ${err.message}`);
    } finally {
      setLookupLoading(false);
    }
  };

  return (
    <div>
      {/* Top Header Card */}
      <div className="card" style={{ marginBottom: '20px' }}>
        <div className="card-title">
          <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
            <Package size={22} color="var(--accent)" />
            <div>
              <span style={{ fontSize: '1.2rem', fontWeight: 700 }}>Product Catalogue & Barcode Master</span>
              <p style={{ fontSize: '0.8rem', color: 'var(--text-muted)', marginTop: '2px' }}>
                Multi-barcode indexing, SKU tax governance & store-level price resolution
              </p>
            </div>
          </div>
          <button 
            className="btn btn-primary"
            onClick={() => setShowCreateModal(true)}
            style={{ display: 'flex', alignItems: 'center', gap: '8px' }}
          >
            <Plus size={16} />
            <span>Add New Product</span>
          </button>
        </div>

        {/* Quick Barcode Scanner / Price Resolver Box */}
        <div style={{ background: 'var(--bg-secondary)', padding: '16px', borderRadius: '8px', border: '1px solid var(--border)', marginTop: '12px' }}>
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '8px' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
              <BarcodeIcon size={18} color="var(--accent)" />
              <strong style={{ fontSize: '0.9rem' }}>Fast Barcode Price Resolver</strong>
            </div>
            {selectedStore && (
              <span style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>
                Active Store context: <strong>{selectedStore.name}</strong>
              </span>
            )}
          </div>

          <form onSubmit={handleBarcodeLookup} style={{ display: 'flex', gap: '12px', alignItems: 'center' }}>
            <input 
              type="text" 
              placeholder="Scan or enter barcode (e.g. 8901030383921)..." 
              value={testBarcode}
              onChange={(e) => setTestBarcode(e.target.value)}
              style={{
                flex: 1,
                padding: '8px 12px',
                borderRadius: '6px',
                border: '1px solid var(--border)',
                background: 'var(--bg-card)',
                color: 'var(--text-main)',
                fontSize: '0.9rem'
              }}
            />
            <button 
              type="submit" 
              className="btn" 
              disabled={lookupLoading || !testBarcode.trim()}
              style={{ padding: '8px 16px' }}
            >
              {lookupLoading ? 'Resolving...' : 'Resolve Price'}
            </button>
          </form>

          {lookupError && (
            <div style={{ marginTop: '10px', fontSize: '0.85rem', color: 'var(--danger)', display: 'flex', alignItems: 'center', gap: '6px' }}>
              <AlertCircle size={14} />
              <span>{lookupError}</span>
            </div>
          )}

          {lookupResult && (
            <div style={{ marginTop: '12px', padding: '12px', background: 'var(--bg-card)', borderRadius: '6px', border: '1px solid var(--border)', display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '12px' }}>
              <div>
                <div style={{ fontWeight: 600, fontSize: '0.95rem' }}>{lookupResult.product_name}</div>
                <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>
                  SKU: <code style={{ color: 'var(--accent)' }}>{lookupResult.sku}</code> • Brand: {lookupResult.brand || 'N/A'} • Barcode: <code>{lookupResult.barcode}</code> ({lookupResult.barcode_type})
                </div>
              </div>
              <div style={{ textAlign: 'right' }}>
                <div style={{ fontSize: '1.25rem', fontWeight: 700, color: 'var(--accent)' }}>
                  ₹{Number(lookupResult.resolved_selling_price).toFixed(2)}
                </div>
                <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>
                  {lookupResult.is_store_override ? (
                    <span className="badge badge-watch">Store Override</span>
                  ) : (
                    <span className="badge badge-safe">Base Catalog Price</span>
                  )}
                  <span style={{ marginLeft: '8px' }}>GST: {Number(lookupResult.tax_rate_pct).toFixed(1)}%</span>
                </div>
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Catalog Search & Filters */}
      <div className="card" style={{ padding: '16px 20px', marginBottom: '20px' }}>
        <div style={{ display: 'flex', gap: '16px', alignItems: 'center', flexWrap: 'wrap' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flex: 1, minWidth: '240px' }}>
            <Search size={16} color="var(--text-muted)" />
            <input 
              type="text" 
              placeholder="Search by SKU, Product Name, or Brand..." 
              value={searchQuery}
              onChange={(e) => {
                setSearchQuery(e.target.value);
                setPage(0);
              }}
              style={{
                width: '100%',
                padding: '6px 12px',
                borderRadius: '6px',
                border: '1px solid var(--border)',
                background: 'var(--bg-card)',
                color: 'var(--text-main)',
                fontSize: '0.88rem'
              }}
            />
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
            <SlidersHorizontal size={16} color="var(--text-muted)" />
            <input 
              type="text" 
              placeholder="Category filter..." 
              value={categoryFilter}
              onChange={(e) => {
                setCategoryFilter(e.target.value);
                setPage(0);
              }}
              style={{
                padding: '6px 12px',
                borderRadius: '6px',
                border: '1px solid var(--border)',
                background: 'var(--bg-card)',
                color: 'var(--text-main)',
                fontSize: '0.88rem'
              }}
            />
          </div>

          <button 
            className="btn" 
            onClick={fetchProducts} 
            disabled={loading}
            style={{ padding: '6px 12px', display: 'flex', alignItems: 'center', gap: '6px', fontSize: '0.85rem' }}
          >
            <RefreshCw size={14} className={loading ? 'spin' : ''} />
            <span>Refresh</span>
          </button>
        </div>
      </div>

      {/* Products Table */}
      <div className="card" style={{ padding: '0px', overflow: 'hidden' }}>
        <div style={{ padding: '16px 20px', borderBottom: '1px solid var(--border)', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          <strong style={{ fontSize: '1rem' }}>Products ({totalProducts})</strong>
          <span style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>
            Showing page {page + 1} of {Math.max(1, Math.ceil(totalProducts / pageSize))}
          </span>
        </div>

        {error && (
          <div style={{ padding: '16px', color: 'var(--danger)', background: 'rgba(220,38,38,0.06)' }}>
            {error}
          </div>
        )}

        {loading ? (
          <div style={{ padding: '40px', textAlign: 'center', color: 'var(--text-muted)' }}>
            <RefreshCw size={24} className="spin" style={{ display: 'inline', marginRight: '8px' }} />
            Loading catalog products...
          </div>
        ) : products.length === 0 ? (
          <div style={{ padding: '40px', textAlign: 'center', color: 'var(--text-muted)' }}>
            No products found matching the criteria.
          </div>
        ) : (
          <div style={{ overflowX: 'auto' }}>
            <table>
              <thead>
                <tr>
                  <th>SKU</th>
                  <th>Product Name</th>
                  <th>Category / Brand</th>
                  <th>Primary Barcode</th>
                  <th style={{ textAlign: 'right' }}>Base Purchase</th>
                  <th style={{ textAlign: 'right' }}>Base Selling</th>
                  <th style={{ textAlign: 'center' }}>GST Rate</th>
                  <th style={{ textAlign: 'center' }}>Status</th>
                  <th style={{ textAlign: 'center' }}>Barcodes</th>
                </tr>
              </thead>
              <tbody>
                {products.map((p) => {
                  const primaryBc = p.barcodes?.find(b => b.is_primary && b.is_active);
                  const activeBarcodesCount = p.barcodes?.filter(b => b.is_active).length || 0;
                  return (
                    <tr key={p.id}>
                      <td>
                        <code style={{ fontWeight: 600, color: 'var(--accent)' }}>{p.sku}</code>
                      </td>
                      <td>
                        <div style={{ fontWeight: 500 }}>{p.name}</div>
                        {p.unit_of_measure && (
                          <span style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>UoM: {p.unit_of_measure}</span>
                        )}
                      </td>
                      <td>
                        <div>{p.category || '—'}</div>
                        {p.brand && <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>{p.brand}</div>}
                      </td>
                      <td>
                        {primaryBc ? (
                          <div>
                            <code>{primaryBc.barcode}</code>
                            <span style={{ marginLeft: '6px', fontSize: '0.7rem', color: 'var(--text-muted)' }}>({primaryBc.barcode_type})</span>
                          </div>
                        ) : (
                          <span style={{ fontSize: '0.78rem', color: 'var(--text-muted)' }}>No primary</span>
                        )}
                      </td>
                      <td style={{ textAlign: 'right' }}>
                        ₹{Number(p.base_purchase_price || 0).toFixed(2)}
                      </td>
                      <td style={{ textAlign: 'right', fontWeight: 600 }}>
                        ₹{Number(p.base_selling_price || 0).toFixed(2)}
                      </td>
                      <td style={{ textAlign: 'center' }}>
                        {Number(p.tax_rate_pct || 0).toFixed(1)}%
                      </td>
                      <td style={{ textAlign: 'center' }}>
                        <span className={`badge ${p.status === 'ACTIVE' ? 'badge-safe' : 'badge-watch'}`}>
                          {p.status}
                        </span>
                      </td>
                      <td style={{ textAlign: 'center' }}>
                        <div style={{ display: 'flex', gap: '6px', justifyContent: 'center' }}>
                          <button 
                            className="btn" 
                            style={{ 
                              padding: '4px 8px', 
                              fontSize: '0.78rem', 
                              background: 'var(--bg-secondary)', 
                              color: 'var(--text-main)', 
                              border: '1px solid var(--border)' 
                            }}
                            onClick={() => setSelectedProductForBarcodes(p)}
                            title="Manage Product Barcodes"
                          >
                            <BarcodeIcon size={12} style={{ display: 'inline', marginRight: '4px' }} />
                            {activeBarcodesCount} Barcodes
                          </button>
                          <button 
                            className="btn" 
                            style={{ 
                              padding: '4px 8px', 
                              fontSize: '0.78rem', 
                              background: 'var(--bg-secondary)', 
                              color: 'var(--text-main)', 
                              border: '1px solid var(--border)' 
                            }}
                            onClick={() => handleOpenEditModal(p)}
                            title="Edit Product Details & Pricing"
                          >
                            Edit
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}

        {/* Pagination controls */}
        <div style={{ padding: '12px 20px', borderTop: '1px solid var(--border)', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          <button 
            className="btn" 
            disabled={page === 0 || loading}
            onClick={() => setPage(p => Math.max(0, p - 1))}
            style={{ padding: '4px 12px', fontSize: '0.8rem', background: 'transparent', color: 'var(--text-main)', border: '1px solid var(--border)' }}
          >
            Previous
          </button>
          <span style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>
            Page {page + 1}
          </span>
          <button 
            className="btn" 
            disabled={(page + 1) * pageSize >= totalProducts || loading}
            onClick={() => setPage(p => p + 1)}
            style={{ padding: '4px 12px', fontSize: '0.8rem', background: 'transparent', color: 'var(--text-main)', border: '1px solid var(--border)' }}
          >
            Next
          </button>
        </div>
      </div>

      {/* CREATE PRODUCT MODAL */}
      {showCreateModal && (
        <div style={{
          position: 'fixed',
          top: 0,
          left: 0,
          right: 0,
          bottom: 0,
          backgroundColor: 'rgba(0, 0, 0, 0.5)',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          zIndex: 1000
        }}>
          <div style={{
            background: 'var(--bg-card)',
            borderRadius: '12px',
            border: '1px solid var(--border)',
            width: '100%',
            maxWidth: '560px',
            maxHeight: '90vh',
            overflowY: 'auto',
            padding: '24px'
          }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '16px' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                <Package size={20} color="var(--accent)" />
                <h3 style={{ fontSize: '1.15rem', fontWeight: 600 }}>Create New Product</h3>
              </div>
              <button 
                onClick={() => setShowCreateModal(false)}
                style={{ background: 'none', border: 'none', cursor: 'pointer', color: 'var(--text-muted)' }}
              >
                <X size={20} />
              </button>
            </div>

            {formError && (
              <div style={{ padding: '10px 14px', background: 'rgba(220,38,38,0.08)', color: 'var(--danger)', borderRadius: '6px', marginBottom: '16px', fontSize: '0.85rem' }}>
                {formError}
              </div>
            )}

            <form onSubmit={handleCreateProduct}>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '14px', marginBottom: '14px' }}>
                <div>
                  <label style={{ display: 'block', fontSize: '0.8rem', fontWeight: 500, marginBottom: '4px' }}>
                    SKU Code *
                  </label>
                  <input 
                    type="text" 
                    required 
                    placeholder="e.g. BEV-TEA-001"
                    value={formData.sku}
                    onChange={(e) => setFormData({...formData, sku: e.target.value})}
                    style={{ width: '100%', padding: '8px', borderRadius: '6px', border: '1px solid var(--border)', background: 'var(--bg-secondary)', color: 'var(--text-main)' }}
                  />
                </div>
                <div>
                  <label style={{ display: 'block', fontSize: '0.8rem', fontWeight: 500, marginBottom: '4px' }}>
                    Product Name *
                  </label>
                  <input 
                    type="text" 
                    required 
                    placeholder="e.g. Green Tea 250g"
                    value={formData.name}
                    onChange={(e) => setFormData({...formData, name: e.target.value})}
                    style={{ width: '100%', padding: '8px', borderRadius: '6px', border: '1px solid var(--border)', background: 'var(--bg-secondary)', color: 'var(--text-main)' }}
                  />
                </div>
              </div>

              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '14px', marginBottom: '14px' }}>
                <div>
                  <label style={{ display: 'block', fontSize: '0.8rem', fontWeight: 500, marginBottom: '4px' }}>
                    Category
                  </label>
                  <input 
                    type="text" 
                    placeholder="e.g. Beverages"
                    value={formData.category}
                    onChange={(e) => setFormData({...formData, category: e.target.value})}
                    style={{ width: '100%', padding: '8px', borderRadius: '6px', border: '1px solid var(--border)', background: 'var(--bg-secondary)', color: 'var(--text-main)' }}
                  />
                </div>
                <div>
                  <label style={{ display: 'block', fontSize: '0.8rem', fontWeight: 500, marginBottom: '4px' }}>
                    Brand
                  </label>
                  <input 
                    type="text" 
                    placeholder="e.g. Tata"
                    value={formData.brand}
                    onChange={(e) => setFormData({...formData, brand: e.target.value})}
                    style={{ width: '100%', padding: '8px', borderRadius: '6px', border: '1px solid var(--border)', background: 'var(--bg-secondary)', color: 'var(--text-main)' }}
                  />
                </div>
              </div>

              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: '12px', marginBottom: '14px' }}>
                <div>
                  <label style={{ display: 'block', fontSize: '0.8rem', fontWeight: 500, marginBottom: '4px' }}>
                    Purchase Price (₹)
                  </label>
                  <input 
                    type="number" 
                    step="0.01" 
                    min="0"
                    value={formData.base_purchase_price}
                    onChange={(e) => setFormData({...formData, base_purchase_price: e.target.value})}
                    style={{ width: '100%', padding: '8px', borderRadius: '6px', border: '1px solid var(--border)', background: 'var(--bg-secondary)', color: 'var(--text-main)' }}
                  />
                </div>
                <div>
                  <label style={{ display: 'block', fontSize: '0.8rem', fontWeight: 500, marginBottom: '4px' }}>
                    Selling Price (₹)
                  </label>
                  <input 
                    type="number" 
                    step="0.01" 
                    min="0"
                    value={formData.base_selling_price}
                    onChange={(e) => setFormData({...formData, base_selling_price: e.target.value})}
                    style={{ width: '100%', padding: '8px', borderRadius: '6px', border: '1px solid var(--border)', background: 'var(--bg-secondary)', color: 'var(--text-main)' }}
                  />
                </div>
                <div>
                  <label style={{ display: 'block', fontSize: '0.8rem', fontWeight: 500, marginBottom: '4px' }}>
                    Tax Rate (%)
                  </label>
                  <input 
                    type="number" 
                    step="0.01" 
                    min="0"
                    max="100"
                    value={formData.tax_rate_pct}
                    onChange={(e) => setFormData({...formData, tax_rate_pct: e.target.value})}
                    style={{ width: '100%', padding: '8px', borderRadius: '6px', border: '1px solid var(--border)', background: 'var(--bg-secondary)', color: 'var(--text-main)' }}
                  />
                </div>
              </div>

              <div style={{ marginBottom: '14px' }}>
                <label style={{ display: 'block', fontSize: '0.8rem', fontWeight: 500, marginBottom: '4px' }}>
                  Assign to Store (for POS Scanning) *
                </label>
                <select
                  value={formData.target_store_id}
                  onChange={(e) => setFormData({ ...formData, target_store_id: e.target.value })}
                  style={{ width: '100%', padding: '8px', borderRadius: '6px', border: '1px solid var(--border)', background: 'var(--bg-secondary)', color: 'var(--text-main)' }}
                >
                  <option value="ALL">All Active Stores in Organization</option>
                  {orgStores.map((st) => (
                    <option key={st.id} value={st.id}>
                      {st.name} ({st.store_code})
                    </option>
                  ))}
                </select>
              </div>

              <div style={{ borderTop: '1px solid var(--border)', paddingTop: '14px', marginBottom: '18px' }}>
                <strong style={{ fontSize: '0.85rem', display: 'block', marginBottom: '8px' }}>Initial Primary Barcode (Optional)</strong>
                <div style={{ display: 'grid', gridTemplateColumns: '2fr 1fr', gap: '12px' }}>
                  <input 
                    type="text" 
                    placeholder="Barcode string (e.g. 8901234567890)"
                    value={formData.initial_barcode}
                    onChange={(e) => setFormData({...formData, initial_barcode: e.target.value})}
                    style={{ width: '100%', padding: '8px', borderRadius: '6px', border: '1px solid var(--border)', background: 'var(--bg-secondary)', color: 'var(--text-main)' }}
                  />
                  <select
                    value={formData.barcode_type}
                    onChange={(e) => setFormData({...formData, barcode_type: e.target.value})}
                    style={{ width: '100%', padding: '8px', borderRadius: '6px', border: '1px solid var(--border)', background: 'var(--bg-secondary)', color: 'var(--text-main)' }}
                  >
                    <option value="EAN13">EAN-13</option>
                    <option value="UPCA">UPC-A</option>
                    <option value="CODE128">Code-128</option>
                    <option value="INTERNAL">Internal SKU</option>
                  </select>
                </div>
              </div>

              <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '10px' }}>
                <button 
                  type="button" 
                  className="btn" 
                  onClick={() => setShowCreateModal(false)}
                  style={{ background: 'transparent', color: 'var(--text-main)', border: '1px solid var(--border)' }}
                >
                  Cancel
                </button>
                <button 
                  type="submit" 
                  className="btn btn-primary"
                  disabled={formSubmitting}
                >
                  {formSubmitting ? 'Creating Product...' : 'Save Product'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* BARCODE MANAGEMENT DRAWER / MODAL */}
      {selectedProductForBarcodes && (
        <div style={{
          position: 'fixed',
          top: 0,
          left: 0,
          right: 0,
          bottom: 0,
          backgroundColor: 'rgba(0, 0, 0, 0.5)',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          zIndex: 1000
        }}>
          <div style={{
            background: 'var(--bg-card)',
            borderRadius: '12px',
            border: '1px solid var(--border)',
            width: '100%',
            maxWidth: '620px',
            maxHeight: '90vh',
            overflowY: 'auto',
            padding: '24px'
          }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '16px' }}>
              <div>
                <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                  <BarcodeIcon size={20} color="var(--accent)" />
                  <h3 style={{ fontSize: '1.15rem', fontWeight: 600 }}>Manage Product Barcodes</h3>
                </div>
                <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)', marginTop: '2px' }}>
                  {selectedProductForBarcodes.name} (SKU: <code>{selectedProductForBarcodes.sku}</code>)
                </div>
              </div>
              <button 
                onClick={() => setSelectedProductForBarcodes(null)}
                style={{ background: 'none', border: 'none', cursor: 'pointer', color: 'var(--text-muted)' }}
              >
                <X size={20} />
              </button>
            </div>

            {barcodeActionError && (
              <div style={{ padding: '8px 12px', background: 'rgba(220,38,38,0.08)', color: 'var(--danger)', borderRadius: '6px', marginBottom: '14px', fontSize: '0.85rem' }}>
                {barcodeActionError}
              </div>
            )}

            {/* List existing barcodes */}
            <div style={{ marginBottom: '20px' }}>
              <strong style={{ fontSize: '0.85rem', display: 'block', marginBottom: '8px' }}>
                Registered Barcodes ({selectedProductForBarcodes.barcodes?.length || 0})
              </strong>
              {(!selectedProductForBarcodes.barcodes || selectedProductForBarcodes.barcodes.length === 0) ? (
                <p style={{ fontSize: '0.85rem', color: 'var(--text-muted)' }}>No barcodes registered yet.</p>
              ) : (
                <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
                  {selectedProductForBarcodes.barcodes.map((b) => (
                    <div 
                      key={b.id} 
                      style={{ 
                        padding: '10px 12px', 
                        borderRadius: '6px', 
                        border: '1px solid var(--border)', 
                        background: 'var(--bg-secondary)',
                        display: 'flex',
                        justifyContent: 'space-between',
                        alignItems: 'center'
                      }}
                    >
                      <div>
                        <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                          <code style={{ fontSize: '0.95rem', fontWeight: 600 }}>{b.barcode}</code>
                          <span style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>({b.barcode_type})</span>
                          {b.is_primary && <span className="badge badge-safe">Primary</span>}
                          {!b.is_active && <span className="badge badge-watch">Inactive</span>}
                        </div>
                      </div>

                      <div style={{ display: 'flex', gap: '6px' }}>
                        {!b.is_primary && b.is_active && (
                          <button 
                            className="btn" 
                            disabled={barcodeActionLoading}
                            onClick={() => handleUpdateBarcodeStatus(b.id, true, true)}
                            style={{ padding: '3px 8px', fontSize: '0.75rem', background: 'var(--accent)', color: '#fff' }}
                          >
                            Set Primary
                          </button>
                        )}
                        <button 
                          className="btn" 
                          disabled={barcodeActionLoading}
                          onClick={() => handleUpdateBarcodeStatus(b.id, !b.is_active, b.is_primary && !b.is_active ? false : b.is_primary)}
                          style={{ 
                            padding: '3px 8px', 
                            fontSize: '0.75rem', 
                            background: b.is_active ? 'rgba(220,38,38,0.1)' : 'rgba(5,150,105,0.1)', 
                            color: b.is_active ? 'var(--danger)' : 'var(--success)',
                            border: '1px solid var(--border)'
                          }}
                        >
                          {b.is_active ? 'Deactivate' : 'Activate'}
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>

            {/* Add new barcode form */}
            <form onSubmit={handleAddBarcode} style={{ borderTop: '1px solid var(--border)', paddingTop: '16px' }}>
              <strong style={{ fontSize: '0.85rem', display: 'block', marginBottom: '8px' }}>Add Alternate Barcode</strong>
              <div style={{ display: 'grid', gridTemplateColumns: '2fr 1fr', gap: '10px', marginBottom: '10px' }}>
                <input 
                  type="text" 
                  required
                  placeholder="New barcode string"
                  value={newBarcodeVal}
                  onChange={(e) => setNewBarcodeVal(e.target.value)}
                  style={{ width: '100%', padding: '8px', borderRadius: '6px', border: '1px solid var(--border)', background: 'var(--bg-secondary)', color: 'var(--text-main)' }}
                />
                <select
                  value={newBarcodeType}
                  onChange={(e) => setNewBarcodeType(e.target.value)}
                  style={{ width: '100%', padding: '8px', borderRadius: '6px', border: '1px solid var(--border)', background: 'var(--bg-secondary)', color: 'var(--text-main)' }}
                >
                  <option value="EAN13">EAN-13</option>
                  <option value="UPCA">UPC-A</option>
                  <option value="CODE128">Code-128</option>
                  <option value="INTERNAL">Internal</option>
                </select>
              </div>

              <div style={{ display: 'flex', alignItems: 'center', gap: '8px', marginBottom: '16px' }}>
                <input 
                  type="checkbox" 
                  id="primaryBcCheck" 
                  checked={newBarcodePrimary}
                  onChange={(e) => setNewBarcodePrimary(e.target.checked)}
                />
                <label htmlFor="primaryBcCheck" style={{ fontSize: '0.85rem' }}>Set as active primary barcode for this product</label>
              </div>

              <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '10px' }}>
                <button 
                  type="button" 
                  className="btn" 
                  onClick={() => setSelectedProductForBarcodes(null)}
                  style={{ background: 'transparent', color: 'var(--text-main)', border: '1px solid var(--border)' }}
                >
                  Close
                </button>
                <button 
                  type="submit" 
                  className="btn btn-primary"
                  disabled={barcodeActionLoading || !newBarcodeVal.trim()}
                >
                  {barcodeActionLoading ? 'Adding...' : 'Register Barcode'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
      {/* EDIT PRODUCT DETAILS MODAL */}
      {editingProduct && (
        <div style={{
          position: 'fixed',
          inset: 0,
          background: 'rgba(0,0,0,0.5)',
          backdropFilter: 'blur(4px)',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          zIndex: 1000,
          padding: '20px'
        }}>
          <div className="card" style={{ maxWidth: '540px', width: '100%', maxHeight: '90vh', overflowY: 'auto' }}>
            <div className="card-title">
              <span>Edit Product Details: {editingProduct.sku}</span>
              <button 
                onClick={() => setEditingProduct(null)}
                style={{ background: 'none', border: 'none', cursor: 'pointer', color: 'var(--text-muted)' }}
              >
                <X size={20} />
              </button>
            </div>

            {editError && (
              <div style={{ padding: '8px 12px', background: 'rgba(239, 68, 68, 0.1)', color: 'var(--danger)', borderRadius: '6px', fontSize: '0.85rem', marginBottom: '16px' }}>
                {editError}
              </div>
            )}

            <form onSubmit={handleSaveEditProduct}>
              <div style={{ marginBottom: '12px' }}>
                <label style={{ display: 'block', fontSize: '0.8rem', fontWeight: 600, marginBottom: '4px' }}>Product Name</label>
                <input 
                  type="text" 
                  required
                  value={editFormData.name}
                  onChange={(e) => setEditFormData({ ...editFormData, name: e.target.value })}
                  style={{ width: '100%', padding: '8px 12px', borderRadius: '6px', border: '1px solid var(--border)', background: 'var(--bg-secondary)', color: 'var(--text-main)', fontSize: '0.85rem' }}
                />
              </div>

              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '12px', marginBottom: '12px' }}>
                <div>
                  <label style={{ display: 'block', fontSize: '0.8rem', fontWeight: 600, marginBottom: '4px' }}>Category</label>
                  <input 
                    type="text" 
                    value={editFormData.category}
                    onChange={(e) => setEditFormData({ ...editFormData, category: e.target.value })}
                    style={{ width: '100%', padding: '8px 12px', borderRadius: '6px', border: '1px solid var(--border)', background: 'var(--bg-secondary)', color: 'var(--text-main)', fontSize: '0.85rem' }}
                  />
                </div>
                <div>
                  <label style={{ display: 'block', fontSize: '0.8rem', fontWeight: 600, marginBottom: '4px' }}>Brand</label>
                  <input 
                    type="text" 
                    value={editFormData.brand}
                    onChange={(e) => setEditFormData({ ...editFormData, brand: e.target.value })}
                    style={{ width: '100%', padding: '8px 12px', borderRadius: '6px', border: '1px solid var(--border)', background: 'var(--bg-secondary)', color: 'var(--text-main)', fontSize: '0.85rem' }}
                  />
                </div>
              </div>

              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '12px', marginBottom: '12px' }}>
                <div>
                  <label style={{ display: 'block', fontSize: '0.8rem', fontWeight: 600, marginBottom: '4px' }}>Base Purchase Price (₹)</label>
                  <input 
                    type="number" 
                    step="0.001"
                    min="0"
                    required
                    value={editFormData.base_purchase_price}
                    onChange={(e) => setEditFormData({ ...editFormData, base_purchase_price: e.target.value })}
                    style={{ width: '100%', padding: '8px 12px', borderRadius: '6px', border: '1px solid var(--border)', background: 'var(--bg-secondary)', color: 'var(--text-main)', fontSize: '0.85rem' }}
                  />
                </div>
                <div>
                  <label style={{ display: 'block', fontSize: '0.8rem', fontWeight: 600, marginBottom: '4px' }}>Base Selling Price (₹)</label>
                  <input 
                    type="number" 
                    step="0.001"
                    min="0"
                    required
                    value={editFormData.base_selling_price}
                    onChange={(e) => setEditFormData({ ...editFormData, base_selling_price: e.target.value })}
                    style={{ width: '100%', padding: '8px 12px', borderRadius: '6px', border: '1px solid var(--border)', background: 'var(--bg-secondary)', color: 'var(--text-main)', fontSize: '0.85rem' }}
                  />
                </div>
              </div>

              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '12px', marginBottom: '16px' }}>
                <div>
                  <label style={{ display: 'block', fontSize: '0.8rem', fontWeight: 600, marginBottom: '4px' }}>GST Tax Rate (%)</label>
                  <select
                    value={editFormData.tax_rate_pct}
                    onChange={(e) => setEditFormData({ ...editFormData, tax_rate_pct: e.target.value })}
                    style={{ width: '100%', padding: '8px 12px', borderRadius: '6px', border: '1px solid var(--border)', background: 'var(--bg-secondary)', color: 'var(--text-main)', fontSize: '0.85rem' }}
                  >
                    <option value="0.00">0% (Nil)</option>
                    <option value="5.00">5%</option>
                    <option value="12.00">12%</option>
                    <option value="18.00">18%</option>
                    <option value="28.00">28%</option>
                  </select>
                </div>

                <div>
                  <label style={{ display: 'block', fontSize: '0.8rem', fontWeight: 600, marginBottom: '4px' }}>Catalog Status</label>
                  <select
                    value={editFormData.status}
                    onChange={(e) => setEditFormData({ ...editFormData, status: e.target.value })}
                    style={{ width: '100%', padding: '8px 12px', borderRadius: '6px', border: '1px solid var(--border)', background: 'var(--bg-secondary)', color: 'var(--text-main)', fontSize: '0.85rem' }}
                  >
                    <option value="ACTIVE">ACTIVE (Available for POS & Purchase)</option>
                    <option value="INACTIVE">INACTIVE (Discontinued)</option>
                  </select>
                </div>
              </div>

              <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '10px' }}>
                <button 
                  type="button" 
                  className="btn" 
                  onClick={() => setEditingProduct(null)}
                  style={{ background: 'transparent', color: 'var(--text-main)', border: '1px solid var(--border)' }}
                >
                  Cancel
                </button>
                <button 
                  type="submit" 
                  className="btn btn-primary"
                  disabled={editSubmitting}
                >
                  {editSubmitting ? 'Saving Changes...' : 'Save Product Changes'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}


