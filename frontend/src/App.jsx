import React, { useState, useEffect } from 'react';
import { 
  Boxes, 
  AlertTriangle, 
  Clock, 
  TrendingUp, 
  ShieldCheck, 
  RefreshCw, 
  Store as StoreIcon, 
  UploadCloud, 
  FileSpreadsheet, 
  CheckCircle2, 
  XCircle, 
  AlertCircle, 
  LineChart,
  Package,
  ShoppingCart,
  RotateCcw,
  Truck,
  PackageCheck,
  Shield,
  UserCheck,
  LogOut,
  User
} from 'lucide-react';
import ProductCatalog from './components/ProductCatalog';
import POSWorkspace from './components/POSWorkspace';
import ReturnsWorkspace from './components/ReturnsWorkspace';
import ProcurementWorkspace from './components/ProcurementWorkspace';
import GRNWorkspace from './components/GRNWorkspace';
import UnifiedLedgerWorkspace from './components/UnifiedLedgerWorkspace';
import StockCountWorkspace from './components/StockCountWorkspace';
import AdminWorkspace from './components/AdminWorkspace';
import RootAdminWorkspace from './components/RootAdminWorkspace';
import LoginScreen from './components/LoginScreen';
import AccessDenied from './components/AccessDenied';
import ProfileSettings from './components/ProfileSettings';
import {
  clearStoredToken,
  getStoredToken,
  installAuthFetchInterceptor,
  setStoredToken,
} from './utils/authSession';

const RAW_API_BASE = (import.meta.env.VITE_API_BASE || 'http://localhost:8000/api/v1').replace(/\/+$/, '');
const API_BASE = RAW_API_BASE.endsWith('/api/v1') ? RAW_API_BASE : `${RAW_API_BASE}/api/v1`;

const NAV_GROUPS = [
  {
    title: 'Store Operations',
    items: [
      { id: 'pos', label: 'POS Billing & Checkout', icon: ShoppingCart, perms: ['pos:access'] },
      { id: 'returns', label: 'Returns & Refunds', icon: RotateCcw, perms: ['returns:process'] },
      { id: 'products', label: 'Product Master & Barcodes', icon: Package, perms: ['products:view', 'products:manage'] },
      { id: 'procurement', label: 'Suppliers & Purchase Orders', icon: Truck, perms: ['procurement:view', 'procurement:manage'] },
      { id: 'grn', label: 'Goods Receiving (GRN)', icon: PackageCheck, perms: ['grn:view', 'grn:manage'] },
    ],
  },
  {
    title: 'Inventory & Ledger',
    items: [
      { id: 'ledger', label: 'Unified Double-Entry Ledger', icon: Boxes, perms: ['ledger:view'] },
      { id: 'reconciliation', label: 'Physical Stock Audit & Count', icon: ShieldCheck, perms: ['stock_counts:view', 'stock_counts:manage'] },
    ],
  },
  {
    title: 'AI & Decision Support',
    items: [
      { id: 'dashboard', label: 'Overview & Live Health', icon: TrendingUp, perms: ['stores:view', 'org:view', 'platform:view'] },
      { id: 'forecasting', label: 'Demand Forecast (ML)', icon: LineChart, perms: ['forecasting:view'] },
      { id: 'perishables', label: 'Perishable Expiry (FEFO)', icon: Clock, perms: ['perishables:view'] },
      { id: 'recommendations', label: 'Action Recommendations', icon: AlertTriangle, perms: ['recommendations:view', 'recommendations:view_own'] },
      { id: 'uploads', label: 'Data Ingestion', icon: UploadCloud, perms: ['uploads:manage'] },
    ],
  },
  {
    title: 'Administration',
    items: [
      { id: 'platform', label: 'Platform Owner (Root Admin)', icon: Shield, perms: ['platform:view'] },
      { id: 'admin', label: 'Retailer Governance & Staff', icon: Shield, perms: ['org:view', 'users:view', 'users:manage', 'users:manage_store', 'stores:manage', 'subscription:view', 'audit:view'] },
      { id: 'profile', label: 'Profile & Security', icon: User, perms: ['profile:view', 'pos:access'] },
    ],
  },
];

const ALL_NAV_ITEMS = NAV_GROUPS.flatMap((g) => g.items);

function getTabFromUrl() {
  const params = new URLSearchParams(window.location.search);
  return params.get('tab') || null;
}

