import React, { useState, useEffect, useCallback } from 'react';
import { 
  ShoppingCart, 
  Trash2, 
  Plus, 
  Minus, 
  Search, 
  AlertCircle, 
  CheckCircle2, 
  Store as StoreIcon, 
  User, 
  Receipt, 
  ShieldAlert, 
  PackageSearch,
  X,
  CreditCard,
  QrCode,
  Banknote,
  Printer,
  History,
  FileCheck,
  Camera
} from 'lucide-react';
import BarcodeScanner from './BarcodeScanner';
import MobileBarcodeScanner from './MobileBarcodeScanner';

/**
 * POS Workspace & Complete Checkout Engine (Phase Five).
 * 
 * Capabilities:
 * - USB/Manual Barcode scanning with immediate store price resolution.
 * - Live pre-checkout sellable stock balance verification (/pos/validate-cart).
 * - Multi-method tender (Cash with change calculation, UPI, Card).
 * - Atomic checkout creating invoices and posting MovementType.SALE deductions to double-entry ledger.
 * - Printable thermal receipt view and recent sales log.
 */
export default function POSWorkspace({ 
  apiBase, 
  organizationId, 
  selectedStore, 
  cashierName = "Operator (Cashier 01)", 
  registerCode = "REG-01-EXPRESS",
  onStoreUpdated = () => {},
}) {
  const [cart, setCart] = useState([]);
  const [lastScannedItem, setLastScannedItem] = useState(null);
  const [errorMessage, setErrorMessage] = useState(null);
  const [successMessage, setSuccessMessage] = useState(null);

  // Manual Product Search Modal State
  const [isSearchOpen, setIsSearchOpen] = useState(false);
  const [isCameraScannerOpen, setIsCameraScannerOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState('');
  const [searchResults, setSearchResults] = useState([]);
  const [searchLoading, setSearchLoading] = useState(false);

  // Checkout Modal State
  const [isCheckoutOpen, setIsCheckoutOpen] = useState(false);
  const [paymentMethod, setPaymentMethod] = useState('CASH');
  const [amountPaid, setAmountPaid] = useState('');
  const [customerName, setCustomerName] = useState('');
  const [customerPhone, setCustomerPhone] = useState('');
  const [isCheckingOut, setIsCheckingOut] = useState(false);
  const [cartValidation, setCartValidation] = useState(null);
  const [isValidating, setIsValidating] = useState(false);

  // Completed Receipt Modal State
  const [completedInvoice, setCompletedInvoice] = useState(null);

  // Recent Store Invoices State
  const [recentInvoices, setRecentInvoices] = useState([]);
  const [invoicesLoading, setInvoicesLoading] = useState(false);

  // Custom UPI QR Upload State
  const [localQrPreview, setLocalQrPreview] = useState(null);
  const [qrUploading, setQrUploading] = useState(false);

  const activeUpiQr = localQrPreview || selectedStore?.payment_qr_data_url || null;

  const handleUploadStoreQr = (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    if (file.size > 1500000) {
      setErrorMessage('QR image must be under 1.5 MB.');
      return;
    }
    const reader = new FileReader();
    reader.onload = async () => {
      const dataUrl = String(reader.result || '');
      setLocalQrPreview(dataUrl);
      if (selectedStore && organizationId) {
        try {
          setQrUploading(true);
          const res = await fetch(`${apiBase}/auth/stores/${selectedStore.id}?organization_id=${organizationId}`, {
            method: 'PATCH',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ payment_qr_data_url: dataUrl }),
          });
          if (res.ok) {
            setSuccessMessage('Custom store UPI QR saved for checkout.');
            onStoreUpdated();
          }
        } catch (_) {
          // Keep local preview for current session if user is a Cashier without stores:manage permission
        } finally {
          setQrUploading(false);
        }
      }
    };
    reader.readAsDataURL(file);
  };

  // Fetch recent sales invoices
  const loadRecentInvoices = useCallback(async () => {
    if (!organizationId || !selectedStore) return;
    try {
      setInvoicesLoading(true);
      const res = await fetch(`${apiBase}/pos/invoices?organization_id=${organizationId}&store_id=${selectedStore.id}&limit=10`);
      if (res.ok) {
        const data = await res.json();
        setRecentInvoices(data.items || []);
      }
    } catch (err) {
      console.error("Failed to load recent invoices:", err);
    } finally {
      setInvoicesLoading(false);
    }
  }, [apiBase, organizationId, selectedStore]);

  useEffect(() => {
    loadRecentInvoices();
  }, [loadRecentInvoices]);

  // Add or increment item in cart upon successful barcode resolution
  const handleScanSuccess = (resolvedProduct) => {
    setErrorMessage(null);
    setSuccessMessage(null);
    setLastScannedItem(resolvedProduct);

    setCart((prevCart) => {
      const existingIndex = prevCart.findIndex(item => item.product_id === resolvedProduct.product_id);
      if (existingIndex >= 0) {
        const updated = [...prevCart];
        const currentItem = updated[existingIndex];
        const newQty = currentItem.quantity + 1;
        const lineTotal = newQty * Number(currentItem.unit_price);
        updated[existingIndex] = {
          ...currentItem,
          quantity: newQty,
          line_total: lineTotal
        };
        return updated;
      } else {
        const unitPrice = Number(resolvedProduct.resolved_price || resolvedProduct.base_selling_price || 0);
        const newItem = {
          product_id: resolvedProduct.product_id,
          sku: resolvedProduct.sku,
          name: resolvedProduct.name,
          barcode: resolvedProduct.scanned_barcode || resolvedProduct.barcode || '',
          unit_price: unitPrice,
          tax_rate_pct: Number(resolvedProduct.tax_rate_pct || 0),
          quantity: 1,
          line_total: unitPrice,
          is_override: resolvedProduct.is_store_specific_override || false
        };
        return [newItem, ...prevCart];
      }
    });
  };

  const handleScanError = (err) => {
    setErrorMessage(typeof err === 'string' ? err : 'Scan resolution failed.');
    setSuccessMessage(null);
  };

  const handleUpdateQuantity = (productId, delta) => {
    setCart((prevCart) => {
      return prevCart.map(item => {
        if (item.product_id === productId) {
          const newQty = item.quantity + delta;
          if (newQty <= 0) return null;
          return {
            ...item,
            quantity: newQty,
            line_total: newQty * item.unit_price
          };
        }
        return item;
      }).filter(Boolean);
    });
  };

  const handleRemoveItem = (productId) => {
    setCart(prev => prev.filter(item => item.product_id !== productId));
  };

  const handleClearCart = () => {
    setCart([]);
    setLastScannedItem(null);
    setErrorMessage(null);
    setSuccessMessage(null);
  };

  // Manual Product Search Handler
  const handleSearchProducts = async (query) => {
    setSearchQuery(query);
    if (!query.trim()) {
      setSearchResults([]);
      return;
    }

    try {
      setSearchLoading(true);
      const res = await fetch(`${apiBase}/products?organization_id=${organizationId}&search=${encodeURIComponent(query)}&limit=8`);
      if (!res.ok) throw new Error("Search failed");
      const data = await res.json();
      setSearchResults(data.items || []);
    } catch (err) {
      console.error(err);
    } finally {
      setSearchLoading(false);
    }
  };

  const handleSelectSearchedProduct = async (product) => {
    setIsSearchOpen(false);
    setSearchQuery('');
    setSearchResults([]);

    try {
      const res = await fetch(`${apiBase}/products/${product.id}/price?organization_id=${organizationId}&store_id=${selectedStore?.id}`);
      if (!res.ok) throw new Error("Price resolution failed");
      const priceData = await res.json();
      const unitPrice = priceData.resolved_price ?? priceData.resolved_selling_price ?? product.base_selling_price;

      handleScanSuccess({
        product_id: product.id,
        sku: product.sku,
        product_name: product.name,
        name: product.name,
        scanned_barcode: product.primary_barcode?.barcode || '',
        barcode: product.primary_barcode?.barcode || '',
        resolved_selling_price: unitPrice,
        resolved_price: unitPrice,
        base_selling_price: product.base_selling_price,
        tax_rate_pct: priceData.tax_rate_pct ?? product.tax_rate_pct ?? 0,
        is_store_specific_override: priceData.is_store_specific_override ?? false
      });
    } catch (err) {
      console.error(err);
      setErrorMessage("Could not resolve product price for the selected store.");
    }
  };

  // Calculations
  const subtotal = cart.reduce((acc, item) => acc + (item.quantity * item.unit_price), 0);
  const estimatedTax = cart.reduce((acc, item) => {
    const itemSubtotal = item.quantity * item.unit_price;
    return acc + (itemSubtotal * (item.tax_rate_pct / 100));
  }, 0);
  const grandTotal = subtotal + estimatedTax;
  const totalItemCount = cart.reduce((acc, item) => acc + item.quantity, 0);

  // Open Checkout Modal & Pre-validate Stock
  const handleOpenCheckout = async () => {
    if (cart.length === 0) return;
    setErrorMessage(null);
    setIsCheckoutOpen(true);
    setAmountPaid(grandTotal.toFixed(2));
    setIsValidating(true);

    try {
      const valRes = await fetch(`${apiBase}/pos/validate-cart`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          organization_id: organizationId,
          store_id: selectedStore.id,
          items: cart.map(i => ({
            product_id: i.product_id,
            quantity: i.quantity,
            barcode_scanned: i.barcode || null,
          }))
        })
      });

      if (valRes.ok) {
        const valData = await valRes.json();
        setCartValidation(valData);
      }
    } catch (err) {
      console.error("Cart validation error:", err);
    } finally {
      setIsValidating(false);
    }
  };

  // Process Final Checkout
  const handleConfirmCheckout = async () => {
    if (cart.length === 0) return;
    setIsCheckingOut(true);
    setErrorMessage(null);

    const paidVal = parseFloat(amountPaid) || 0;
    if (paymentMethod === 'CASH' && paidVal < grandTotal) {
      setErrorMessage(`Insufficient cash tendered. Total: ₹${grandTotal.toFixed(2)}, Tendered: ₹${paidVal.toFixed(2)}`);
      setIsCheckingOut(false);
      return;
    }

    try {
      const payload = {
        organization_id: organizationId,
        store_id: selectedStore.id,
        items: cart.map(i => ({
          product_id: i.product_id,
          quantity: i.quantity,
          barcode_scanned: i.barcode || null,
        })),
        payment_method: paymentMethod,
        amount_paid: paidVal,
        customer_name: customerName?.trim() || null,
        customer_phone: customerPhone?.trim() || null,
        cashier_name: cashierName,
        discount_amount: 0,
        notes: `POS Register: ${registerCode}`
      };

      const res = await fetch(`${apiBase}/pos/checkout`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });

      if (!res.ok) {
        const errData = await res.json();
        throw new Error(errData.detail || "Checkout transaction failed");
      }

      const invoice = await res.json();
      setIsCheckoutOpen(false);
      setCompletedInvoice(invoice);
      setCart([]);
      setSuccessMessage(`Invoice ${invoice.invoice_number} generated! Inventory deducted from ledger.`);
      await loadRecentInvoices();
    } catch (err) {
      console.error(err);
      setErrorMessage(err.message);
    } finally {
      setIsCheckingOut(false);
    }
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '20px' }}>
      {/* Workspace Header / Cashier Station Status */}
      <div className="card" style={{ padding: '16px 20px' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '15px' }}>
          <div>
            <h2 style={{ fontSize: '1.25rem', fontWeight: 600, display: 'flex', alignItems: 'center', gap: '8px', margin: 0 }}>
              <ShoppingCart size={22} color="var(--accent)" />
              Point of Sale (POS) Billing & Register
            </h2>
            <div style={{ display: 'flex', gap: '15px', marginTop: '6px', fontSize: '0.82rem', color: 'var(--text-muted)' }}>
              <span style={{ display: 'flex', alignItems: 'center', gap: '4px' }}>
                <StoreIcon size={14} /> Store: <strong style={{ color: 'var(--text-main)' }}>{selectedStore?.name || 'Store'}</strong>
              </span>
              <span>•</span>
              <span>Register: <code style={{ color: 'var(--accent)' }}>{registerCode}</code></span>
              <span>•</span>
              <span style={{ display: 'flex', alignItems: 'center', gap: '4px' }}>
                <User size={14} /> {cashierName}
              </span>
            </div>
          </div>

          <div style={{ display: 'flex', gap: '10px', flexWrap: 'wrap' }}>
            <button
              type="button"
              className="btn btn-primary"
              onClick={() => setIsCameraScannerOpen(true)}
              style={{ display: 'flex', alignItems: 'center', gap: '6px' }}
            >
              <Camera size={16} />
              <span>Scan Barcode</span>
            </button>
            <button
              type="button"
              className="btn btn-secondary"
              onClick={() => setIsSearchOpen(true)}
              style={{ display: 'flex', alignItems: 'center', gap: '6px' }}
            >
              <Search size={16} />
              <span>Manual SKU Search (F2)</span>
            </button>
            <button
              type="button"
              className="btn btn-secondary"
              onClick={handleClearCart}
              disabled={cart.length === 0}
              style={{ display: 'flex', alignItems: 'center', gap: '6px' }}
            >
              <Trash2 size={16} />
              <span>Clear Cart</span>
            </button>
          </div>
        </div>

        {errorMessage && (
          <div style={{ 
            marginTop: '15px', 
            padding: '10px 14px', 
            background: 'rgba(239, 68, 68, 0.12)', 
            border: '1px solid rgba(239, 68, 68, 0.3)', 
            borderRadius: '6px', 
            color: '#f87171', 
            fontSize: '0.85rem',
            display: 'flex',
            alignItems: 'center',
            gap: '8px'
          }}>
            <AlertCircle size={16} />
            <span>{errorMessage}</span>
          </div>
        )}

        {successMessage && (
          <div style={{ 
            marginTop: '15px', 
            padding: '10px 14px', 
            background: 'rgba(16, 185, 129, 0.12)', 
            border: '1px solid rgba(16, 185, 129, 0.3)', 
            borderRadius: '6px', 
            color: '#34d399', 
            fontSize: '0.85rem',
            display: 'flex',
            alignItems: 'center',
            gap: '8px'
          }}>
            <CheckCircle2 size={16} />
            <span>{successMessage}</span>
          </div>
        )}
      </div>

      {/* Main POS Interface Grid: Left = Scanner & Draft Cart; Right = Summary & Checkout */}
      <div style={{ display: 'grid', gridTemplateColumns: '1fr 360px', gap: '20px' }}>
        {/* Left Column: Barcode Scanner & Live Cart Table */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: '20px' }}>
          {/* Scanner Integration */}
          <div className="card" style={{ padding: '16px' }}>
            <BarcodeScanner
              apiBase={apiBase}
              organizationId={organizationId}
              storeId={selectedStore?.id}
              onScanSuccess={handleScanSuccess}
              onScanError={handleScanError}
              disabled={isSearchOpen || isCameraScannerOpen || isCheckoutOpen || Boolean(completedInvoice)}
              placeholder="Ready to scan: Scan product barcode with USB scanner or type..."
            />
          </div>

          {/* Cart Table */}
          <div className="card" style={{ padding: 0, overflow: 'hidden' }}>
            <div style={{ padding: '14px 20px', borderBottom: '1px solid var(--border)', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <div style={{ fontWeight: 600, fontSize: '0.95rem' }}>
                Cart Items ({cart.length})
              </div>
              <div style={{ fontSize: '0.82rem', color: 'var(--text-muted)' }}>
                Total Items: <strong>{totalItemCount}</strong>
              </div>
            </div>

            {cart.length === 0 ? (
              <div style={{ padding: '40px 20px', textAlign: 'center', color: 'var(--text-muted)' }}>
                <ShoppingCart size={40} style={{ margin: '0 auto 10px', opacity: 0.3 }} />
                <p style={{ margin: 0, fontWeight: 500 }}>Cart is empty.</p>
                <p style={{ margin: '4px 0 0', fontSize: '0.82rem' }}>
                  Scan product barcodes or click <strong>Manual SKU Search</strong> to begin cashier billing.
                </p>
              </div>
            ) : (
              <div style={{ overflowX: 'auto' }}>
                <table className="table" style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.88rem' }}>
                  <thead>
                    <tr style={{ borderBottom: '1px solid var(--border)' }}>
                      <th style={{ textAlign: 'left', padding: '10px 16px' }}>Product</th>
                      <th style={{ textAlign: 'right', padding: '10px 12px' }}>Unit Price</th>
                      <th style={{ textAlign: 'center', padding: '10px 12px', width: '130px' }}>Quantity</th>
                      <th style={{ textAlign: 'right', padding: '10px 12px' }}>Tax %</th>
                      <th style={{ textAlign: 'right', padding: '10px 16px' }}>Line Total</th>
                      <th style={{ width: '40px' }}></th>
                    </tr>
                  </thead>
                  <tbody>
                    {cart.map((item) => (
                      <tr key={item.product_id} style={{ borderBottom: '1px solid var(--border)' }}>
                        <td style={{ padding: '12px 16px' }}>
                          <div style={{ fontWeight: 600 }}>{item.name}</div>
                          <div style={{ fontSize: '0.78rem', color: 'var(--text-muted)', display: 'flex', gap: '8px' }}>
                            <span>SKU: {item.sku}</span>
                            {item.is_override && (
                              <span style={{ color: 'var(--accent)', fontWeight: 500 }}>• Store Override</span>
                            )}
                          </div>
                        </td>
                        <td style={{ textAlign: 'right', padding: '12px', fontWeight: 500 }}>
                          ₹{item.unit_price.toFixed(2)}
                        </td>
                        <td style={{ textAlign: 'center', padding: '12px' }}>
                          <div style={{ display: 'inline-flex', alignItems: 'center', border: '1px solid var(--border)', borderRadius: '6px', overflow: 'hidden' }}>
                            <button
                              type="button"
                              onClick={() => handleUpdateQuantity(item.product_id, -1)}
                              style={{ background: 'var(--bg-secondary)', border: 'none', padding: '6px 10px', cursor: 'pointer', color: 'var(--text-main)' }}
                            >
                              <Minus size={13} />
                            </button>
                            <span style={{ padding: '0 12px', fontWeight: 600, minWidth: '30px', textAlign: 'center' }}>
                              {item.quantity}
                            </span>
                            <button
                              type="button"
                              onClick={() => handleUpdateQuantity(item.product_id, 1)}
                              style={{ background: 'var(--bg-secondary)', border: 'none', padding: '6px 10px', cursor: 'pointer', color: 'var(--text-main)' }}
                            >
                              <Plus size={13} />
                            </button>
                          </div>
                        </td>
                        <td style={{ textAlign: 'right', padding: '12px', color: 'var(--text-muted)' }}>
                          {item.tax_rate_pct}%
                        </td>
                        <td style={{ textAlign: 'right', padding: '12px 16px', fontWeight: 600 }}>
                          ₹{item.line_total.toFixed(2)}
                        </td>
                        <td style={{ textAlign: 'center' }}>
                          <button
                            type="button"
                            onClick={() => handleRemoveItem(item.product_id)}
                            title="Remove item"
                            style={{ background: 'none', border: 'none', cursor: 'pointer', color: '#ef4444', opacity: 0.7 }}
                          >
                            <X size={16} />
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>

        {/* Right Column: Order Summary & Checkout Action */}
        <div>
          <div className="card" style={{ padding: '20px' }}>
            <div className="card-title" style={{ marginBottom: '14px' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                <Receipt size={18} color="var(--accent)" />
                <span style={{ fontSize: '1.05rem', fontWeight: 600 }}>Billing Summary</span>
              </div>
            </div>

            <div style={{ display: 'flex', flexDirection: 'column', gap: '10px', fontSize: '0.9rem', marginBottom: '16px' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                <span style={{ color: 'var(--text-muted)' }}>Total Units</span>
                <strong>{totalItemCount}</strong>
              </div>
              <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                <span style={{ color: 'var(--text-muted)' }}>Items Subtotal</span>
                <span>₹{subtotal.toFixed(2)}</span>
              </div>
              <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                <span style={{ color: 'var(--text-muted)' }}>Estimated Tax (GST)</span>
                <span>₹{estimatedTax.toFixed(2)}</span>
              </div>
              <div style={{ borderTop: '1px solid var(--border)', paddingTop: '10px', display: 'flex', justifyContent: 'space-between', fontSize: '1.25rem' }}>
                <strong>Total Amount</strong>
                <strong style={{ color: 'var(--accent)' }}>₹{grandTotal.toFixed(2)}</strong>
              </div>
            </div>

            {/* Live Ledger Notice */}
            <div style={{ padding: '12px', background: 'rgba(16, 185, 129, 0.08)', border: '1px solid rgba(16, 185, 129, 0.25)', borderRadius: '8px', fontSize: '0.8rem', color: 'var(--text-main)', marginBottom: '16px' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '6px', fontWeight: 600, color: '#10b981', marginBottom: '4px' }}>
                <CheckCircle2 size={15} />
                <span>Double-Entry Inventory Protected</span>
              </div>
              <p style={{ lineHeight: 1.4, color: 'var(--text-muted)', margin: 0 }}>
                Completing this sale automatically deducts SELLABLE inventory via MovementType.SALE in the immutable ledger.
              </p>
            </div>

            <button
              type="button"
              className="btn btn-primary"
              disabled={cart.length === 0}
              onClick={handleOpenCheckout}
              style={{
                width: '100%',
                padding: '14px',
                fontSize: '1rem',
                fontWeight: 600,
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                gap: '8px',
                backgroundColor: cart.length > 0 ? '#059669' : undefined,
                borderColor: cart.length > 0 ? '#047857' : undefined,
                cursor: cart.length > 0 ? 'pointer' : 'not-allowed'
              }}
            >
              <span>Proceed to Checkout (₹{grandTotal.toFixed(2)})</span>
            </button>
          </div>
        </div>
      </div>

      {/* Checkout & Payment Modal */}
      {isCheckoutOpen && (
        <div style={{
          position: 'fixed',
          top: 0,
          left: 0,
          right: 0,
          bottom: 0,
          backgroundColor: 'rgba(0, 0, 0, 0.65)',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          zIndex: 1000,
          padding: '20px'
        }}>
          <div className="card" style={{
            width: '100%',
            maxWidth: '540px',
            maxHeight: '90vh',
            overflowY: 'auto',
            padding: '24px'
          }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '18px' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                <Receipt size={20} color="var(--accent)" />
                <h3 style={{ fontSize: '1.2rem', fontWeight: 600, margin: 0 }}>Complete Sale & Tender</h3>
              </div>
              <button
                type="button"
                onClick={() => setIsCheckoutOpen(false)}
                style={{ background: 'none', border: 'none', cursor: 'pointer', color: 'var(--text-muted)' }}
              >
                <X size={20} />
              </button>
            </div>

            {/* Validation Warnings / Insufficient Stock Alerts */}
            {cartValidation && !cartValidation.is_checkout_allowed && (
              <div style={{
                padding: '12px',
                background: 'rgba(239, 68, 68, 0.15)',
                border: '1px solid rgba(239, 68, 68, 0.4)',
                borderRadius: '6px',
                color: '#f87171',
                fontSize: '0.85rem',
                marginBottom: '16px'
              }}>
                <div style={{ fontWeight: 600, display: 'flex', alignItems: 'center', gap: '6px', marginBottom: '4px' }}>
                  <AlertCircle size={16} />
                  <span>Cannot complete checkout: Insufficient Sellable Stock</span>
                </div>
                <ul style={{ margin: 0, paddingLeft: '18px', fontSize: '0.8rem' }}>
                  {cartValidation.warnings.map((w, idx) => (
                    <li key={idx}>{w}</li>
                  ))}
                </ul>
              </div>
            )}

            {/* Amount Due Display */}
            <div style={{
              background: 'var(--bg-secondary)',
              padding: '16px',
              borderRadius: '8px',
              textAlign: 'center',
              marginBottom: '20px'
            }}>
              <div style={{ fontSize: '0.85rem', color: 'var(--text-muted)', textTransform: 'uppercase' }}>Amount Due</div>
              <div style={{ fontSize: '2rem', fontWeight: 700, color: 'var(--accent)' }}>
                ₹{grandTotal.toFixed(2)}
              </div>
              <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)', marginTop: '4px' }}>
                {totalItemCount} items • Subtotal: ₹{subtotal.toFixed(2)} • GST: ₹{estimatedTax.toFixed(2)}
              </div>
            </div>

            {/* Payment Method Selector */}
            <div style={{ marginBottom: '18px' }}>
              <label style={{ display: 'block', fontSize: '0.85rem', fontWeight: 600, marginBottom: '8px' }}>
                Payment Method
              </label>
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: '10px' }}>
                <button
                  type="button"
                  onClick={() => {
                    setPaymentMethod('CASH');
                    setAmountPaid(grandTotal.toFixed(2));
                  }}
                  className={`btn ${paymentMethod === 'CASH' ? 'btn-primary' : 'btn-secondary'}`}
                  style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: '6px', padding: '12px 8px' }}
                >
                  <Banknote size={20} />
                  <span>Cash</span>
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setPaymentMethod('UPI');
                    setAmountPaid(grandTotal.toFixed(2));
                  }}
                  className={`btn ${paymentMethod === 'UPI' ? 'btn-primary' : 'btn-secondary'}`}
                  style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: '6px', padding: '12px 8px' }}
                >
                  <QrCode size={20} />
                  <span>UPI / QR</span>
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setPaymentMethod('CARD');
                    setAmountPaid(grandTotal.toFixed(2));
                  }}
                  className={`btn ${paymentMethod === 'CARD' ? 'btn-primary' : 'btn-secondary'}`}
                  style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: '6px', padding: '12px 8px' }}
                >
                  <CreditCard size={20} />
                  <span>Card / POS</span>
                </button>
              </div>
            </div>

            {/* Cash Tender & Change Returned */}
            {paymentMethod === 'CASH' && (
              <div style={{ marginBottom: '18px', padding: '14px', background: 'var(--bg-secondary)', borderRadius: '8px' }}>
                <label style={{ display: 'block', fontSize: '0.85rem', fontWeight: 600, marginBottom: '6px' }}>
                  Cash Tendered (₹)
                </label>
                <input
                  type="number"
                  step="0.5"
                  className="form-control"
                  value={amountPaid}
                  onChange={(e) => setAmountPaid(e.target.value)}
                  style={{ width: '100%', fontSize: '1.1rem', padding: '8px 12px', borderRadius: '6px' }}
                />

                {/* Quick Tender Buttons */}
                <div style={{ display: 'flex', gap: '6px', marginTop: '8px' }}>
                  <button
                    type="button"
                    className="btn btn-secondary"
                    style={{ fontSize: '0.75rem', padding: '4px 8px' }}
                    onClick={() => setAmountPaid(grandTotal.toFixed(2))}
                  >
                    Exact
                  </button>
                  {[100, 200, 500, 2000].map(amt => (
                    <button
                      key={amt}
                      type="button"
                      className="btn btn-secondary"
                      style={{ fontSize: '0.75rem', padding: '4px 8px' }}
                      onClick={() => setAmountPaid(amt.toString())}
                    >
                      ₹{amt}
                    </button>
                  ))}
                </div>

                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: '12px', borderTop: '1px solid var(--border)', paddingTop: '10px' }}>
                  <span style={{ fontSize: '0.9rem', color: 'var(--text-muted)' }}>Change to Return:</span>
                  <span style={{ fontSize: '1.2rem', fontWeight: 700, color: (parseFloat(amountPaid) || 0) >= grandTotal ? '#10b981' : '#f87171' }}>
                    ₹{Math.max(0, (parseFloat(amountPaid) || 0) - grandTotal).toFixed(2)}
                  </span>
                </div>
              </div>
            )}

            {/* Custom UPI QR Display & Upload */}
            {paymentMethod === 'UPI' && (
              <div style={{ marginBottom: '18px', padding: '14px', background: 'var(--bg-secondary)', borderRadius: '8px', border: '1px solid var(--border)', textAlign: 'center' }}>
                <div style={{ fontSize: '0.88rem', fontWeight: 700, marginBottom: '6px' }}>
                  Scan Store UPI QR — Payable: <span style={{ color: 'var(--accent)' }}>₹{grandTotal.toFixed(2)}</span>
                </div>
                {activeUpiQr ? (
                  <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: '10px', marginTop: '8px' }}>
                    <img
                      src={activeUpiQr}
                      alt="Store UPI Payment QR"
                      style={{ width: '190px', height: '190px', objectFit: 'contain', background: '#ffffff', padding: '8px', borderRadius: '8px', border: '1px solid var(--border)' }}
                    />
                    <span style={{ fontSize: '0.76rem', color: 'var(--text-muted)' }}>
                      {selectedStore?.name} ({selectedStore?.store_code})
                    </span>
                  </div>
                ) : (
                  <div style={{ padding: '14px', fontSize: '0.82rem', color: 'var(--text-muted)' }}>
                    No custom UPI QR uploaded for this store yet. Upload one below or in Governance → Stores.
                  </div>
                )}
                <div style={{ marginTop: '10px' }}>
                  <label className="btn btn-secondary" style={{ fontSize: '0.76rem', padding: '5px 10px', cursor: 'pointer', display: 'inline-block' }}>
                    {qrUploading ? 'Uploading QR...' : activeUpiQr ? 'Change Custom UPI QR' : 'Upload Custom UPI QR'}
                    <input type="file" accept="image/*" onChange={handleUploadStoreQr} style={{ display: 'none' }} />
                  </label>
                </div>
              </div>
            )}

            {/* Customer Details (Optional) */}
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '12px', marginBottom: '20px' }}>
              <div>
                <label style={{ display: 'block', fontSize: '0.8rem', color: 'var(--text-muted)', marginBottom: '4px' }}>
                  Customer Name (Optional)
                </label>
                <input
                  type="text"
                  placeholder="e.g. John Doe"
                  className="form-control"
                  value={customerName}
                  onChange={(e) => setCustomerName(e.target.value)}
                  style={{ width: '100%', padding: '8px 10px', borderRadius: '6px', fontSize: '0.85rem' }}
                />
              </div>
              <div>
                <label style={{ display: 'block', fontSize: '0.8rem', color: 'var(--text-muted)', marginBottom: '4px' }}>
                  Customer Mobile (for e-Receipt)
                </label>
                <input
                  type="text"
                  placeholder="e.g. 9876543210"
                  className="form-control"
                  value={customerPhone}
                  onChange={(e) => setCustomerPhone(e.target.value)}
                  style={{ width: '100%', padding: '8px 10px', borderRadius: '6px', fontSize: '0.85rem' }}
                />
              </div>
            </div>

            {/* Submit Action */}
            <button
              type="button"
              className="btn btn-primary"
              disabled={isCheckingOut || (cartValidation && !cartValidation.is_checkout_allowed)}
              onClick={handleConfirmCheckout}
              style={{
                width: '100%',
                padding: '14px',
                fontSize: '1rem',
                fontWeight: 600,
                backgroundColor: '#059669',
                borderColor: '#047857',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                gap: '8px'
              }}
            >
              <CheckCircle2 size={18} />
              <span>{isCheckingOut ? "Processing Transaction..." : `Complete Sale & Print Bill`}</span>
            </button>
          </div>
        </div>
      )}

      {/* Completed Thermal Receipt Modal */}
      {completedInvoice && (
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
          zIndex: 1100,
          padding: '20px'
        }}>
          <div className="card" style={{
            width: '100%',
            maxWidth: '420px',
            padding: '24px',
            backgroundColor: '#fff',
            color: '#111827',
            fontFamily: 'monospace',
            borderRadius: '8px',
            boxShadow: '0 25px 50px -12px rgba(0, 0, 0, 0.25)'
          }}>
            <div style={{ textAlign: 'center', borderBottom: '1px dashed #9ca3af', paddingBottom: '12px', marginBottom: '12px' }}>
              <h2 style={{ fontSize: '1.25rem', fontWeight: 700, margin: 0 }}>STOCKSIGNAL RETAIL</h2>
              <div style={{ fontSize: '0.8rem', color: '#4b5563' }}>Store: {completedInvoice.store_name || selectedStore?.name}</div>
              <div style={{ fontSize: '0.75rem', color: '#6b7280' }}>TAX INVOICE: {completedInvoice.invoice_number}</div>
              <div style={{ fontSize: '0.75rem', color: '#6b7280' }}>
                Date: {new Date(completedInvoice.sale_datetime).toLocaleString()}
              </div>
              <div style={{ fontSize: '0.75rem', color: '#6b7280' }}>Cashier: {completedInvoice.cashier_name}</div>
            </div>

            {/* Items */}
            <div style={{ borderBottom: '1px dashed #9ca3af', paddingBottom: '12px', marginBottom: '12px', fontSize: '0.8rem' }}>
              <div style={{ display: 'grid', gridTemplateColumns: '2fr 1fr 1fr', fontWeight: 700, marginBottom: '6px' }}>
                <span>Item</span>
                <span style={{ textAlign: 'center' }}>Qty</span>
                <span style={{ textAlign: 'right' }}>Total</span>
              </div>
              {completedInvoice.lines?.map((l, i) => (
                <div key={i} style={{ display: 'grid', gridTemplateColumns: '2fr 1fr 1fr', marginBottom: '4px' }}>
                  <div>
                    <div>{l.product_name}</div>
                    <div style={{ fontSize: '0.7rem', color: '#6b7280' }}>@ ₹{parseFloat(l.unit_price).toFixed(2)}</div>
                  </div>
                  <div style={{ textAlign: 'center' }}>{parseFloat(l.quantity).toFixed(0)}</div>
                  <div style={{ textAlign: 'right' }}>₹{parseFloat(l.line_total).toFixed(2)}</div>
                </div>
              ))}
            </div>

            {/* Financials */}
            <div style={{ fontSize: '0.85rem', lineHeight: 1.6, marginBottom: '14px' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                <span>Subtotal:</span>
                <span>₹{parseFloat(completedInvoice.subtotal_amount).toFixed(2)}</span>
              </div>
              <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                <span>GST:</span>
                <span>₹{parseFloat(completedInvoice.tax_amount).toFixed(2)}</span>
              </div>
              <div style={{ display: 'flex', justifyContent: 'space-between', fontWeight: 700, fontSize: '1.1rem', borderTop: '1px solid #111827', paddingTop: '4px' }}>
                <span>TOTAL:</span>
                <span>₹{parseFloat(completedInvoice.total_amount).toFixed(2)}</span>
              </div>
              <div style={{ display: 'flex', justifyContent: 'space-between', color: '#4b5563', fontSize: '0.8rem' }}>
                <span>Payment ({completedInvoice.payment_method}):</span>
                <span>₹{parseFloat(completedInvoice.amount_paid).toFixed(2)}</span>
              </div>
              {completedInvoice.payment_method === 'CASH' && (
                <div style={{ display: 'flex', justifyContent: 'space-between', color: '#059669', fontWeight: 600 }}>
                  <span>Change Returned:</span>
                  <span>₹{parseFloat(completedInvoice.change_returned).toFixed(2)}</span>
                </div>
              )}
            </div>

            <div style={{ textAlign: 'center', fontSize: '0.75rem', color: '#6b7280', borderTop: '1px dashed #9ca3af', paddingTop: '10px', marginBottom: '16px' }}>
              Thank you for shopping with us!<br />
              Inventory deduction posted directly to StockSignal Ledger.
            </div>

            <div style={{ display: 'flex', gap: '10px' }}>
              <button
                type="button"
                onClick={() => window.print()}
                className="btn btn-secondary"
                style={{ flex: 1, display: 'flex', alignItems: 'center', justifyContent: 'center', gap: '6px' }}
              >
                <Printer size={16} />
                <span>Print Bill</span>
              </button>
              <button
                type="button"
                onClick={() => setCompletedInvoice(null)}
                className="btn btn-primary"
                style={{ flex: 1, backgroundColor: '#059669', borderColor: '#047857' }}
              >
                Next Sale
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Manual Product Search Modal */}
      {isSearchOpen && (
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
          zIndex: 1000,
          padding: '20px'
        }}>
          <div className="card" style={{
            width: '100%',
            maxWidth: '560px',
            maxHeight: '85vh',
            overflowY: 'auto',
            padding: '20px'
          }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '14px' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                <PackageSearch size={18} color="var(--accent)" />
                <h3 style={{ fontSize: '1.05rem', fontWeight: 600 }}>Manual Product Search</h3>
              </div>
              <button
                type="button"
                onClick={() => setIsSearchOpen(false)}
                style={{ background: 'none', border: 'none', cursor: 'pointer', color: 'var(--text-muted)' }}
              >
                <X size={18} />
              </button>
            </div>

            <div style={{ marginBottom: '14px' }}>
              <input
                type="text"
                autoFocus
                placeholder="Type product name, SKU, or brand..."
                value={searchQuery}
                onChange={(e) => handleSearchProducts(e.target.value)}
                style={{
                  width: '100%',
                  padding: '10px 12px',
                  borderRadius: '6px',
                  border: '1px solid var(--border)',
                  background: 'var(--bg-secondary)',
                  color: 'var(--text-main)',
                  fontSize: '0.9rem'
                }}
              />
            </div>

            {searchLoading ? (
              <div style={{ textAlign: 'center', padding: '24px', color: 'var(--text-muted)', fontSize: '0.85rem' }}>
                Searching catalogue...
              </div>
            ) : searchResults.length === 0 ? (
              <div style={{ textAlign: 'center', padding: '24px', color: 'var(--text-muted)', fontSize: '0.85rem' }}>
                {searchQuery.trim() ? "No matching products found." : "Start typing to search products."}
              </div>
            ) : (
              <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
                {searchResults.map((p) => (
                  <div
                    key={p.id}
                    onClick={() => handleSelectSearchedProduct(p)}
                    style={{
                      padding: '10px 12px',
                      borderRadius: '6px',
                      border: '1px solid var(--border)',
                      background: 'var(--bg-secondary)',
                      cursor: 'pointer',
                      display: 'flex',
                      justifyContent: 'space-between',
                      alignItems: 'center',
                      transition: 'background 0.2s'
                    }}
                  >
                    <div>
                      <div style={{ fontWeight: 600, fontSize: '0.9rem' }}>{p.name}</div>
                      <div style={{ fontSize: '0.78rem', color: 'var(--text-muted)' }}>
                        SKU: <code style={{ color: 'var(--accent)' }}>{p.sku}</code> • Brand: {p.brand || '—'}
                      </div>
                    </div>
                    <div style={{ textAlign: 'right' }}>
                      <div style={{ fontWeight: 600, color: 'var(--accent)' }}>₹{Number(p.base_selling_price || 0).toFixed(2)}</div>
                      <div style={{ fontSize: '0.72rem', color: 'var(--text-muted)' }}>Click to Add</div>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      {/* Recent Store Invoices History */}
      <div className="card" style={{ padding: '16px 20px' }}>
        <h3 style={{ fontSize: '1rem', fontWeight: 600, marginBottom: '12px', display: 'flex', alignItems: 'center', gap: '8px' }}>
          <History size={18} color="var(--accent)" />
          Recent Sales Transactions at this Store
        </h3>

        {recentInvoices.length === 0 ? (
          <div style={{ textAlign: 'center', padding: '20px', color: 'var(--text-muted)', fontSize: '0.85rem' }}>
            No sales completed yet at this store register.
          </div>
        ) : (
          <div style={{ overflowX: 'auto' }}>
            <table style={{ width: '100%', borderCollapse: 'collapse', textAlign: 'left', fontSize: '0.85rem' }}>
              <thead>
                <tr style={{ borderBottom: '1px solid var(--border)', color: 'var(--text-muted)' }}>
                  <th style={{ padding: '8px 12px' }}>Invoice #</th>
                  <th style={{ padding: '8px 12px' }}>Time</th>
                  <th style={{ padding: '8px 12px' }}>Payment</th>
                  <th style={{ padding: '8px 12px' }}>Customer</th>
                  <th style={{ padding: '8px 12px' }}>Items</th>
                  <th style={{ padding: '8px 12px', textAlign: 'right' }}>Total</th>
                  <th style={{ padding: '8px 12px', textAlign: 'center' }}>Status</th>
                </tr>
              </thead>
              <tbody>
                {recentInvoices.map((inv) => (
                  <tr key={inv.id} style={{ borderBottom: '1px solid var(--border)' }}>
                    <td style={{ padding: '10px 12px', fontWeight: 600, fontFamily: 'monospace' }}>
                      {inv.invoice_number}
                    </td>
                    <td style={{ padding: '10px 12px', color: 'var(--text-muted)' }}>
                      {new Date(inv.sale_datetime).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                    </td>
                    <td style={{ padding: '10px 12px' }}>
                      <span className="badge" style={{ backgroundColor: 'rgba(37, 99, 235, 0.15)', color: '#60a5fa' }}>
                        {inv.payment_method}
                      </span>
                    </td>
                    <td style={{ padding: '10px 12px' }}>{inv.customer_name || 'Walk-in Customer'}</td>
                    <td style={{ padding: '10px 12px' }}>{inv.lines?.length || 0} line(s)</td>
                    <td style={{ padding: '10px 12px', textAlign: 'right', fontWeight: 600 }}>
                      ₹{parseFloat(inv.total_amount).toFixed(2)}
                    </td>
                    <td style={{ padding: '10px 12px', textAlign: 'center' }}>
                      <span className="badge" style={{ backgroundColor: 'rgba(16, 185, 129, 0.2)', color: '#34d399' }}>
                        {inv.status}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Mobile Camera Barcode Scanner Modal */}
      <MobileBarcodeScanner
        isOpen={isCameraScannerOpen}
        onClose={() => setIsCameraScannerOpen(false)}
        apiBase={apiBase}
        organizationId={organizationId}
        storeId={selectedStore?.id}
        onScanSuccess={handleScanSuccess}
        onScanError={handleScanError}
      />
    </div>
  );
}