export default function App() {
  const [authReady, setAuthReady] = useState(false);
  const [authUser, setAuthUser] = useState(null);
  const [permissions, setPermissions] = useState([]);
  const [organizationName, setOrganizationName] = useState('');
  const [assignedStores, setAssignedStores] = useState([]);

  const [activeTab, setActiveTabState] = useState(() => getTabFromUrl() || 'pos');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  // Core selection state
  const [stores, setStores] = useState([]);
  const [selectedStore, setSelectedStore] = useState(null);

  // Dynamic data states
  const [overview, setOverview] = useState(null);
  const [recommendations, setRecommendations] = useState([]);
  const [recFilter, setRecFilter] = useState('ALL');
  const [recFeedback, setRecFeedback] = useState(null);
  const [outcomeSummary, setOutcomeSummary] = useState(null);
  const [urgentBatches, setUrgentBatches] = useState([]);
  const [recentMovements, setRecentMovements] = useState([]);

  // Forecasting Tab State
  const [storeProducts, setStoreProducts] = useState([]);
  const [selectedProduct, setSelectedProduct] = useState(null);
  const [forecastData, setForecastData] = useState(null);
  const [forecastLoading, setForecastLoading] = useState(false);

  // Upload Management State
  const [uploadCategory, setUploadCategory] = useState('SALES');
  const [uploadFile, setUploadFile] = useState(null);
  const [uploadLoading, setUploadLoading] = useState(false);
  const [uploadPreview, setUploadPreview] = useState(null);
  const [uploadResult, setUploadResult] = useState(null);
  const [uploadBatches, setUploadBatches] = useState([]);

  const hasAnyPerm = (reqPerms = []) => {
    if (!reqPerms || reqPerms.length === 0) return true;
    return reqPerms.some((p) => permissions.includes(p));
  };

  const setActiveTab = (tabId) => {
    setActiveTabState(tabId);
    const url = new URL(window.location.href);
    url.searchParams.set('tab', tabId);
    window.history.pushState({}, '', url.toString());
  };

  const handleLogout = async () => {
    try {
      await fetch(`${API_BASE}/auth/logout`, { method: 'POST' });
    } catch (_) {
      // ignore network errors on logout
    }
    clearStoredToken();
    setAuthUser(null);
    setPermissions([]);
    setStores([]);
    setSelectedStore(null);
    setAssignedStores([]);
  };

  const getDefaultTabForRole = (role, perms) => {
    const can = (list) => list.some((p) => perms.includes(p));
    if (role === 'SUPER_ADMIN') return 'platform';
    if (role === 'RETAILER_ADMIN') return 'admin';
    if (role === 'STORE_MANAGER' && can(['stores:view'])) return 'dashboard';
    if (can(['pos:access'])) return 'pos';
    const firstAllowed = ALL_NAV_ITEMS.find((i) => can(i.perms));
    return firstAllowed ? firstAllowed.id : 'profile';
  };

  const hydrateSession = async (isInitialLogin = false) => {
    const token = getStoredToken();
    if (!token) {
      setAuthReady(true);
      return;
    }
    try {
      const res = await fetch(`${API_BASE}/auth/me`);
      if (!res.ok) {
        clearStoredToken();
        setAuthUser(null);
        setPermissions([]);
        setAuthReady(true);
        return;
      }
      const data = await res.json();
      const perms = data.permissions || data.user?.permissions || [];
      setAuthUser(data.user);
      setPermissions(perms);
      setOrganizationName(data.organization_name || '');
      setAssignedStores(data.assigned_stores || []);

      const urlTab = getTabFromUrl();
      if (isInitialLogin || !urlTab) {
        setActiveTab(getDefaultTabForRole(data.user.role, perms));
      }
      await fetchStores(data.assigned_stores);
    } catch (err) {
      console.warn('Session hydration failed:', err);
    } finally {
      setAuthReady(true);
    }
  };

  useEffect(() => {
    installAuthFetchInterceptor(API_BASE, () => {
      setAuthUser(null);
      setPermissions([]);
      setStores([]);
      setSelectedStore(null);
    });
    hydrateSession(false);

    const onPopState = () => {
      const t = getTabFromUrl();
      if (t) setActiveTabState(t);
    };
    window.addEventListener('popstate', onPopState);
    return () => window.removeEventListener('popstate', onPopState);
  }, []);

  const handleLoginSuccess = async (loginData) => {
    setStoredToken(loginData.access_token);
    await hydrateSession(true);
  };

  // Fetch store data on selection change
  useEffect(() => {
    if (authUser && selectedStore && permissions.length > 0) {
      loadStoreData(selectedStore.organization_id, selectedStore.id, permissions);
      if (permissions.includes('uploads:manage')) {
        fetchUploadBatches(selectedStore.organization_id);
      }
      if (permissions.includes('forecasting:view')) {
        fetchStoreProducts(selectedStore.organization_id, selectedStore.id);
      }
    }
  }, [selectedStore, authUser, permissions]);

  const fetchStores = async (fallbackStores = null) => {
    try {
      setLoading(true);
      setError(null);
      const res = await fetch(`${API_BASE}/decision-support/stores`);
      if (!res.ok) throw new Error(`HTTP ${res.status}: Failed to fetch stores`);
      const data = await res.json();
      setStores(data);
      if (data.length > 0) {
        setSelectedStore((prev) => (prev && data.some((s) => s.id === prev.id) ? prev : data[0]));
      } else if (fallbackStores && fallbackStores.length > 0) {
        setStores(fallbackStores);
        setSelectedStore(fallbackStores[0]);
      }
    } catch (err) {
      console.warn("Could not load live stores:", err);
      setError(`Cannot reach StockSignal Backend API (${API_BASE}). Check that the backend service is deployed and running.`);
    } finally {
      setLoading(false);
    }
  };

  const fetchStoreProducts = async (orgId, storeId) => {
    try {
      const res = await fetch(`${API_BASE}/decision-support/store-products?organization_id=${orgId}&store_id=${storeId}`);
      if (res.ok) {
        const prods = await res.json();
        setStoreProducts(prods);
        if (prods.length > 0) {
          setSelectedProduct(prods[0]);
          fetchForecast(orgId, storeId, prods[0].product_id);
        }
      }
    } catch (err) {
      console.warn("Could not load store products:", err);
    }
  };

  const fetchForecast = async (orgId, storeId, productId) => {
    try {
      setForecastLoading(true);
      const res = await fetch(`${API_BASE}/decision-support/forecast?organization_id=${orgId}&store_id=${storeId}&product_id=${productId}&horizon_days=14`);
      if (res.ok) {
        const fc = await res.json();
        setForecastData(fc);
      }
    } catch (err) {
      console.error("Forecast error:", err);
    } finally {
      setForecastLoading(false);
    }
  };

  const loadStoreData = async (orgId, storeId, activePerms = permissions) => {
    const can = (list) => list.some((p) => activePerms.includes(p));
    try {
      setLoading(true);
      setError(null);

      // 1. Fetch Overview KPIs
      if (can(['stores:view', 'recommendations:view', 'pos:access'])) {
        const overviewRes = await fetch(`${API_BASE}/decision-support/overview?organization_id=${orgId}&store_id=${storeId}`);
        if (overviewRes.ok) {
          const overviewData = await overviewRes.json();
          setOverview(overviewData);
        }
      }

      // 2. Fetch Urgent Perishable Batches
      if (can(['perishables:view', 'recommendations:view'])) {
        const perishRes = await fetch(`${API_BASE}/decision-support/perishable/urgent?organization_id=${orgId}&store_id=${storeId}&min_tier=WATCH`);
        if (perishRes.ok) {
          const perishData = await perishRes.json();
          setUrgentBatches(perishData);
        }
      }

      // 3. Fetch Recommendations
      if (can(['recommendations:view', 'recommendations:view_own'])) {
        const recsRes = await fetch(`${API_BASE}/decision-support/recommendations?organization_id=${orgId}&store_id=${storeId}`);
        if (recsRes.ok) {
          const recsData = await recsRes.json();
          setRecommendations(recsData);
        }
      }

      // 4. Fetch Ledger History
      if (can(['ledger:view'])) {
        const histRes = await fetch(`${API_BASE}/inventory/history?organization_id=${orgId}&store_id=${storeId}&limit=15`);
        if (histRes.ok) {
          const histData = await histRes.json();
          setRecentMovements(histData);
        }
      }

      // 5. Fetch Outcome Tracking Summary
      if (can(['recommendations:view', 'recommendations:view_own'])) {
        const outcomeRes = await fetch(`${API_BASE}/decision-support/recommendations/outcomes/summary?organization_id=${orgId}&store_id=${storeId}`);
        if (outcomeRes.ok) {
          const outcomeData = await outcomeRes.json();
          setOutcomeSummary(outcomeData);
        }
      }

    } catch (err) {
      console.error("Data load error:", err);
      setError("Error synchronizing store operational metrics.");
    } finally {
      setLoading(false);
    }
  };

  const handleApproveRec = async (recId) => {
    if (!selectedStore) return;
    setRecFeedback(null);
    try {
      const res = await fetch(`${API_BASE}/decision-support/recommendations/${recId}/approve`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          organization_id: selectedStore.organization_id,
          approver_name: authUser?.full_name || 'Store Manager',
          notes: 'Authorized via Decision Support Console',
        }),
      });
      if (res.ok) {
        setRecFeedback({ type: 'success', text: 'Action approved and persisted.' });
        await loadStoreData(selectedStore.organization_id, selectedStore.id);
      } else {
        const err = await res.json();
        setRecFeedback({ type: 'error', text: `Approval error: ${err.detail || 'Could not approve recommendation'}` });
      }
    } catch (e) {
      setRecFeedback({ type: 'error', text: `Approval request failed: ${e.message}` });
    }
  };

  const handleRejectRec = async (recId) => {
    if (!selectedStore) return;
    setRecFeedback(null);
    try {
      const res = await fetch(`${API_BASE}/decision-support/recommendations/${recId}/reject`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          organization_id: selectedStore.organization_id,
          rejecter_name: authUser?.full_name || 'Store Manager',
          reason: 'Dismissed by store operator',
        }),
      });
      if (res.ok) {
        setRecFeedback({ type: 'success', text: 'Recommendation dismissed.' });
        await loadStoreData(selectedStore.organization_id, selectedStore.id);
      } else {
        const err = await res.json();
        setRecFeedback({ type: 'error', text: `Dismiss error: ${err.detail || 'Could not dismiss recommendation'}` });
      }
    } catch (e) {
      setRecFeedback({ type: 'error', text: `Dismiss request failed: ${e.message}` });
    }
  };

  const handleExecuteRec = async (recId) => {
    if (!selectedStore) return;
    setRecFeedback(null);
    try {
      const res = await fetch(`${API_BASE}/decision-support/recommendations/${recId}/execute`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          organization_id: selectedStore.organization_id,
          execution_notes: `Executed by ${authUser?.full_name || 'Store Staff'}`,
        }),
      });
      if (res.ok) {
        setRecFeedback({ type: 'success', text: 'Action marked as COMPLETED.' });
        await loadStoreData(selectedStore.organization_id, selectedStore.id);
      } else {
        const err = await res.json();
        setRecFeedback({ type: 'error', text: `Execution error: ${err.detail || 'Could not execute recommendation'}` });
      }
    } catch (e) {
      setRecFeedback({ type: 'error', text: `Execution request failed: ${e.message}` });
    }
  };

  const handleVerifyRec = async (rec) => {
    if (!selectedStore) return;
    setRecFeedback(null);
    try {
      const res = await fetch(`${API_BASE}/decision-support/recommendations/${rec.recommendation_id}/verify`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          organization_id: selectedStore.organization_id,
          verifier_name: authUser?.full_name || 'Store Manager',
          realized_benefit: Number(rec.estimated_benefit_value || 0),
          outcome_notes: 'Verified post-execution outcome',
        }),
      });
      if (res.ok) {
        setRecFeedback({ type: 'success', text: 'Action outcome VERIFIED.' });
        await loadStoreData(selectedStore.organization_id, selectedStore.id);
      } else {
        const err = await res.json();
        setRecFeedback({ type: 'error', text: `Verification error: ${err.detail || 'Could not verify recommendation'}` });
      }
    } catch (e) {
      setRecFeedback({ type: 'error', text: `Verification request failed: ${e.message}` });
    }
  };

  const fetchUploadBatches = async (orgId) => {
    try {
      const res = await fetch(`${API_BASE}/data/batches?organization_id=${orgId}`);
      if (res.ok) {
        const data = await res.json();
        setUploadBatches(data);
      }
    } catch (err) {
      console.warn("Could not fetch batches:", err);
    }
  };

  const handleFileChange = async (file) => {
    setUploadFile(file);
    setUploadPreview(null);
    setUploadResult(null);
    if (!file) return;

    try {
      const formData = new FormData();
      formData.append('file', file);
      formData.append('category', uploadCategory);

      const res = await fetch(`${API_BASE}/data/preview`, {
        method: 'POST',
        body: formData,
      });
      if (res.ok) {
        const preview = await res.json();
        setUploadPreview(preview);
      }
    } catch (err) {
      console.warn("Could not generate file preview:", err);
    }
  };

  const handleFileUpload = async (e) => {
    e.preventDefault();
    if (!uploadFile || !selectedStore) return;

    try {
      setUploadLoading(true);
      setUploadResult(null);

      const formData = new FormData();
      formData.append('file', uploadFile);
      formData.append('organization_id', selectedStore.organization_id);
      formData.append('category', uploadCategory);
      formData.append('auto_process', 'true');

      const res = await fetch(`${API_BASE}/data/upload`, {
        method: 'POST',
        body: formData,
      });

      const data = await res.json();
      setUploadResult(data);
      setUploadFile(null);
      setUploadPreview(null);

      // Refresh store & batches list
      loadStoreData(selectedStore.organization_id, selectedStore.id);
      fetchUploadBatches(selectedStore.organization_id);

    } catch (err) {
      console.error("Upload error:", err);
      setUploadResult({ status: 'FAILED', error_summary: 'Network error submitting upload.' });
    } finally {
      setUploadLoading(false);
    }
  };

  if (!authReady) {
    return (
      <div style={{ minHeight: '100vh', display: 'flex', alignItems: 'center', justifyContent: 'center', color: 'var(--text-muted)' }}>
        Verifying authenticated session...
      </div>
    );
  }

  if (!authUser) {
    return <LoginScreen apiBase={API_BASE} onLoginSuccess={handleLoginSuccess} />;
  }

  const activeNavItem = ALL_NAV_ITEMS.find((i) => i.id === activeTab);
  const isTabPermitted = !activeNavItem || hasAnyPerm(activeNavItem.perms);
  const showStoreKpis =
    isTabPermitted &&
    hasAnyPerm(['stores:view', 'recommendations:view']) &&
    ['dashboard', 'forecasting', 'perishables', 'recommendations', 'ledger', 'reconciliation'].includes(activeTab);

  return (
    <div className="app-container">
      {/* Sidebar (Dynamically Generated from Server Permissions) */}
      <aside className="sidebar">
        <div className="sidebar-header">
          <div className="logo-icon">SS</div>
          <div>
            <h2 style={{ fontSize: '1.05rem', fontWeight: 700 }}>StockSignal</h2>
            <p style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>
              {organizationName || 'AI Inventory Integrity'}
            </p>
          </div>
        </div>

        <nav className="sidebar-nav">
          {NAV_GROUPS.map((group, gIdx) => {
            const visibleItems = group.items.filter((item) => hasAnyPerm(item.perms));
            if (visibleItems.length === 0) return null;
            return (
              <React.Fragment key={group.title}>
                <div style={{ padding: gIdx === 0 ? '8px 12px 4px 12px' : '16px 12px 4px 12px', fontSize: '0.7rem', fontWeight: 700, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.05em' }}>
                  {group.title}
                </div>
                {visibleItems.map((item) => {
                  const IconComp = item.icon;
                  return (
                    <div
                      key={item.id}
                      className={`nav-item ${activeTab === item.id ? 'active' : ''}`}
                      onClick={() => setActiveTab(item.id)}
                    >
                      <IconComp size={18} />
                      <span>{item.label}</span>
                    </div>
                  );
                })}
              </React.Fragment>
            );
          })}
        </nav>
      </aside>

      {/* Main Content Area */}
      <main className="main-content">
        <div className="top-bar">
          <div>
            <div style={{ display: 'flex', alignItems: 'center', gap: '12px' }}>
              <h1 style={{ fontSize: '1.6rem', fontWeight: 700 }}>Operational Decision Support</h1>
            </div>
            <div style={{ display: 'flex', alignItems: 'center', gap: '12px', marginTop: '6px' }}>
              <StoreIcon size={16} color="var(--accent)" />
              <label style={{ fontSize: '0.9rem', color: 'var(--text-muted)' }}>Active Store:</label>
              {stores.length > 0 ? (
                <select 
                  style={{
                    background: 'var(--bg-secondary)',
                    color: 'var(--text-main)',
                    border: '1px solid var(--border)',
                    padding: '4px 10px',
                    borderRadius: '6px'
                  }}
                  value={selectedStore?.id || ''}
                  onChange={(e) => {
                    const found = stores.find(s => s.id === e.target.value);
                    if (found) setSelectedStore(found);
                  }}
                >
                  {stores.map(s => (
                    <option key={s.id} value={s.id}>{s.name} ({s.store_code})</option>
                  ))}
                </select>
              ) : (
                <span style={{ fontSize: '0.85rem', color: 'var(--text-muted)' }}>
                  {loading ? 'Discovering stores...' : 'No stores registered.'}
                </span>
              )}
            </div>
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
            {/* Authenticated User Identity */}
            <button
              type="button"
              onClick={() => setActiveTab('profile')}
              title="View Profile & Security Settings"
              style={{ display: 'flex', alignItems: 'center', gap: '8px', padding: '5px 12px', background: 'var(--bg-secondary)', borderRadius: '6px', border: '1px solid var(--border)', cursor: 'pointer', color: 'var(--text-main)' }}
            >
              <UserCheck size={16} color="var(--accent)" />
              <div style={{ display: 'flex', flexDirection: 'column', textAlign: 'left' }}>
                <span style={{ fontSize: '0.8rem', fontWeight: 600 }}>{authUser.full_name}</span>
                <span style={{ color: 'var(--accent)', fontSize: '0.7rem', fontWeight: 700 }}>
                  {authUser.role}
                </span>
              </div>
            </button>

            <button 
              className="btn" 
              onClick={() => selectedStore && loadStoreData(selectedStore.organization_id, selectedStore.id)}
              disabled={loading}
              style={{ display: 'flex', alignItems: 'center', gap: '6px' }}
            >
              <RefreshCw size={15} className={loading ? 'spin' : ''} />
              {loading ? 'Syncing...' : 'Refresh'}
            </button>

            <button
              className="btn"
              onClick={handleLogout}
              title="Sign Out"
              style={{ display: 'flex', alignItems: 'center', gap: '6px', borderColor: 'rgba(220,38,38,0.35)', color: '#ef4444' }}
            >
              <LogOut size={15} />
              <span>Logout</span>
            </button>
          </div>
        </div>

        {error && (
          <div style={{ padding: '12px 16px', background: 'rgba(220, 38, 38, 0.08)', border: '1px solid rgba(220, 38, 38, 0.35)', borderRadius: '8px', marginBottom: '24px', color: '#b91c1c' }}>
            {error}
          </div>
        )}

        {/* Global Key Stats — Visible only on authorized management/analytics views */}
        {showStoreKpis && (
        <div className="stats-grid">
          <div className="stat-card">
            <div className="stat-label">Active Monitored SKUs</div>
            <div className="stat-value">{overview ? overview.active_skus : (loading ? '...' : 0)}</div>
            <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)', marginTop: '4px' }}>
              {overview && overview.active_skus > 0 ? 'Live in catalog' : 'No store products'}
            </div>
          </div>

          <div className="stat-card">
            <div className="stat-label">Sellable Stock On Hand</div>
            <div className="stat-value" style={{ color: 'var(--accent)' }}>
              {overview?.total_sellable_units !== undefined ? Math.round(Number(overview.total_sellable_units)).toLocaleString() : (loading ? '...' : 0)}
            </div>
            <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)', marginTop: '4px' }}>
              Ledger verified units
            </div>
          </div>

          <div className="stat-card">
            <div className="stat-label">Inventory Asset Valuation</div>
            <div className="stat-value" style={{ color: 'var(--text-main)' }}>
              ₹{overview?.total_inventory_valuation !== undefined ? Math.round(Number(overview.total_inventory_valuation)).toLocaleString('en-IN') : '0'}
            </div>
            <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)', marginTop: '4px' }}>
              At purchase cost basis
            </div>
          </div>

          <div className="stat-card">
            <div className="stat-label">Perishable Batches on Watch</div>
            <div className="stat-value" style={{ color: urgentBatches.length > 0 ? 'var(--warning)' : 'var(--text-main)' }}>
              {urgentBatches.length}
            </div>
            <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)', marginTop: '4px' }}>
              {urgentBatches.length > 0 ? 'FEFO action advised' : 'All rotations safe'}
            </div>
          </div>

          <div className="stat-card">
            <div className="stat-label">Estimated Value at Risk</div>
            <div className="stat-value" style={{ color: overview?.total_value_at_risk > 0 ? 'var(--danger)' : 'var(--text-main)' }}>
              ₹{overview ? Math.round(Number(overview.total_value_at_risk || 0)).toLocaleString('en-IN') : '0'}
            </div>
            <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)', marginTop: '4px' }}>
              Potential expiry loss
            </div>
          </div>

          <div className="stat-card">
            <div className="stat-label">Pending Action Interventions</div>
            <div className="stat-value">{recommendations.length}</div>
            <div style={{ fontSize: '0.8rem', color: 'var(--accent)', marginTop: '4px' }}>
              {recommendations.length > 0 ? 'Prioritized actions' : 'Zero flags'}
            </div>
          </div>
        </div>
        )}

        {!isTabPermitted && (
          <AccessDenied
            requiredPermissions={activeNavItem?.perms || []}
            userRole={authUser.role}
            onGoHome={() => setActiveTab(getDefaultTabForRole(authUser.role, permissions))}
          />
        )}

        {/* Product Master & Barcodes Tab */}
        {isTabPermitted && activeTab === 'products' && (
          <ProductCatalog 
            apiBase={API_BASE}
            organizationId={selectedStore?.organization_id}
            selectedStore={selectedStore}
          />
        )}

        {/* POS Terminal & Barcode Scanner Tab (Phase 2 Foundation) */}
        {isTabPermitted && activeTab === 'pos' && (
          <POSWorkspace
            apiBase={API_BASE}
            organizationId={selectedStore?.organization_id || authUser.organization_id}
            selectedStore={selectedStore}
            cashierName={authUser.full_name}
            registerCode={`REG-${selectedStore?.store_code || '01'}-EXPRESS`}
            onStoreUpdated={() => fetchStores(assignedStores)}
          />
        )}

        {/* Returns & Refunds Tab (Phase 6) */}
        {isTabPermitted && activeTab === 'returns' && (
          <ReturnsWorkspace
            apiBase={API_BASE}
            organizationId={selectedStore?.organization_id}
            selectedStore={selectedStore}
          />
        )}

        {/* Procurement & Purchase Orders Tab (Phase 3) */}
        {isTabPermitted && activeTab === 'procurement' && (
          <ProcurementWorkspace
            apiBase={API_BASE}
            organizationId={selectedStore?.organization_id}
            selectedStore={selectedStore}
          />
        )}

        {/* Goods Receiving (GRN) Tab (Phase 4) */}
        {isTabPermitted && activeTab === 'grn' && (
          <GRNWorkspace
            apiBase={API_BASE}
            organizationId={selectedStore?.organization_id}
            selectedStore={selectedStore}
          />
        )}

        {/* Demand Forecasting Tab (LightGBM Trained Model) */}
        {isTabPermitted && activeTab === 'forecasting' && (
          <div className="card">
            <div className="card-title">
              <div>
                <span style={{ fontSize: '1.1rem', fontWeight: 600 }}>Machine Learning Demand Forecast & Stockout Runway</span>
                {forecastData && (
                  <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)', marginTop: '4px' }}>
                    {forecastData.product_name} • SKU: <code style={{ color: 'var(--accent)' }}>{forecastData.sku}</code> • Category: <strong>{forecastData.category}</strong>
                  </div>
                )}
              </div>
              <div style={{ display: 'flex', gap: '8px' }}>
                <span className="badge badge-watch">
                  {forecastData?.model_used || 'LightGBM Regressor'}
                </span>
                {forecastData && (
                  <span className={`badge ${forecastData.data_source === 'STORE_TRANSACTION_HISTORY' ? 'badge-safe' : 'badge-watch'}`}>
                    {forecastData.data_source === 'STORE_TRANSACTION_HISTORY'
                      ? `Live History (${forecastData.historical_days_recorded}d recorded)`
                      : 'Retail Category Prior'}
                  </span>
                )}
              </div>
            </div>

            <div style={{ display: 'flex', gap: '16px', alignItems: 'center', marginBottom: '24px', flexWrap: 'wrap' }}>
              <label style={{ fontSize: '0.9rem', color: 'var(--text-muted)' }}>Select Product / SKU:</label>
              <select
                style={{
                  background: 'var(--bg-secondary)',
                  color: 'var(--text-main)',
                  border: '1px solid var(--border)',
                  padding: '8px 14px',
                  borderRadius: '6px',
                  minWidth: '280px'
                }}
                value={selectedProduct?.product_id || ''}
                onChange={(e) => {
                  const p = storeProducts.find(item => item.product_id === e.target.value);
                  if (p && selectedStore) {
                    setSelectedProduct(p);
                    fetchForecast(selectedStore.organization_id, selectedStore.id, p.product_id);
                  }
                }}
              >
                {storeProducts.map(p => (
                  <option key={p.product_id} value={p.product_id}>
                    {p.name} ({p.sku}) — {p.category}
                  </option>
                ))}
              </select>
            </div>

            {forecastLoading ? (
              <p style={{ color: 'var(--text-muted)', padding: '32px 0', textAlign: 'center' }}>
                <RefreshCw size={20} className="spin" style={{ display: 'inline', marginRight: '8px' }} />
                Generating recursive LightGBM ML inference projections...
              </p>
            ) : forecastData ? (
              <>
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: '16px', marginBottom: '24px' }}>
                  <div style={{ background: 'var(--bg-secondary)', padding: '16px', borderRadius: '8px', border: '1px solid var(--border)' }}>
                    <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>Current Sellable Stock</div>
                    <div style={{ fontSize: '1.4rem', fontWeight: 700, marginTop: '4px' }}>
                      {Math.round(Number(forecastData.current_sellable_stock || 0))} <span style={{ fontSize: '0.8rem', fontWeight: 400, color: 'var(--text-muted)' }}>units</span>
                    </div>
                  </div>

                  <div style={{ background: 'var(--bg-secondary)', padding: '16px', borderRadius: '8px', border: '1px solid var(--border)' }}>
                    <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>Avg Daily Burn Rate</div>
                    <div style={{ fontSize: '1.4rem', fontWeight: 700, marginTop: '4px', color: 'var(--text-main)' }}>
                      {Math.round(Number(forecastData.avg_daily_sales || 0))} <span style={{ fontSize: '0.8rem', fontWeight: 400, color: 'var(--text-muted)' }}>units/day</span>
                    </div>
                  </div>

                  <div style={{ background: 'var(--bg-secondary)', padding: '16px', borderRadius: '8px', border: '1px solid var(--border)' }}>
                    <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>14-Day Projected Demand</div>
                    <div style={{ fontSize: '1.4rem', fontWeight: 700, marginTop: '4px', color: 'var(--accent)' }}>
                      {Math.round(Number(forecastData.projected_demand || 0))} <span style={{ fontSize: '0.8rem', fontWeight: 400, color: 'var(--text-muted)' }}>units</span>
                    </div>
                  </div>

                  <div style={{ background: 'var(--bg-secondary)', padding: '16px', borderRadius: '8px', border: '1px solid var(--border)' }}>
                    <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>Estimated Inventory Runway</div>
                    <div style={{ fontSize: '1.4rem', fontWeight: 700, marginTop: '4px' }}>
                      {Math.round(Number(forecastData.days_of_supply || 0))} <span style={{ fontSize: '0.8rem', fontWeight: 400, color: 'var(--text-muted)' }}>days</span>
                    </div>
                  </div>

                  <div style={{ background: 'var(--bg-secondary)', padding: '16px', borderRadius: '8px', border: '1px solid var(--border)' }}>
                    <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>Stockout Risk Level</div>
                    <div style={{ marginTop: '6px' }}>
                      <span className={`badge badge-${forecastData.stockout_risk.toLowerCase()}`}>
                        {forecastData.stockout_risk}
                      </span>
                    </div>
                  </div>
                </div>

                {/* SVG Demand & Inventory Runway Graphs */}
                {(() => {
                  const seriesItems = forecastData.daily_forecast_series && forecastData.daily_forecast_series.length > 0
                    ? forecastData.daily_forecast_series
                    : (forecastData.daily_forecast || []).map((v, i) => {
                        const d = new Date();
                        d.setDate(d.getDate() + i);
                        return {
                          date: d.toISOString().slice(0, 10),
                          day_label: d.toLocaleDateString('en-GB', { day: '2-digit', month: 'short' }),
                          weekday: d.toLocaleDateString('en-US', { weekday: 'short' }),
                          predicted_units: Math.round(Number(v || 0)),
                        };
                      });
                  const series = seriesItems.map(item => Math.round(Number(item.predicted_units || 0)));
                  const n = series.length || 14;
                  const maxDemand = Math.max(...series, 1);
                  const avgBurn = Math.round(Number(forecastData.avg_daily_sales || 0));
                  const W = 740, H = 228, padL = 44, padR = 24, padT = 24, padB = 40;
                  const plotW = W - padL - padR;
                  const plotH = H - padT - padB;
                  const yTop = Math.ceil(maxDemand * 1.2) || 10;

                  const pts = seriesItems.map((item, i) => {
                    const val = Math.round(Number(item.predicted_units || 0));
                    const x = padL + (n > 1 ? (i / (n - 1)) * plotW : plotW / 2);
                    const y = padT + plotH - (val / yTop) * plotH;
                    const isWeekend = item.weekday === 'Sat' || item.weekday === 'Sun';
                    return { x, y, val, isWeekend, day: i + 1, date: item.date, dayLabel: item.day_label, weekday: item.weekday };
                  });
                  const linePath = pts.map((p, i) => `${i === 0 ? 'M' : 'L'}${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(' ');
                  const areaPath = pts.length
                    ? `${linePath} L${pts[pts.length - 1].x.toFixed(1)},${(padT + plotH).toFixed(1)} L${pts[0].x.toFixed(1)},${(padT + plotH).toFixed(1)} Z`
                    : '';
                  const avgY = padT + plotH - Math.min(1, avgBurn / yTop) * plotH;

                  // Inventory Depletion Curve (Day 0 -> Day N)
                  const startStock = Math.round(Number(forecastData.current_sellable_stock || 0));
                  let running = startStock;
                  let stockoutDay = startStock <= 0 ? 0 : null;
                  const stockPtsRaw = [{ day: 0, stock: startStock }];
                  series.forEach((d, i) => {
                    running = Math.max(0, running - d);
                    if (running === 0 && stockoutDay === null) stockoutDay = i + 1;
                    stockPtsRaw.push({ day: i + 1, stock: running });
                  });
                  const stockTop = Math.max(startStock, 10);
                  const sPts = stockPtsRaw.map((pt, i) => {
                    const x = padL + (i / n) * plotW;
                    const y = padT + plotH - (pt.stock / stockTop) * plotH;
                    return { x, y, ...pt };
                  });
                  const sLinePath = sPts.map((p, i) => `${i === 0 ? 'M' : 'L'}${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(' ');
                  const sAreaPath = `${sLinePath} L${sPts[sPts.length - 1].x.toFixed(1)},${(padT + plotH).toFixed(1)} L${sPts[0].x.toFixed(1)},${(padT + plotH).toFixed(1)} Z`;

                  return (
                    <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(360px, 1fr))', gap: '20px', marginBottom: '24px' }}>
                      {/* Graph 1: 14-Day Demand Line & Area Chart */}
                      <div style={{ background: 'var(--bg-secondary)', border: '1px solid var(--border)', borderRadius: '10px', padding: '16px' }}>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '8px' }}>
                          <h4 style={{ fontSize: '0.95rem', margin: 0 }}>14-Day Demand Forecast Curve</h4>
                          <span style={{ fontSize: '0.75rem', color: 'var(--accent)', fontWeight: 600 }}>
                            Avg: {avgBurn} units/day
                          </span>
                        </div>
                        <svg viewBox={`0 0 ${W} ${H}`} style={{ width: '100%', height: 'auto', display: 'block' }}>
                          <defs>
                            <linearGradient id="demandAreaGrad" x1="0" y1="0" x2="0" y2="1">
                              <stop offset="0%" stopColor="#2563eb" stopOpacity="0.24" />
                              <stop offset="100%" stopColor="#2563eb" stopOpacity="0.02" />
                            </linearGradient>
                          </defs>
                          {/* Horizontal gridlines */}
                          {[0, 0.25, 0.5, 0.75, 1].map((t, gi) => {
                            const gy = padT + plotH * (1 - t);
                            const gVal = Math.round(yTop * t);
                            return (
                              <g key={gi}>
                                <line x1={padL} y1={gy} x2={W - padR} y2={gy} stroke="#e2e8f0" strokeWidth="1" />
                                <text x={padL - 8} y={gy + 4} textAnchor="end" fontSize="11" fill="#64748b">{gVal}</text>
                              </g>
                            );
                          })}
                          {/* Weekend highlight bands */}
                          {pts.filter(p => p.isWeekend).map((p) => (
                            <rect key={`wk-${p.day}`} x={p.x - 16} y={padT} width="32" height={plotH} fill="rgba(37, 99, 235, 0.06)" rx="4" />
                          ))}
                          {/* Avg burn dashed line */}
                          <line x1={padL} y1={avgY} x2={W - padR} y2={avgY} stroke="#94a3b8" strokeWidth="1.5" strokeDasharray="5 4" />
                          {/* Area & Line */}
                          <path d={areaPath} fill="url(#demandAreaGrad)" />
                          <path d={linePath} fill="none" stroke="#2563eb" strokeWidth="2.5" strokeLinejoin="round" />
                          {/* Data Points + Labels */}
                          {pts.map((p) => (
                            <g key={p.day}>
                              <circle cx={p.x} cy={p.y} r="4.5" fill={p.isWeekend ? '#1d4ed8' : '#ffffff'} stroke="#2563eb" strokeWidth="2.2" />
                              <text x={p.x} y={p.y - 9} textAnchor="middle" fontSize="11" fontWeight="600" fill="#0f172a">
                                {p.val}
                              </text>
                              <text x={p.x} y={H - 12} textAnchor="middle" fontSize="9.5" fontWeight={p.isWeekend ? '700' : '400'} fill={p.isWeekend ? '#2563eb' : '#64748b'}>
                                {p.dayLabel}
                              </text>
                            </g>
                          ))}
                        </svg>
                      </div>

                      {/* Graph 2: Projected Inventory Depletion Curve */}
                      <div style={{ background: 'var(--bg-secondary)', border: '1px solid var(--border)', borderRadius: '10px', padding: '16px' }}>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '8px' }}>
                          <h4 style={{ fontSize: '0.95rem', margin: 0 }}>Projected Stock Depletion & Runway</h4>
                          <span style={{ fontSize: '0.75rem', fontWeight: 600, color: stockoutDay !== null ? 'var(--danger)' : 'var(--success)' }}>
                            {stockoutDay !== null ? `Stockout projected: Day ${stockoutDay}` : `In stock through Day ${n}`}
                          </span>
                        </div>
                        <svg viewBox={`0 0 ${W} ${H}`} style={{ width: '100%', height: 'auto', display: 'block' }}>
                          <defs>
                            <linearGradient id="stockAreaGrad" x1="0" y1="0" x2="0" y2="1">
                              <stop offset="0%" stopColor={stockoutDay !== null ? '#dc2626' : '#059669'} stopOpacity="0.22" />
                              <stop offset="100%" stopColor={stockoutDay !== null ? '#dc2626' : '#059669'} stopOpacity="0.02" />
                            </linearGradient>
                          </defs>
                          {[0, 0.25, 0.5, 0.75, 1].map((t, gi) => {
                            const gy = padT + plotH * (1 - t);
                            const gVal = Math.round(stockTop * t);
                            return (
                              <g key={gi}>
                                <line x1={padL} y1={gy} x2={W - padR} y2={gy} stroke="#e2e8f0" strokeWidth="1" />
                                <text x={padL - 8} y={gy + 4} textAnchor="end" fontSize="11" fill="#64748b">{gVal}</text>
                              </g>
                            );
                          })}
                          <path d={sAreaPath} fill="url(#stockAreaGrad)" />
                          <path d={sLinePath} fill="none" stroke={stockoutDay !== null ? '#dc2626' : '#059669'} strokeWidth="2.5" strokeLinejoin="round" />
                          {sPts.map((p, idx) => (
                            <g key={p.day}>
                              <circle cx={p.x} cy={p.y} r="3.8" fill="#ffffff" stroke={p.stock === 0 ? '#dc2626' : (stockoutDay !== null ? '#dc2626' : '#059669')} strokeWidth="2" />
                              {(idx === 0 || idx === sPts.length - 1 || p.day === stockoutDay || idx % 3 === 0) && (
                                <text x={p.x} y={Math.max(14, p.y - 8)} textAnchor="middle" fontSize="10.5" fontWeight="600" fill="#0f172a">
                                  {p.stock}
                                </text>
                              )}
                              {(idx % 2 === 0 || idx === sPts.length - 1) && (
                                <text x={p.x} y={H - 10} textAnchor="middle" fontSize="11" fill="#64748b">
                                  {p.day === 0 ? 'Now' : `D${p.day}`}
                                </text>
                              )}
                            </g>
                          ))}
                        </svg>
                      </div>
                    </div>
                  );
                })()}

                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '12px', flexWrap: 'wrap', gap: '8px' }}>
                  <h4 style={{ fontSize: '0.95rem', margin: 0 }}>
                    Day-by-Day ML Projected Sales Breakdown ({forecastData.forecast_start_date || 'Today'} → {forecastData.forecast_end_date || '+14 Days'})
                  </h4>
                  <span style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>
                    Weekend peaks highlight Saturday/Sunday retail surges
                  </span>
                </div>

                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(7, 1fr)', gap: '8px', marginBottom: '20px' }}>
                  {(forecastData.daily_forecast_series && forecastData.daily_forecast_series.length > 0
                    ? forecastData.daily_forecast_series
                    : forecastData.daily_forecast.map((val, idx) => {
                        const d = new Date();
                        d.setDate(d.getDate() + idx);
                        return {
                          date: d.toISOString().slice(0, 10),
                          day_label: d.toLocaleDateString('en-GB', { day: '2-digit', month: 'short' }),
                          weekday: d.toLocaleDateString('en-US', { weekday: 'short' }),
                          predicted_units: val,
                        };
                      })
                  ).map((item, idx) => {
                    const roundedVal = Math.round(Number(item.predicted_units || 0));
                    const isWeekend = item.weekday === 'Sat' || item.weekday === 'Sun';
                    const maxVal = Math.max(...forecastData.daily_forecast.map(v => Math.round(Number(v || 0))), 1);
                    const pct = Math.min(100, Math.round((roundedVal / maxVal) * 100));

                    return (
                      <div
                        key={item.date || idx}
                        style={{
                          background: isWeekend ? 'rgba(59, 130, 246, 0.08)' : 'var(--bg-secondary)',
                          border: isWeekend ? '1px solid rgba(59, 130, 246, 0.3)' : '1px solid var(--border)',
                          borderRadius: '6px',
                          padding: '10px 8px',
                          textAlign: 'center',
                          position: 'relative'
                        }}
                      >
                        <div style={{ fontSize: '0.72rem', color: isWeekend ? 'var(--accent)' : 'var(--text-muted)', fontWeight: 600 }}>
                          {item.day_label} • {item.weekday} {isWeekend ? '⭐' : ''}
                        </div>
                        <div style={{ fontSize: '0.64rem', color: 'var(--text-muted)', marginTop: '2px' }}>
                          {item.date}
                        </div>
                        <div style={{ fontSize: '1.15rem', fontWeight: 700, color: 'var(--text-main)', margin: '4px 0' }}>
                          {roundedVal}
                        </div>
                        {/* Visual mini bar */}
                        <div style={{ height: '4px', background: 'var(--border)', borderRadius: '2px', overflow: 'hidden' }}>
                          <div style={{ width: `${pct}%`, height: '100%', background: isWeekend ? 'var(--accent)' : 'var(--text-muted)' }} />
                        </div>
                      </div>
                    );
                  })}
                </div>

                <div style={{ padding: '12px 16px', background: 'var(--bg-secondary)', borderRadius: '6px', fontSize: '0.8rem', color: 'var(--text-muted)', borderLeft: '3px solid var(--accent)' }}>
                  🤖 <strong>Model Details:</strong> {forecastData.model_used}. Recursive autoregression computes multi-step lag features (lag_1, lag_7, lag_28) and rolling means (7d, 14d, 28d). Uploading new sales data via Data Management updates these demand curves and runways automatically.
                </div>
              </>
            ) : (
              <p style={{ color: 'var(--text-muted)' }}>Select a product to view forecasting projections.</p>
            )}
          </div>
        )}

        {/* Dashboard Overview */}
        {isTabPermitted && activeTab === 'dashboard' && (
          <>
            {/* Overview Analytics Graphs */}
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(340px, 1fr))', gap: '20px', marginBottom: '24px' }}>
              <div className="card" style={{ marginBottom: 0 }}>
                <div className="card-title">
                  <span>Perishable Value at Risk by Batch</span>
                  <span style={{ fontSize: '0.78rem', color: 'var(--text-muted)' }}>Top urgent batches (₹)</span>
                </div>
                {urgentBatches.length > 0 ? (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
                    {(() => {
                      const topBatches = urgentBatches.slice(0, 5);
                      const maxRisk = Math.max(...topBatches.map(b => Number(b.value_at_risk || 0)), 1);
                      return topBatches.map((b) => {
                        const riskVal = Math.round(Number(b.value_at_risk || 0));
                        const pct = Math.max(4, Math.round((riskVal / maxRisk) * 100));
                        const tierColor = b.risk_tier === 'CRITICAL' || b.risk_tier === 'EXPIRED'
                          ? 'var(--danger)'
                          : b.risk_tier === 'URGENT'
                            ? 'var(--warning)'
                            : 'var(--accent)';
                        return (
                          <div key={b.batch_id}>
                            <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.82rem', marginBottom: '4px' }}>
                              <span>
                                <strong>{b.sku || b.batch_code}</strong>{' '}
                                <span style={{ color: 'var(--text-muted)' }}>({b.days_remaining}d left)</span>
                              </span>
                              <span style={{ fontWeight: 700, color: tierColor }}>₹{riskVal.toLocaleString('en-IN')}</span>
                            </div>
                            <div style={{ height: '10px', background: '#f1f5f9', borderRadius: '6px', overflow: 'hidden' }}>
                              <div style={{ width: `${pct}%`, height: '100%', background: tierColor, borderRadius: '6px' }} />
                            </div>
                          </div>
                        );
                      });
                    })()}
                  </div>
                ) : (
                  <p style={{ color: 'var(--text-muted)', fontSize: '0.88rem' }}>No urgent perishable risk detected.</p>
                )}
              </div>

              <div className="card" style={{ marginBottom: 0 }}>
                <div className="card-title">
                  <span>Pending Interventions by Priority</span>
                  <span style={{ fontSize: '0.78rem', color: 'var(--text-muted)' }}>{recommendations.length} active</span>
                </div>
                {recommendations.length > 0 ? (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
                    {(['CRITICAL', 'HIGH', 'MEDIUM', 'LOW']).map((lvl) => {
                      const count = recommendations.filter(r => r.priority === lvl).length;
                      const pct = Math.round((count / Math.max(recommendations.length, 1)) * 100);
                      const barColor = lvl === 'CRITICAL' ? 'var(--danger)' : lvl === 'HIGH' ? 'var(--warning)' : lvl === 'MEDIUM' ? 'var(--accent)' : 'var(--success)';
                      return (
                        <div key={lvl}>
                          <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.82rem', marginBottom: '4px' }}>
                            <span style={{ fontWeight: 600 }}>{lvl}</span>
                            <span style={{ color: 'var(--text-muted)' }}>{count} ({pct}%)</span>
                          </div>
                          <div style={{ height: '10px', background: '#f1f5f9', borderRadius: '6px', overflow: 'hidden' }}>
                            <div style={{ width: `${pct}%`, height: '100%', background: barColor, borderRadius: '6px' }} />
                          </div>
                        </div>
                      );
                    })}
                  </div>
                ) : (
                  <p style={{ color: 'var(--text-muted)', fontSize: '0.88rem' }}>Zero pending recommendations.</p>
                )}
              </div>
            </div>

            <div className="card">
              <div className="card-title">
                <span>Active Algorithmic Recommendations</span>
                <span className="badge badge-watch">{recommendations.length} Found</span>
              </div>
              {recommendations.length > 0 ? (
                <table>
                  <thead>
                    <tr>
                      <th>Action Type</th>
                      <th>Priority</th>
                      <th>SKU</th>
                      <th>Operational Reasoning</th>
                    </tr>
                  </thead>
                  <tbody>
                    {recommendations.slice(0, 5).map((r, idx) => (
                      <tr key={r.recommendation_id || idx}>
                        <td><strong>{r.action_type}</strong></td>
                        <td>
                          <span className={`badge badge-${r.priority.toLowerCase()}`}>
                            {r.priority}
                          </span>
                        </td>
                        <td><code>{r.sku || 'N/A'}</code></td>
                        <td>{r.reason}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              ) : (
                <p style={{ color: 'var(--text-muted)', padding: '16px 0' }}>
                  No active recommendations. Inventory levels and rotations are currently aligned.
                </p>
              )}
            </div>

            <div className="card">
              <div className="card-title">
                <span>Recent Ledger Movements</span>
                <span style={{ fontSize: '0.85rem', color: 'var(--text-muted)' }}>Verified Double-Entry Postings</span>
              </div>
              {recentMovements.length > 0 ? (
                <table>
                  <thead>
                    <tr>
                      <th>Occurred At</th>
                      <th>Movement Type</th>
                      <th>Quantity Delta</th>
                      <th>Source System</th>
                      <th>Idempotency Key</th>
                    </tr>
                  </thead>
                  <tbody>
                    {recentMovements.map(m => (
                      <tr key={m.id}>
                        <td>{new Date(m.occurred_at).toLocaleString()}</td>
                        <td><strong>{m.movement_type}</strong></td>
                        <td style={{ color: Number(m.quantity_delta) >= 0 ? 'var(--success)' : 'var(--danger)' }}>
                          {m.quantity_delta}
                        </td>
                        <td>{m.source_system}</td>
                        <td><small style={{ color: 'var(--text-muted)' }}>{m.idempotency_key?.slice(0, 12)}...</small></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              ) : (
                <p style={{ color: 'var(--text-muted)', padding: '16px 0' }}>
                  No ledger transactions recorded for this store yet.
                </p>
              )}
            </div>
          </>
        )}

        {/* Data Ingestion & Management Screen */}
        {isTabPermitted && activeTab === 'uploads' && (
          <>
            <div className="card">
              <div className="card-title">
                <span>Retail Dataset Ingestion Wizard</span>
                <span className="badge badge-watch">CSV / Excel Parser</span>
              </div>
              <p style={{ color: 'var(--text-muted)', marginBottom: '20px' }}>
                Upload POS sales logs, inventory snapshots, or Goods Received Notes (GRN). Data is validated for schema fidelity, duplicate-checked via SHA-256 hash, and ingested atomically into the double-entry ledger.
              </p>

              <form onSubmit={handleFileUpload} style={{ display: 'grid', gridTemplateColumns: '1fr 1fr auto', gap: '16px', alignItems: 'end' }}>
                <div>
                  <label style={{ display: 'block', fontSize: '0.85rem', color: 'var(--text-muted)', marginBottom: '6px' }}>Dataset Category</label>
                  <select 
                    value={uploadCategory} 
                    onChange={e => setUploadCategory(e.target.value)}
                    style={{ width: '100%', background: 'var(--bg-secondary)', color: 'var(--text-main)', border: '1px solid var(--border)', padding: '8px 12px', borderRadius: '6px' }}
                  >
                    <option value="SALES">Daily POS Sales (sku, store_code, quantity, occurred_at)</option>
                    <option value="INVENTORY_SNAPSHOT">Inventory Snapshot (sku, store_code, counted_qty)</option>
                    <option value="GOODS_RECEIVED">Goods Received Notes (sku, store_code, quantity, invoice_number)</option>
                    <option value="PHYSICAL_COUNT">Physical Audit Count (sku, store_code, bucket, quantity)</option>
                  </select>
                </div>

                <div>
                  <label style={{ display: 'block', fontSize: '0.85rem', color: 'var(--text-muted)', marginBottom: '6px' }}>Select File (CSV or Excel)</label>
                  <input 
                    type="file" 
                    accept=".csv, .xlsx, .xls"
                    onChange={e => handleFileChange(e.target.files[0])}
                    style={{ width: '100%', background: 'var(--bg-secondary)', color: 'var(--text-main)', border: '1px solid var(--border)', padding: '6px 12px', borderRadius: '6px' }}
                  />
                </div>

                <button 
                  type="submit" 
                  className="btn" 
                  disabled={uploadLoading || !uploadFile}
                  style={{ display: 'flex', alignItems: 'center', gap: '8px', height: '40px' }}
                >
                  <UploadCloud size={16} />
                  {uploadLoading ? 'Ingesting...' : 'Import Dataset'}
                </button>
              </form>

              {/* Real-time File Schema & Column Mapping Preview */}
              {uploadPreview && (
                <div style={{ marginTop: '20px', padding: '16px', background: 'var(--bg-secondary)', border: '1px solid var(--border)', borderRadius: '8px' }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '10px' }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                      <FileSpreadsheet size={18} color="var(--accent)" />
                      <strong>File Inspection: {uploadPreview.file_name}</strong>
                    </div>
                    <span className={`badge ${uploadPreview.is_valid_schema ? 'badge-safe' : 'badge-critical'}`}>
                      {uploadPreview.is_valid_schema ? 'Schema Valid & Matched' : 'Missing Required Columns'}
                    </span>
                  </div>

                  <div style={{ fontSize: '0.85rem', color: 'var(--text-muted)', marginBottom: '12px' }}>
                    Total Rows Detected: <strong>{uploadPreview.total_detected_rows}</strong> | Matched: {uploadPreview.matched_columns.join(', ')}
                    {uploadPreview.missing_columns.length > 0 && (
                      <span style={{ color: 'var(--danger)', marginLeft: '12px' }}>
                        Missing: {uploadPreview.missing_columns.join(', ')}
                      </span>
                    )}
                  </div>

                  {uploadPreview.sample_preview && uploadPreview.sample_preview.length > 0 && (
                    <div style={{ overflowX: 'auto' }}>
                      <table style={{ fontSize: '0.8rem' }}>
                        <thead>
                          <tr>
                            {uploadPreview.headers.map((h, i) => (
                              <th key={i}>{h}</th>
                            ))}
                          </tr>
                        </thead>
                        <tbody>
                          {uploadPreview.sample_preview.map((row, idx) => (
                            <tr key={idx}>
                              {uploadPreview.headers.map((h, i) => (
                                <td key={i}>{row[h]}</td>
                              ))}
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                </div>
              )}

              {uploadResult && (
                <div style={{ marginTop: '20px', padding: '16px', borderRadius: '8px', background: uploadResult.status === 'COMPLETED' ? 'rgba(16, 185, 129, 0.15)' : 'rgba(239, 68, 68, 0.15)', border: '1px solid ' + (uploadResult.status === 'COMPLETED' ? 'rgba(16, 185, 129, 0.4)' : 'rgba(239, 68, 68, 0.4)') }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '10px', fontWeight: 600 }}>
                    {uploadResult.status === 'COMPLETED' ? <CheckCircle2 size={18} color="var(--success)" /> : <AlertCircle size={18} color="var(--danger)" />}
                    <span>Status: {uploadResult.status}</span>
                  </div>
                  <p style={{ fontSize: '0.85rem', marginTop: '6px' }}>
                    File: <strong>{uploadResult.file_name}</strong> | Total: {uploadResult.total_rows} | Valid: {uploadResult.valid_rows} | Rejected: {uploadResult.rejected_rows}
                  </p>
                  {uploadResult.error_summary && (
                    <p style={{ color: '#fca5a5', fontSize: '0.85rem', marginTop: '4px' }}>{uploadResult.error_summary}</p>
                  )}
                </div>
              )}
            </div>

            <div className="card">
              <div className="card-title">
                <span>Dataset Ingestion Audit Log</span>
                <span style={{ fontSize: '0.85rem', color: 'var(--text-muted)' }}>Historical Data Lineage</span>
              </div>
              {uploadBatches.length > 0 ? (
                <table>
                  <thead>
                    <tr>
                      <th>Upload Date</th>
                      <th>Category</th>
                      <th>File Name</th>
                      <th>Status</th>
                      <th>Total Rows</th>
                      <th>Valid Rows</th>
                      <th>Rejections</th>
                    </tr>
                  </thead>
                  <tbody>
                    {uploadBatches.map(b => (
                      <tr key={b.id}>
                        <td>{new Date(b.created_at).toLocaleString()}</td>
                        <td><strong>{b.category}</strong></td>
                        <td>{b.file_name}</td>
                        <td>
                          <span className={`badge badge-${b.status.toLowerCase().replace('_', '-')}`}>
                            {b.status}
                          </span>
                        </td>
                        <td>{b.total_rows}</td>
                        <td style={{ color: 'var(--success)' }}>{b.valid_rows}</td>
                        <td style={{ color: b.rejected_rows > 0 ? 'var(--danger)' : 'var(--text-muted)' }}>{b.rejected_rows}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              ) : (
                <p style={{ color: 'var(--text-muted)', padding: '16px 0' }}>No datasets uploaded yet.</p>
              )}
            </div>
          </>
        )}

        {/* Unified Double-Entry Ledger View (Phase 7) */}
        {isTabPermitted && activeTab === 'ledger' && (
          <UnifiedLedgerWorkspace
            apiBase={API_BASE}
            organizationId={selectedStore?.organization_id}
            selectedStore={selectedStore}
          />
        )}

        {/* Perishables View */}
        {isTabPermitted && activeTab === 'perishables' && (
          <div className="card">
            <div className="card-title" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <span>Perishable Batch Shelf-Life Monitor (FEFO Ranking)</span>
              <span style={{ fontSize: '0.78rem', color: 'var(--text-muted)' }}>
                Exposure values are probabilistic estimates based on SKU velocity
              </span>
            </div>
            <div style={{ padding: '8px 12px', background: 'var(--bg-secondary)', borderLeft: '3px solid var(--accent)', fontSize: '0.8rem', color: 'var(--text-muted)', marginBottom: '14px', borderRadius: '4px' }}>
              ℹ️ <strong>Estimation Transparency:</strong> In supermarket environments without barcode batch scanning at POS checkout, batch depletion assumes FEFO (First-Expiry-First-Out) stock rotation at SKU level. Monetary exposure is estimated.
            </div>
            {urgentBatches.length > 0 ? (
              <table>
                <thead>
                  <tr>
                    <th>FEFO</th>
                    <th>Batch Code</th>
                    <th>Days Left</th>
                    <th>Risk Tier</th>
                    <th>Sellable Qty</th>
                    <th>Exp. Demand</th>
                    <th>Est. Unsold</th>
                    <th>Est. Exposure (Value at Risk)</th>
                    <th>Model Confidence</th>
                  </tr>
                </thead>
                <tbody>
                  {urgentBatches.map(b => (
                    <tr key={b.batch_id}>
                      <td><span className="badge" style={{ background: '#3b82f6', color: '#fff' }}>#{b.fefo_rank || 1}</span></td>
                      <td>
                        <strong>{b.batch_code || b.batch_id.slice(0, 8)}</strong>
                        {b.sku && <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>SKU: {b.sku}</div>}
                      </td>
                      <td>{b.days_remaining !== null ? `${b.days_remaining} days` : 'No Expiry'}</td>
                      <td>
                        <span className={`badge badge-${b.risk_tier.toLowerCase()}`}>
                          {b.risk_tier}
                        </span>
                      </td>
                      <td>{b.current_qty}</td>
                      <td>{b.expected_demand_before_expiry}</td>
                      <td style={{ color: Number(b.estimated_unsold_qty) > 0 ? 'var(--danger)' : 'var(--text-main)', fontWeight: 600 }}>
                        {b.estimated_unsold_qty}
                      </td>
                      <td>
                        <strong>₹{Number(b.value_at_risk).toLocaleString()}</strong>
                        <div style={{ fontSize: '0.7rem', color: 'var(--text-muted)' }}>Estimated</div>
                      </td>
                      <td>
                        <span className="badge" style={{ 
                          background: b.confidence_level === 'HIGH_CONFIDENCE' ? 'rgba(34, 197, 94, 0.15)' : 'rgba(234, 179, 8, 0.15)',
                          color: b.confidence_level === 'HIGH_CONFIDENCE' ? '#16a34a' : '#ca8a04',
                          border: `1px solid ${b.confidence_level === 'HIGH_CONFIDENCE' ? '#16a34a' : '#ca8a04'}`
                        }}>
                          {b.confidence_level || 'ESTIMATED'}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : (
              <p style={{ color: 'var(--text-muted)', padding: '16px 0' }}>
                No batches on urgent watch. Stock rotation is within safe thresholds.
              </p>
            )}
          </div>
        )}

        {/* Audit & Discrepancies View (Phase Eight Stock Count & Physical Reconciliation) */}
        {isTabPermitted && activeTab === 'reconciliation' && (
          <StockCountWorkspace
            apiBase={API_BASE}
            organizationId={selectedStore?.organization_id}
            selectedStore={selectedStore}
          />
        )}

        {/* Recommendations View */}
        {isTabPermitted && activeTab === 'recommendations' && (
          <div>
            {/* Outcome Tracking Summary Dashboard */}
            {outcomeSummary?.financial_outcomes && (
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: '14px', marginBottom: '16px' }}>
                <div className="card" style={{ padding: '14px', borderLeft: '4px solid #ef4444' }}>
                  <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)', textTransform: 'uppercase' }}>Predicted Opportunity (Exposure)</div>
                  <div style={{ fontSize: '1.25rem', fontWeight: 700, marginTop: '4px' }}>
                    ₹{Number(outcomeSummary.financial_outcomes.predicted_opportunity_value).toLocaleString()}
                  </div>
                  <div style={{ fontSize: '0.72rem', color: 'var(--text-muted)', marginTop: '2px' }}>Total identified inventory at risk</div>
                </div>
                <div className="card" style={{ padding: '14px', borderLeft: '4px solid #3b82f6' }}>
                  <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)', textTransform: 'uppercase' }}>Estimated Benefit (Modeled)</div>
                  <div style={{ fontSize: '1.25rem', fontWeight: 700, marginTop: '4px', color: '#3b82f6' }}>
                    ₹{Number(outcomeSummary.financial_outcomes.estimated_benefit_value).toLocaleString()}
                  </div>
                  <div style={{ fontSize: '0.72rem', color: 'var(--text-muted)', marginTop: '2px' }}>Projected clearance & replenishment recovery</div>
                </div>
                <div className="card" style={{ padding: '14px', borderLeft: '4px solid #10b981' }}>
                  <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)', textTransform: 'uppercase' }}>Verified Realized Benefit</div>
                  <div style={{ fontSize: '1.25rem', fontWeight: 700, marginTop: '4px', color: '#10b981' }}>
                    ₹{Number(outcomeSummary.financial_outcomes.verified_realized_benefit).toLocaleString()}
                  </div>
                  <div style={{ fontSize: '0.72rem', color: 'var(--text-muted)', marginTop: '2px' }}>Audited post-execution actual outcome</div>
                </div>
                <div className="card" style={{ padding: '14px', borderLeft: '4px solid #8b5cf6' }}>
                  <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)', textTransform: 'uppercase' }}>Realization Rate</div>
                  <div style={{ fontSize: '1.25rem', fontWeight: 700, marginTop: '4px', color: '#8b5cf6' }}>
                    {outcomeSummary.financial_outcomes.benefit_realization_rate_pct}%
                  </div>
                  <div style={{ fontSize: '0.72rem', color: 'var(--text-muted)', marginTop: '2px' }}>Realized vs. estimated conversion</div>
                </div>
              </div>
            )}

            <div className="card">
              <div className="card-title" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '10px' }}>
                <span>Decision-Support Recommendations (Human-in-the-Loop)</span>
                <div style={{ display: 'flex', gap: '6px', flexWrap: 'wrap' }}>
                  {['ALL', 'PENDING', 'APPROVED', 'IN_PROGRESS', 'COMPLETED', 'VERIFIED', 'REJECTED'].map((st) => (
                    <button
                      key={st}
                      type="button"
                      onClick={() => setRecFilter(st)}
                      className={`btn ${recFilter === st ? 'btn-primary' : ''}`}
                      style={{ padding: '4px 10px', fontSize: '0.72rem' }}
                    >
                      {st.replace('_', ' ')}
                    </button>
                  ))}
                </div>
              </div>
              {recFeedback && (
                <div style={{
                  padding: '8px 12px',
                  borderRadius: '6px',
                  marginBottom: '12px',
                  fontSize: '0.84rem',
                  background: recFeedback.type === 'error' ? 'rgba(220, 38, 38, 0.12)' : 'rgba(16, 185, 129, 0.12)',
                  color: recFeedback.type === 'error' ? '#ef4444' : '#10b981',
                  border: `1px solid ${recFeedback.type === 'error' ? 'rgba(220, 38, 38, 0.35)' : 'rgba(16, 185, 129, 0.35)'}`,
                }}>
                  {recFeedback.text}
                </div>
              )}
              <div style={{ padding: '8px 12px', background: 'var(--bg-secondary)', borderLeft: '3px solid var(--accent)', fontSize: '0.8rem', color: 'var(--text-muted)', marginBottom: '14px', borderRadius: '4px' }}>
                🛡️ <strong>Operational Safeguard:</strong> Recommendations are explainable decision aids synthesized from physical discrepancy audits, ML forecasts, and FEFO expiry risk. No price changes or inventory orders execute without authorized human sign-off.
              </div>
              {(() => {
                const visibleRecs = recFilter === 'ALL'
                  ? recommendations
                  : recommendations.filter((item) => (item.status || 'PENDING') === recFilter);
                return visibleRecs.length > 0 ? (
                <div style={{ display: 'flex', flexDirection: 'column', gap: '14px' }}>
                  {visibleRecs.map(r => {
                    const recStatus = r.status || 'PENDING';
                    const isPending = recStatus === 'PENDING' || recStatus === 'PENDING_REVIEW';
                    return (
                    <div key={r.recommendation_id} style={{ padding: '16px', background: 'var(--bg-secondary)', border: '1px solid var(--border)', borderRadius: '8px' }}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '8px', flexWrap: 'wrap', gap: '8px' }}>
                        <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                          <span className={`badge badge-${r.priority.toLowerCase()}`}>{r.priority}</span>
                          <strong style={{ color: 'var(--accent)' }}>{r.action_type}</strong>
                          <span className={`badge ${recStatus === 'VERIFIED' || recStatus === 'COMPLETED' ? 'badge-safe' : recStatus === 'REJECTED' ? 'badge-critical' : 'badge-watch'}`}>
                            {recStatus}
                          </span>
                          {r.detail?.recommended_markdown_pct ? (
                            <span className="badge" style={{ background: '#f59e0b', color: '#fff' }}>
                              {r.detail.recommended_markdown_pct}% Markdown Review
                            </span>
                          ) : null}
                        </div>
                        <span style={{ fontSize: '0.75rem', padding: '3px 8px', borderRadius: '4px', background: 'rgba(59, 130, 246, 0.1)', color: '#3b82f6', border: '1px solid rgba(59, 130, 246, 0.3)' }}>
                          👤 Requires {r.approval_role || 'STORE_MANAGER'} Sign-off
                        </span>
                      </div>

                      {r.suggested_action_summary && (
                        <div style={{ fontWeight: 600, fontSize: '0.92rem', marginBottom: '6px' }}>
                          {r.suggested_action_summary}
                        </div>
                      )}

                      <p style={{ fontSize: '0.86rem', color: 'var(--text-muted)', marginBottom: '8px', lineHeight: 1.4 }}>
                        {r.reason}
                      </p>

                      {r.resolution_notes && (
                        <div style={{ fontSize: '0.78rem', color: 'var(--accent)', marginBottom: '8px' }}>
                          📝 {r.resolution_notes}
                        </div>
                      )}

                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', paddingTop: '8px', borderTop: '1px solid var(--border)', flexWrap: 'wrap', gap: '8px' }}>
                        <div style={{ display: 'flex', gap: '16px', fontSize: '0.8rem' }}>
                          {r.sku && <span>Target SKU: <code>{r.sku}</code></span>}
                          {Number(r.predicted_opportunity_value) > 0 && (
                            <span>Exposure: <strong>₹{Number(r.predicted_opportunity_value).toLocaleString()}</strong></span>
                          )}
                          {Number(r.estimated_benefit_value) > 0 && (
                            <span style={{ color: 'var(--success)' }}>Est. Recovery: <strong>₹{Number(r.estimated_benefit_value).toLocaleString()}</strong></span>
                          )}
                        </div>
                        <div style={{ display: 'flex', gap: '8px' }}>
                          {isPending && hasAnyPerm(['recommendations:approve']) && (
                            <>
                              <button
                                className="btn btn-primary"
                                style={{ padding: '5px 12px', fontSize: '0.78rem' }}
                                onClick={() => handleApproveRec(r.recommendation_id)}
                              >
                                Approve Action
                              </button>
                              <button
                                className="btn"
                                style={{ padding: '5px 10px', fontSize: '0.78rem', background: 'transparent', color: 'var(--text-main)', border: '1px solid var(--border)' }}
                                onClick={() => handleRejectRec(r.recommendation_id)}
                              >
                                Dismiss
                              </button>
                            </>
                          )}
                          {(recStatus === 'APPROVED' || recStatus === 'IN_PROGRESS') && hasAnyPerm(['recommendations:execute', 'recommendations:approve']) && (
                            <button
                              className="btn btn-primary"
                              style={{ padding: '5px 12px', fontSize: '0.78rem' }}
                              onClick={() => handleExecuteRec(r.recommendation_id)}
                            >
                              Mark Executed / Complete
                            </button>
                          )}
                          {recStatus === 'COMPLETED' && hasAnyPerm(['recommendations:verify', 'recommendations:approve']) && (
                            <button
                              className="btn btn-primary"
                              style={{ padding: '5px 12px', fontSize: '0.78rem' }}
                              onClick={() => handleVerifyRec(r)}
                            >
                              Verify Outcome
                            </button>
                          )}
                        </div>
                      </div>
                    </div>
                  );
                  })}
                </div>
              ) : (
                <p style={{ color: 'var(--text-muted)', padding: '16px 0' }}>
                  No recommendations matching filter <strong>{recFilter}</strong>.
                </p>
              );
              })()}
            </div>
          </div>
        )}

        {/* Software Owner / Root Admin Platform Console */}
        {isTabPermitted && activeTab === 'platform' && (
          <RootAdminWorkspace apiBase={API_BASE} />
        )}

        {/* Enterprise Staff RBAC & SaaS Controls Tab */}
        {isTabPermitted && activeTab === 'admin' && (
          <AdminWorkspace
            apiBase={API_BASE}
            organizationId={selectedStore?.organization_id || authUser.organization_id}
            selectedStore={selectedStore}
            onSelectStore={(st) => setSelectedStore(st)}
            onStoresChanged={() => fetchStores(assignedStores)}
            currentUserRole={authUser.role}
            authUser={authUser}
            permissions={permissions}
          />
        )}

        {/* Employee Profile & Security Tab */}
        {isTabPermitted && activeTab === 'profile' && (
          <ProfileSettings
            apiBase={API_BASE}
            authUser={authUser}
            organizationName={organizationName}
            assignedStores={assignedStores}
            permissions={permissions}
            onPasswordChanged={handleLogout}
          />
        )}
      </main>
    </div>
  );
}
