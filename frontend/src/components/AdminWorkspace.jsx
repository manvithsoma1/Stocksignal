import React, { useState, useEffect, useCallback } from 'react';
import {
  Users,
  Shield,
  CreditCard,
  FileText,
  UserPlus,
  RefreshCw,
  CheckCircle2,
  AlertTriangle,
  XCircle,
  Building2,
  Lock,
  Activity,
  Edit2,
  Plus,
  Search,
  Store as StoreIcon,
  ShoppingBag,
  TrendingUp,
  DollarSign,
  Package,
  Layers,
  ArrowRight,
  Clock,
  MapPin,
  ExternalLink,
  Banknote,
  QrCode
} from 'lucide-react';

/**
 * Enterprise Administration, Store Management, RBAC & SaaS Multi-Tenancy Workspace.
 * 
 * Capabilities:
 * - Executive Dashboard: Real-time aggregated KPIs across stores, sales, inventory valuation and live transactions.
 * - Store Management: Store listing, Store creation with quota enforcement, and Store details/status updates.
 * - Staff Directory & RBAC: Roster, user creation, store assignment, role assignment and status management.
 * - SaaS Subscriptions: Plan tiers (STARTER, GROWTH, ENTERPRISE), quotas and validity periods.
 * - Security & Audit Trail: Immutable tamper-evident audit logs.
 */
export default function AdminWorkspace({
  apiBase,
  organizationId,
  selectedStore,
  onSelectStore = () => {},
  onStoresChanged = () => {},
  currentUserRole = 'RETAILER_ADMIN',
  onNavigateTab = () => {}
}) {
  const [activeAdminTab, setActiveAdminTab] = useState('overview'); // overview, stores, users, subscription, audit
  const [loading, setLoading] = useState(false);
  const [statusMessage, setStatusMessage] = useState(null);

  // Data states
  const [overviewData, setOverviewData] = useState(null);
  const [stores, setStores] = useState([]);
  const [users, setUsers] = useState([]);
  const [subscription, setSubscription] = useState(null);
  const [auditLogs, setAuditLogs] = useState([]);

  // Filtering states
  const [userSearch, setUserSearch] = useState('');
  const [userRoleFilter, setUserRoleFilter] = useState('ALL');
  const [storeSearch, setStoreSearch] = useState('');
  const [auditSearch, setAuditSearch] = useState('');

  // Modals
  const [isAddStoreModalOpen, setIsAddStoreModalOpen] = useState(false);
  const [newStoreCode, setNewStoreCode] = useState('');
  const [newStoreName, setNewStoreName] = useState('');
  const [newStoreTimezone, setNewStoreTimezone] = useState('Asia/Kolkata');

  const [editingStore, setEditingStore] = useState(null);
  const [editStoreName, setEditStoreName] = useState('');
  const [editStoreCode, setEditStoreCode] = useState('');
  const [editStoreStatus, setEditStoreStatus] = useState('ACTIVE');
  const [editStoreTimezone, setEditStoreTimezone] = useState('Asia/Kolkata');
  const [editStoreQrDataUrl, setEditStoreQrDataUrl] = useState('');
  const [storeModalError, setStoreModalError] = useState(null);

  const [isAddUserModalOpen, setIsAddUserModalOpen] = useState(false);
  const [newEmail, setNewEmail] = useState('');
  const [newFullName, setNewFullName] = useState('');
  const [newPassword, setNewPassword] = useState('Admin@123');
  const [newRole, setNewRole] = useState('CASHIER');
  const [newUserStoreId, setNewUserStoreId] = useState('');

  const [editingUser, setEditingUser] = useState(null);
  const [editUserEmail, setEditUserEmail] = useState('');
  const [editUserUsername, setEditUserUsername] = useState('');
  const [editUserPassword, setEditUserPassword] = useState('');
  const [editUserRole, setEditUserRole] = useState('CASHIER');
  const [editUserStatus, setEditUserStatus] = useState('ACTIVE');
  const [editUserStoreId, setEditUserStoreId] = useState('');

  const [isEditSubModalOpen, setIsEditSubModalOpen] = useState(false);
  const [editPlan, setEditPlan] = useState('GROWTH');
  const [editMaxStores, setEditMaxStores] = useState(5);
  const [editMaxUsers, setEditMaxUsers] = useState(25);

  // Retailer POS-style Subscription Payment Modal
  const [isPaySubModalOpen, setIsPaySubModalOpen] = useState(false);
  const [subPayMonths, setSubPayMonths] = useState(1);
  const [subPayMethod, setSubPayMethod] = useState('UPI');
  const [subPayAmount, setSubPayAmount] = useState('7999.00');
  const [subPayReference, setSubPayReference] = useState('');
  const [subPaySubmitting, setSubPaySubmitting] = useState(false);

  const canManageCredentials = ['SUPER_ADMIN', 'RETAILER_ADMIN', 'STORE_MANAGER'].includes(currentUserRole);

  // 1. Fetch Organization Overview KPIs
  const loadOverview = useCallback(async () => {
    if (!organizationId) return;
    try {
      const res = await fetch(`${apiBase}/decision-support/organization-overview?organization_id=${organizationId}`);
      if (res.ok) {
        const data = await res.json();
        setOverviewData(data);
      }
    } catch (err) {
      console.warn('Overview load error:', err);
    }
  }, [apiBase, organizationId]);

  // 2. Fetch Stores
  const loadStores = useCallback(async () => {
    if (!organizationId) return;
    try {
      const res = await fetch(`${apiBase}/auth/stores?organization_id=${organizationId}`);
      if (res.ok) {
        const data = await res.json();
        setStores(data.items || []);
      }
    } catch (err) {
      console.warn('Stores load error:', err);
    }
  }, [apiBase, organizationId]);

  // 3. Fetch Users
  const loadUsers = useCallback(async () => {
    if (!organizationId) return;
    try {
      const res = await fetch(`${apiBase}/auth/users?organization_id=${organizationId}`);
      if (res.ok) {
        const data = await res.json();
        setUsers(data.items || []);
      }
    } catch (err) {
      console.warn('Users load error:', err);
    }
  }, [apiBase, organizationId]);

  // 4. Fetch Subscription
  const loadSubscription = useCallback(async () => {
    if (!organizationId) return;
    try {
      const res = await fetch(`${apiBase}/auth/subscription?organization_id=${organizationId}`);
      if (res.ok) {
        const data = await res.json();
        setSubscription(data);
        setEditPlan(data.plan_name);
        setEditMaxStores(data.max_stores);
        setEditMaxUsers(data.max_users);
      }
    } catch (err) {
      console.warn('Subscription load error:', err);
    }
  }, [apiBase, organizationId]);

  // 5. Fetch Audit Logs
  const loadAuditLogs = useCallback(async () => {
    if (!organizationId) return;
    try {
      const res = await fetch(`${apiBase}/auth/audit-logs?organization_id=${organizationId}&limit=100`);
      if (res.ok) {
        const data = await res.json();
        setAuditLogs(data.items || []);
      }
    } catch (err) {
      console.warn('Audit logs load error:', err);
    }
  }, [apiBase, organizationId]);

  const refreshAll = useCallback(async () => {
    setLoading(true);
    await Promise.all([
      loadOverview(),
      loadStores(),
      loadUsers(),
      loadSubscription(),
      loadAuditLogs()
    ]);
    setLoading(false);
  }, [loadOverview, loadStores, loadUsers, loadSubscription, loadAuditLogs]);

  useEffect(() => {
    refreshAll();
  }, [organizationId]);

  // Handle Create Store
  const handleCreateStore = async (e) => {
    e.preventDefault();
    if (!organizationId || !newStoreCode.trim() || !newStoreName.trim()) {
      setStatusMessage({ type: 'error', text: 'Store code and name are required' });
      return;
    }
    try {
      setLoading(true);
      setStatusMessage(null);
      const res = await fetch(`${apiBase}/auth/stores`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          organization_id: organizationId,
          store_code: newStoreCode.trim().toUpperCase(),
          name: newStoreName.trim(),
          timezone: newStoreTimezone.trim() || 'Asia/Kolkata',
        }),
      });

      if (!res.ok) {
        const err = await res.json();
        throw new Error(err.detail || 'Failed to create store');
      }

      const created = await res.json();
      setIsAddStoreModalOpen(false);
      setNewStoreCode('');
      setNewStoreName('');
      setStatusMessage({ type: 'success', text: `✓ Store branch '${created.name}' (${created.store_code}) provisioned successfully!` });
      await loadStores();
      await loadOverview();
      await loadAuditLogs();
    } catch (err) {
      setStatusMessage({ type: 'error', text: `Store creation failed: ${err.message}` });
    } finally {
      setLoading(false);
    }
  };

  // Handle Update Store
  const handleUpdateStore = async (e) => {
    e.preventDefault();
    const targetOrgId = organizationId || editingStore?.organization_id;
    if (!editingStore || !targetOrgId) return;
    try {
      setLoading(true);
      setStatusMessage(null);
      setStoreModalError(null);
      const res = await fetch(`${apiBase}/auth/stores/${editingStore.id}?organization_id=${targetOrgId}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          name: editStoreName.trim(),
          store_code: editStoreCode.trim().toUpperCase(),
          status: editStoreStatus,
          timezone: editStoreTimezone.trim() || 'Asia/Kolkata',
          payment_qr_data_url: editStoreQrDataUrl || '',
        }),
      });

      if (!res.ok) {
        const err = await res.json();
        throw new Error(err.detail || 'Failed to update store');
      }

      const updated = await res.json();
      setEditingStore(null);
      setStatusMessage({ type: 'success', text: `✓ Store '${updated.name}' updated successfully!` });
      await loadStores();
      await loadOverview();
      await loadAuditLogs();
      onStoresChanged();
    } catch (err) {
      setStoreModalError(err.message);
      setStatusMessage({ type: 'error', text: `Store update failed: ${err.message}` });
    } finally {
      setLoading(false);
    }
  };

  // Handle Create User
  const handleCreateUser = async (e) => {
    e.preventDefault();
    if (!organizationId || !newEmail || !newFullName) {
      setStatusMessage({ type: 'error', text: 'Full name and email are required' });
      return;
    }
    try {
      setLoading(true);
      setStatusMessage(null);
      const res = await fetch(`${apiBase}/auth/users`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          organization_id: organizationId,
          store_id: newUserStoreId || (selectedStore ? selectedStore.id : undefined),
          email: newEmail.trim().toLowerCase(),
          full_name: newFullName.trim(),
          password: newPassword,
          role: newRole,
        }),
      });

      if (!res.ok) {
        const err = await res.json();
        throw new Error(err.detail || 'Failed to create user');
      }

      const created = await res.json();
      setIsAddUserModalOpen(false);
      setNewEmail('');
      setNewFullName('');
      setStatusMessage({ type: 'success', text: `✓ Staff user '${created.full_name}' (${created.role}) provisioned successfully!` });
      await loadUsers();
      await loadOverview();
      await loadAuditLogs();
    } catch (err) {
      setStatusMessage({ type: 'error', text: `User creation failed: ${err.message}` });
    } finally {
      setLoading(false);
    }
  };

  // Handle Update User
  const handleUpdateUser = async (e) => {
    e.preventDefault();
    if (!editingUser || !organizationId) return;
    try {
      setLoading(true);
      setStatusMessage(null);
      const payload = {
        email: editUserEmail.trim() || undefined,
        username: editUserUsername.trim() || undefined,
        role: editUserRole,
        status: editUserStatus,
        store_id: editUserStoreId || null,
      };
      if (editUserPassword.trim()) {
        payload.password = editUserPassword.trim();
      }
      const res = await fetch(`${apiBase}/auth/users/${editingUser.id}?organization_id=${organizationId}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });

      if (!res.ok) {
        const err = await res.json();
        throw new Error(err.detail || 'Failed to update user');
      }

      const updated = await res.json();
      setEditingUser(null);
      setStatusMessage({ type: 'success', text: `✓ Staff account '${updated.email}' updated (Role: ${updated.role}, Status: ${updated.status})` });
      await loadUsers();
      await loadAuditLogs();
    } catch (err) {
      setStatusMessage({ type: 'error', text: `User update failed: ${err.message}` });
    } finally {
      setLoading(false);
    }
  };

  // Handle Retailer POS-style Subscription Payment & Extension
  const handlePaySubscription = async (e) => {
    e.preventDefault();
    if (!organizationId) return;
    const monthlyRate = Number(subscription?.monthly_cost_inr ?? 7999);
    const totalPayable = monthlyRate * Number(subPayMonths || 1);
    const paidNum = parseFloat(subPayAmount) || totalPayable;
    if (subPayMethod === 'CASH' && paidNum < totalPayable) {
      setStatusMessage({ type: 'error', text: `Amount tendered (₹${paidNum.toFixed(2)}) is less than payable ₹${totalPayable.toFixed(2)}.` });
      return;
    }
    try {
      setSubPaySubmitting(true);
      setStatusMessage(null);
      const res = await fetch(`${apiBase}/auth/subscription/pay?organization_id=${organizationId}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          months: Number(subPayMonths),
          payment_method: subPayMethod,
          amount_paid: totalPayable,
          reference_number: subPayReference.trim() || null,
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Subscription payment failed');
      setSubscription(data);
      setIsPaySubModalOpen(false);
      setSubPayReference('');
      setStatusMessage({
        type: 'success',
        text: `✓ Subscription extended by ${subPayMonths} month(s)! Valid until ${data.valid_until ? new Date(data.valid_until).toLocaleDateString() : 'Active'}.`,
      });
      await loadAuditLogs();
    } catch (err) {
      setStatusMessage({ type: 'error', text: `Payment failed: ${err.message}` });
    } finally {
      setSubPaySubmitting(false);
    }
  };

  // Handle Update Subscription
  const handleUpdateSubscription = async (e) => {
    e.preventDefault();
    if (!organizationId) return;
    try {
      setLoading(true);
      setStatusMessage(null);
      const res = await fetch(`${apiBase}/auth/subscription?organization_id=${organizationId}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          plan_name: editPlan,
          max_stores: Number(editMaxStores),
          max_users: Number(editMaxUsers),
        }),
      });

      if (!res.ok) {
        const err = await res.json();
        throw new Error(err.detail || 'Failed to update subscription');
      }

      const updated = await res.json();
      setSubscription(updated);
      setIsEditSubModalOpen(false);
      setStatusMessage({ type: 'success', text: `✓ SaaS Subscription updated to ${updated.plan_name} (${updated.max_stores} stores, ${updated.max_users} users allowed)` });
      await loadAuditLogs();
    } catch (err) {
      setStatusMessage({ type: 'error', text: `Subscription update failed: ${err.message}` });
    } finally {
      setLoading(false);
    }
  };

  const getRoleBadge = (role) => {
    switch (role) {
      case 'SUPER_ADMIN':
        return <span style={{ padding: '3px 8px', borderRadius: '12px', fontSize: '0.75rem', fontWeight: 700, background: 'rgba(168, 85, 247, 0.15)', color: '#9333ea', border: '1px solid rgba(168, 85, 247, 0.3)' }}>SUPER ADMIN</span>;
      case 'RETAILER_ADMIN':
        return <span style={{ padding: '3px 8px', borderRadius: '12px', fontSize: '0.75rem', fontWeight: 700, background: 'rgba(59, 130, 246, 0.15)', color: 'var(--accent)', border: '1px solid rgba(59, 130, 246, 0.3)' }}>RETAILER ADMIN</span>;
      case 'STORE_MANAGER':
        return <span style={{ padding: '3px 8px', borderRadius: '12px', fontSize: '0.75rem', fontWeight: 700, background: 'rgba(34, 197, 94, 0.15)', color: 'var(--success)', border: '1px solid rgba(34, 197, 94, 0.3)' }}>STORE MANAGER</span>;
      default:
        return <span style={{ padding: '3px 8px', borderRadius: '12px', fontSize: '0.75rem', fontWeight: 700, background: 'rgba(245, 158, 11, 0.15)', color: '#b45309', border: '1px solid rgba(245, 158, 11, 0.3)' }}>CASHIER</span>;
    }
  };

  const filteredUsers = users.filter(u => {
    const matchesSearch = !userSearch || u.full_name?.toLowerCase().includes(userSearch.toLowerCase()) || u.email?.toLowerCase().includes(userSearch.toLowerCase());
    const matchesRole = userRoleFilter === 'ALL' || u.role === userRoleFilter;
    return matchesSearch && matchesRole;
  });

  const filteredStores = stores.filter(s => {
    return !storeSearch || s.name?.toLowerCase().includes(storeSearch.toLowerCase()) || s.store_code?.toLowerCase().includes(storeSearch.toLowerCase());
  });

  const filteredAuditLogs = auditLogs.filter(l => {
    if (!auditSearch) return true;
    const term = auditSearch.toLowerCase();
    return l.action?.toLowerCase().includes(term) || l.actor_name?.toLowerCase().includes(term) || l.resource?.toLowerCase().includes(term) || l.details?.toLowerCase().includes(term);
  });

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '20px' }}>
      {/* Top Banner & Tab Controls */}
      <div className="card" style={{ padding: '16px 20px', margin: 0 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '12px' }}>
          <div>
            <h2 style={{ fontSize: '1.25rem', fontWeight: 700, margin: 0, display: 'flex', alignItems: 'center', gap: '8px' }}>
              <Shield size={24} color="var(--accent)" />
              Enterprise Administration & SaaS Control Panel
            </h2>
            <p style={{ margin: '4px 0 0 0', fontSize: '0.85rem', color: 'var(--text-muted)' }}>
              Complete Executive Command: Stores, Staff RBAC, Subscription Limits, and Live Financial Telemetry
            </p>
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
            <span style={{ fontSize: '0.8rem', padding: '4px 10px', background: 'var(--bg-secondary)', borderRadius: '6px', border: '1px solid var(--border)', fontWeight: 600 }}>
              Tenant ID: <code style={{ color: 'var(--accent)' }}>{organizationId ? String(organizationId).slice(0, 8) + '...' : 'Global'}</code>
            </span>
            <button
              className="btn"
              onClick={refreshAll}
              disabled={loading}
              title="Refresh Admin Data"
              style={{ padding: '8px 12px', display: 'flex', alignItems: 'center', gap: '6px', fontSize: '0.85rem' }}
            >
              <RefreshCw size={15} className={loading ? 'spin' : ''} />
              <span>Refresh</span>
            </button>
          </div>
        </div>

        {/* Tab Pills */}
        <div style={{ display: 'flex', gap: '8px', marginTop: '16px', overflowX: 'auto', paddingBottom: '4px' }}>
          <button
            onClick={() => setActiveAdminTab('overview')}
            style={{
              padding: '8px 16px',
              borderRadius: '6px',
              fontSize: '0.85rem',
              fontWeight: 600,
              cursor: 'pointer',
              border: '1px solid',
              background: activeAdminTab === 'overview' ? 'var(--accent)' : 'var(--bg-secondary)',
              borderColor: activeAdminTab === 'overview' ? 'var(--accent)' : 'var(--border)',
              color: activeAdminTab === 'overview' ? '#fff' : 'var(--text-muted)',
              display: 'flex',
              alignItems: 'center',
              gap: '6px',
            }}
          >
            <Activity size={16} /> Executive Dashboard
          </button>

          <button
            onClick={() => setActiveAdminTab('stores')}
            style={{
              padding: '8px 16px',
              borderRadius: '6px',
              fontSize: '0.85rem',
              fontWeight: 600,
              cursor: 'pointer',
              border: '1px solid',
              background: activeAdminTab === 'stores' ? 'var(--accent)' : 'var(--bg-secondary)',
              borderColor: activeAdminTab === 'stores' ? 'var(--accent)' : 'var(--border)',
              color: activeAdminTab === 'stores' ? '#fff' : 'var(--text-muted)',
              display: 'flex',
              alignItems: 'center',
              gap: '6px',
            }}
          >
            <StoreIcon size={16} /> Stores & Branches ({stores.length})
          </button>

          <button
            onClick={() => setActiveAdminTab('users')}
            style={{
              padding: '8px 16px',
              borderRadius: '6px',
              fontSize: '0.85rem',
              fontWeight: 600,
              cursor: 'pointer',
              border: '1px solid',
              background: activeAdminTab === 'users' ? 'var(--accent)' : 'var(--bg-secondary)',
              borderColor: activeAdminTab === 'users' ? 'var(--accent)' : 'var(--border)',
              color: activeAdminTab === 'users' ? '#fff' : 'var(--text-muted)',
              display: 'flex',
              alignItems: 'center',
              gap: '6px',
            }}
          >
            <Users size={16} /> Staff Roster & RBAC ({users.length})
          </button>

          <button
            onClick={() => setActiveAdminTab('subscription')}
            style={{
              padding: '8px 16px',
              borderRadius: '6px',
              fontSize: '0.85rem',
              fontWeight: 600,
              cursor: 'pointer',
              border: '1px solid',
              background: activeAdminTab === 'subscription' ? 'var(--accent)' : 'var(--bg-secondary)',
              borderColor: activeAdminTab === 'subscription' ? 'var(--accent)' : 'var(--border)',
              color: activeAdminTab === 'subscription' ? '#fff' : 'var(--text-muted)',
              display: 'flex',
              alignItems: 'center',
              gap: '6px',
            }}
          >
            <CreditCard size={16} /> Subscription & Quotas
          </button>

          <button
            onClick={() => setActiveAdminTab('audit')}
            style={{
              padding: '8px 16px',
              borderRadius: '6px',
              fontSize: '0.85rem',
              fontWeight: 600,
              cursor: 'pointer',
              border: '1px solid',
              background: activeAdminTab === 'audit' ? 'var(--accent)' : 'var(--bg-secondary)',
              borderColor: activeAdminTab === 'audit' ? 'var(--accent)' : 'var(--border)',
              color: activeAdminTab === 'audit' ? '#fff' : 'var(--text-muted)',
              display: 'flex',
              alignItems: 'center',
              gap: '6px',
            }}
          >
            <FileText size={16} /> Audit Trail ({auditLogs.length})
          </button>
        </div>
      </div>

      {/* Status Message Notification */}
      {statusMessage && (
        <div style={{
          padding: '12px 16px',
          borderRadius: '8px',
          display: 'flex',
          alignItems: 'center',
          gap: '8px',
          fontSize: '0.875rem',
          background: statusMessage.type === 'success' ? 'rgba(34, 197, 94, 0.12)' : 'rgba(239, 68, 68, 0.12)',
          color: statusMessage.type === 'success' ? 'var(--success)' : 'var(--danger)',
          border: `1px solid ${statusMessage.type === 'success' ? 'var(--success)' : 'var(--danger)'}`,
        }}>
          {statusMessage.type === 'success' ? <CheckCircle2 size={18} /> : <AlertTriangle size={18} />}
          <span style={{ fontWeight: 500 }}>{statusMessage.text}</span>
          <button
            onClick={() => setStatusMessage(null)}
            style={{ marginLeft: 'auto', background: 'none', border: 'none', cursor: 'pointer', color: 'inherit', fontSize: '1rem' }}
          >
            ✕
          </button>
        </div>
      )}

      {/* -------------------- TAB 1: EXECUTIVE DASHBOARD -------------------- */}
      {activeAdminTab === 'overview' && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '24px' }}>
          {/* Top Macro Stats Grid */}
          <div className="stats-grid">
            <div className="stat-card">
              <div className="stat-label">Total Retail Stores</div>
              <div className="stat-value" style={{ color: 'var(--accent)' }}>
                {overviewData ? overviewData.total_stores : stores.length}
              </div>
              <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)', marginTop: '4px' }}>
                {overviewData ? overviewData.active_stores : stores.filter(s => s.status === 'ACTIVE').length} Active Locations
              </div>
            </div>

            <div className="stat-card">
              <div className="stat-label">Today's Sales Revenue</div>
              <div className="stat-value" style={{ color: 'var(--success)' }}>
                ₹{overviewData ? overviewData.today_sales_amount.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 }) : '0.00'}
              </div>
              <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)', marginTop: '4px' }}>
                {overviewData ? overviewData.today_invoices_count : 0} POS Invoices Today
              </div>
            </div>

            <div className="stat-card">
              <div className="stat-label">Total Inventory Valuation</div>
              <div className="stat-value" style={{ color: 'var(--text-main)' }}>
                ₹{overviewData ? overviewData.total_inventory_valuation.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 }) : '0.00'}
              </div>
              <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)', marginTop: '4px' }}>
                {overviewData ? overviewData.total_sellable_units.toFixed(0) : '0'} Sellable Units on Floor
              </div>
            </div>

            <div className="stat-card">
              <div className="stat-label">Catalog Products & SKUs</div>
              <div className="stat-value" style={{ color: 'var(--accent)' }}>
                {overviewData ? overviewData.total_products : '—'}
              </div>
              <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)', marginTop: '4px' }}>
                {overviewData ? overviewData.total_users : users.length} Active Staff Seats
              </div>
            </div>
          </div>

          {/* Critical Operational Signals */}
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))', gap: '16px' }}>
            <div style={{ padding: '16px 20px', borderRadius: '10px', background: 'rgba(239, 68, 68, 0.08)', border: '1px solid rgba(239, 68, 68, 0.25)' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <span style={{ fontSize: '0.85rem', fontWeight: 600, color: 'var(--danger)' }}>Out-of-Stock SKUs</span>
                <span style={{ fontSize: '1.4rem', fontWeight: 700, color: 'var(--danger)' }}>
                  {overviewData ? overviewData.out_of_stock_count : 0}
                </span>
              </div>
              <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)', marginTop: '6px' }}>
                Immediate replenishment required to prevent stockout losses.
              </div>
            </div>

            <div style={{ padding: '16px 20px', borderRadius: '10px', background: 'rgba(245, 158, 11, 0.08)', border: '1px solid rgba(245, 158, 11, 0.25)' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <span style={{ fontSize: '0.85rem', fontWeight: 600, color: '#b45309' }}>Low Stock SKUs</span>
                <span style={{ fontSize: '1.4rem', fontWeight: 700, color: '#b45309' }}>
                  {overviewData ? overviewData.low_stock_count : 0}
                </span>
              </div>
              <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)', marginTop: '6px' }}>
                Current stock balance is at or below defined store reorder levels.
              </div>
            </div>

            <div style={{ padding: '16px 20px', borderRadius: '10px', background: 'rgba(59, 130, 246, 0.08)', border: '1px solid rgba(59, 130, 246, 0.25)' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <span style={{ fontSize: '0.85rem', fontWeight: 600, color: 'var(--accent)' }}>Expiring Batches at Risk</span>
                <span style={{ fontSize: '1.4rem', fontWeight: 700, color: 'var(--accent)' }}>
                  {overviewData ? overviewData.urgent_perishable_count : 0}
                </span>
              </div>
              <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)', marginTop: '6px' }}>
                ₹{overviewData ? overviewData.urgent_perishable_value.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 }) : '0.00'} estimated risk value.
              </div>
            </div>
          </div>

          {/* Store-wise Performance Matrix */}
          <div className="card" style={{ padding: '20px' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '16px' }}>
              <div>
                <h3 style={{ fontSize: '1.1rem', fontWeight: 700, margin: 0 }}>Store Location Performance Matrix</h3>
                <p style={{ margin: '2px 0 0 0', fontSize: '0.8rem', color: 'var(--text-muted)' }}>
                  Live store-wise inventory valuation, active SKUs, and sales summary from the unified ledger
                </p>
              </div>
              <button
                className="btn btn-primary"
                onClick={() => setActiveAdminTab('stores')}
                style={{ fontSize: '0.85rem', padding: '6px 12px' }}
              >
                Manage Stores
              </button>
            </div>

            <div style={{ overflowX: 'auto' }}>
              <table>
                <thead>
                  <tr>
                    <th>Store Code</th>
                    <th>Store Name</th>
                    <th>Status</th>
                    <th>Active SKUs</th>
                    <th>Sellable Stock</th>
                    <th>Inventory Valuation</th>
                    <th>Total Sales</th>
                    <th>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {overviewData && overviewData.store_performance && overviewData.store_performance.length > 0 ? (
                    overviewData.store_performance.map((s) => (
                      <tr key={s.store_id}>
                        <td><code style={{ fontWeight: 700, color: 'var(--accent)' }}>{s.store_code}</code></td>
                        <td style={{ fontWeight: 600 }}>{s.name}</td>
                        <td>
                          <span style={{
                            fontSize: '0.75rem',
                            fontWeight: 700,
                            padding: '2px 8px',
                            borderRadius: '12px',
                            background: s.status === 'ACTIVE' ? 'rgba(34, 197, 94, 0.15)' : 'rgba(239, 68, 68, 0.15)',
                            color: s.status === 'ACTIVE' ? 'var(--success)' : 'var(--danger)',
                          }}>
                            {s.status}
                          </span>
                        </td>
                        <td>{s.active_skus}</td>
                        <td>{s.sellable_units.toFixed(0)} units</td>
                        <td style={{ fontWeight: 600 }}>₹{s.inventory_valuation.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}</td>
                        <td style={{ fontWeight: 700, color: 'var(--success)' }}>₹{s.total_sales.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}</td>
                        <td>
                          <button
                            className="btn"
                            onClick={() => {
                              const match = stores.find(st => st.id === s.store_id);
                              if (match) onSelectStore(match);
                              onNavigateTab('pos');
                            }}
                            style={{ fontSize: '0.75rem', padding: '4px 10px', background: 'var(--bg-secondary)', color: 'var(--text-main)', border: '1px solid var(--border)' }}
                          >
                            Open POS →
                          </button>
                        </td>
                      </tr>
                    ))
                  ) : (
                    <tr>
                      <td colSpan={8} style={{ padding: '24px', textAlign: 'center', color: 'var(--text-muted)' }}>
                        No stores provisioned yet.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>

          {/* Live Recent Transactions Feed */}
          <div className="card" style={{ padding: '20px' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '16px' }}>
              <div>
                <h3 style={{ fontSize: '1.1rem', fontWeight: 700, margin: 0 }}>Recent POS Sales Feed</h3>
                <p style={{ margin: '2px 0 0 0', fontSize: '0.8rem', color: 'var(--text-muted)' }}>
                  Latest verified sales transactions generated at registers across all branches
                </p>
              </div>
              <button
                className="btn"
                onClick={() => onNavigateTab('pos')}
                style={{ fontSize: '0.85rem', padding: '6px 12px', background: 'var(--bg-secondary)', color: 'var(--text-main)', border: '1px solid var(--border)' }}
              >
                Go to POS Register →
              </button>
            </div>

            <div style={{ overflowX: 'auto' }}>
              <table>
                <thead>
                  <tr>
                    <th>Invoice #</th>
                    <th>Store</th>
                    <th>Customer</th>
                    <th>Cashier</th>
                    <th>Payment Method</th>
                    <th>Amount</th>
                    <th>Status</th>
                    <th>Time</th>
                  </tr>
                </thead>
                <tbody>
                  {overviewData && overviewData.recent_transactions && overviewData.recent_transactions.length > 0 ? (
                    overviewData.recent_transactions.map((tx) => (
                      <tr key={tx.invoice_id}>
                        <td><code style={{ fontWeight: 700, color: 'var(--accent)' }}>{tx.invoice_number}</code></td>
                        <td>{tx.store_name}</td>
                        <td>{tx.customer_name}</td>
                        <td style={{ color: 'var(--text-muted)' }}>{tx.cashier_name}</td>
                        <td>
                          <span style={{ fontSize: '0.75rem', padding: '2px 6px', borderRadius: '4px', background: 'var(--bg-secondary)', fontWeight: 600 }}>
                            {tx.payment_method}
                          </span>
                        </td>
                        <td style={{ fontWeight: 700 }}>₹{tx.total_amount.toFixed(2)}</td>
                        <td>
                          <span style={{ color: 'var(--success)', fontWeight: 600, fontSize: '0.8rem' }}>
                            ✓ {tx.status}
                          </span>
                        </td>
                        <td style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>
                          {tx.sale_datetime ? new Date(tx.sale_datetime).toLocaleTimeString() : '—'}
                        </td>
                      </tr>
                    ))
                  ) : (
                    <tr>
                      <td colSpan={8} style={{ padding: '24px', textAlign: 'center', color: 'var(--text-muted)' }}>
                        No transactions recorded today yet.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {/* -------------------- TAB 2: STORES MANAGEMENT -------------------- */}
      {activeAdminTab === 'stores' && (
        <div className="card" style={{ padding: '20px' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '16px', flexWrap: 'wrap', gap: '12px' }}>
            <div>
              <h3 style={{ fontSize: '1.1rem', fontWeight: 700, margin: 0 }}>Store & Branch Locations</h3>
              <p style={{ margin: '2px 0 0 0', fontSize: '0.8rem', color: 'var(--text-muted)' }}>
                Multi-location store management with quota enforcement ({stores.length} / {subscription ? subscription.max_stores : 5} stores configured)
              </p>
            </div>
            <div style={{ display: 'flex', gap: '10px' }}>
              <div style={{ position: 'relative' }}>
                <Search size={14} style={{ position: 'absolute', left: '10px', top: '10px', color: 'var(--text-muted)' }} />
                <input
                  type="text"
                  placeholder="Search stores..."
                  value={storeSearch}
                  onChange={(e) => setStoreSearch(e.target.value)}
                  style={{
                    padding: '8px 12px 8px 30px',
                    borderRadius: '6px',
                    border: '1px solid var(--border)',
                    fontSize: '0.85rem',
                    background: 'var(--bg-secondary)',
                    color: 'var(--text-main)',
                  }}
                />
              </div>
              <button
                className="btn btn-primary"
                onClick={() => setIsAddStoreModalOpen(true)}
                style={{ display: 'flex', alignItems: 'center', gap: '6px', fontSize: '0.85rem' }}
              >
                <Plus size={16} /> Add Store Branch
              </button>
            </div>
          </div>

          <div style={{ overflowX: 'auto' }}>
            <table>
              <thead>
                <tr>
                  <th>Store Code</th>
                  <th>Store Name</th>
                  <th>Timezone</th>
                  <th>Status</th>
                  <th>Staff Count</th>
                  <th>Created Date</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {filteredStores.length === 0 ? (
                  <tr>
                    <td colSpan={7} style={{ padding: '24px', textAlign: 'center', color: 'var(--text-muted)' }}>
                      No stores found matching your query.
                    </td>
                  </tr>
                ) : (
                  filteredStores.map(s => {
                    const assignedUsers = users.filter(u => u.store_id === s.id);
                    const isSelected = selectedStore && selectedStore.id === s.id;
                    return (
                      <tr key={s.id} style={{ background: isSelected ? 'rgba(59, 130, 246, 0.05)' : 'transparent' }}>
                        <td>
                          <code style={{ fontWeight: 700, color: 'var(--accent)' }}>{s.store_code}</code>
                          {isSelected && (
                            <span style={{ marginLeft: '6px', fontSize: '0.7rem', padding: '1px 6px', background: 'var(--accent)', color: '#fff', borderRadius: '4px', fontWeight: 700 }}>
                              SELECTED
                            </span>
                          )}
                        </td>
                        <td style={{ fontWeight: 600 }}>{s.name}</td>
                        <td style={{ color: 'var(--text-muted)' }}>{s.timezone}</td>
                        <td>
                          <span style={{
                            padding: '3px 8px',
                            borderRadius: '12px',
                            fontSize: '0.75rem',
                            fontWeight: 700,
                            background: s.status === 'ACTIVE' ? 'rgba(34, 197, 94, 0.15)' : 'rgba(239, 68, 68, 0.15)',
                            color: s.status === 'ACTIVE' ? 'var(--success)' : 'var(--danger)',
                          }}>
                            ● {s.status}
                          </span>
                        </td>
                        <td>{assignedUsers.length} Users</td>
                        <td style={{ color: 'var(--text-muted)', fontSize: '0.8rem' }}>
                          {new Date(s.created_at).toLocaleDateString()}
                        </td>
                        <td>
                          <div style={{ display: 'flex', gap: '6px' }}>
                            <button
                              className="btn"
                              onClick={() => {
                                onSelectStore(s);
                                setStatusMessage({ type: 'success', text: `Switched active store context to ${s.name} (${s.store_code})` });
                              }}
                              style={{ fontSize: '0.75rem', padding: '4px 8px', background: isSelected ? 'var(--accent)' : 'var(--bg-secondary)', color: isSelected ? '#fff' : 'var(--text-main)', border: '1px solid var(--border)' }}
                            >
                              {isSelected ? 'Active' : 'Select'}
                            </button>
                            <button
                              className="btn"
                              onClick={() => {
                                setEditingStore(s);
                                setEditStoreName(s.name);
                                setEditStoreCode(s.store_code);
                                setEditStoreStatus(s.status);
                                setEditStoreTimezone(s.timezone || 'Asia/Kolkata');
                                setEditStoreQrDataUrl(s.payment_qr_data_url || '');
                                setStoreModalError(null);
                              }}
                              style={{ fontSize: '0.75rem', padding: '4px 8px', background: 'var(--bg-secondary)', color: 'var(--text-main)', border: '1px solid var(--border)' }}
                            >
                              Edit
                            </button>
                          </div>
                        </td>
                      </tr>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* -------------------- TAB 3: USERS & RBAC -------------------- */}
      {activeAdminTab === 'users' && (
        <div className="card" style={{ padding: '20px' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '16px', flexWrap: 'wrap', gap: '12px' }}>
            <div>
              <h3 style={{ fontSize: '1.1rem', fontWeight: 700, margin: 0 }}>Staff User Directory & RBAC</h3>
              <p style={{ margin: '2px 0 0 0', fontSize: '0.8rem', color: 'var(--text-muted)' }}>
                Multi-tenant isolated staff accounts with role permissions and store assignments ({users.length} / {subscription ? subscription.max_users : 25} seats used)
              </p>
            </div>
            <div style={{ display: 'flex', gap: '10px', flexWrap: 'wrap' }}>
              <div style={{ position: 'relative' }}>
                <Search size={14} style={{ position: 'absolute', left: '10px', top: '10px', color: 'var(--text-muted)' }} />
                <input
                  type="text"
                  placeholder="Search staff name or email..."
                  value={userSearch}
                  onChange={(e) => setUserSearch(e.target.value)}
                  style={{
                    padding: '8px 12px 8px 30px',
                    borderRadius: '6px',
                    border: '1px solid var(--border)',
                    fontSize: '0.85rem',
                    background: 'var(--bg-secondary)',
                    color: 'var(--text-main)',
                  }}
                />
              </div>

              <select
                value={userRoleFilter}
                onChange={(e) => setUserRoleFilter(e.target.value)}
                style={{
                  padding: '8px 12px',
                  borderRadius: '6px',
                  border: '1px solid var(--border)',
                  fontSize: '0.85rem',
                  background: 'var(--bg-secondary)',
                  color: 'var(--text-main)',
                }}
              >
                <option value="ALL">All Roles</option>
                <option value="CASHIER">Cashier</option>
                <option value="STORE_MANAGER">Store Manager</option>
                <option value="RETAILER_ADMIN">Retailer Admin</option>
                <option value="SUPER_ADMIN">Super Admin</option>
              </select>

              <button
                className="btn btn-primary"
                onClick={() => setIsAddUserModalOpen(true)}
                style={{ display: 'flex', alignItems: 'center', gap: '6px', fontSize: '0.85rem' }}
              >
                <UserPlus size={16} /> Provision Staff User
              </button>
            </div>
          </div>

          <div style={{ overflowX: 'auto' }}>
            <table>
              <thead>
                <tr>
                  <th>Staff Member</th>
                  <th>Email</th>
                  <th>Assigned Role</th>
                  <th>Assigned Store</th>
                  <th>Status</th>
                  <th>Created</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {filteredUsers.length === 0 ? (
                  <tr>
                    <td colSpan={7} style={{ padding: '24px', textAlign: 'center', color: 'var(--text-muted)' }}>
                      No staff users found matching criteria.
                    </td>
                  </tr>
                ) : (
                  filteredUsers.map(u => {
                    const userStore = stores.find(s => s.id === u.store_id);
                    return (
                      <tr key={u.id}>
                        <td style={{ fontWeight: 600 }}>{u.full_name}</td>
                        <td style={{ color: 'var(--text-muted)' }}>{u.email}</td>
                        <td>{getRoleBadge(u.role)}</td>
                        <td>
                          {userStore ? (
                            <span style={{ fontSize: '0.85rem', fontWeight: 500 }}>
                              {userStore.name} ({userStore.store_code})
                            </span>
                          ) : (
                            <span style={{ color: 'var(--text-muted)', fontSize: '0.8rem' }}>All Stores / Head Office</span>
                          )}
                        </td>
                        <td>
                          <span style={{
                            display: 'inline-flex',
                            alignItems: 'center',
                            gap: '4px',
                            color: u.status === 'ACTIVE' ? 'var(--success)' : 'var(--danger)',
                            fontSize: '0.8rem',
                            fontWeight: 600,
                          }}>
                            ● {u.status}
                          </span>
                        </td>
                        <td style={{ color: 'var(--text-muted)', fontSize: '0.8rem' }}>
                          {new Date(u.created_at).toLocaleDateString()}
                        </td>
                        <td>
                          {canManageCredentials ? (
                            <button
                              className="btn"
                              onClick={() => {
                                setEditingUser(u);
                                setEditUserEmail(u.email || '');
                                setEditUserUsername(u.username || '');
                                setEditUserPassword('');
                                setEditUserRole(u.role);
                                setEditUserStatus(u.status);
                                setEditUserStoreId(u.store_id || '');
                              }}
                              style={{ fontSize: '0.75rem', padding: '4px 8px', background: 'var(--bg-secondary)', color: 'var(--text-main)', border: '1px solid var(--border)' }}
                            >
                              Edit Credentials
                            </button>
                          ) : (
                            <span style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>Restricted</span>
                          )}
                        </td>
                      </tr>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* -------------------- TAB 4: SUBSCRIPTION & QUOTAS -------------------- */}
      {activeAdminTab === 'subscription' && (
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(320px, 1fr))', gap: '20px' }}>
          <div className="card" style={{ padding: '24px' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: '16px' }}>
              <div>
                <span style={{ fontSize: '0.75rem', fontWeight: 600, color: 'var(--text-muted)', textTransform: 'uppercase' }}>
                  Current SaaS Plan Tier
                </span>
                <h3 style={{ fontSize: '1.75rem', fontWeight: 800, margin: '4px 0 0 0', color: 'var(--accent)' }}>
                  {subscription ? subscription.plan_name : 'GROWTH'}
                </h3>
              </div>
              <span style={{
                padding: '4px 10px',
                borderRadius: '12px',
                fontSize: '0.8rem',
                fontWeight: 700,
                background: 'rgba(34, 197, 94, 0.15)',
                color: 'var(--success)',
              }}>
                {subscription ? subscription.status : 'ACTIVE'}
              </span>
            </div>

            <p style={{ fontSize: '0.85rem', color: 'var(--text-muted)', marginBottom: '24px' }}>
              Enterprise multi-tenant retail SaaS deployment with double-entry inventory ledger, FEFO dynamic pricing, and automated replenishment.
            </p>

            <div style={{ display: 'flex', flexDirection: 'column', gap: '16px', marginBottom: '24px' }}>
              {/* Stores Quota */}
              <div>
                <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.85rem', marginBottom: '4px' }}>
                  <span style={{ fontWeight: 600 }}>Store Branches:</span>
                  <span style={{ fontWeight: 700 }}>{stores.length} / {subscription ? subscription.max_stores : 5} configured</span>
                </div>
                <div style={{ height: '8px', background: 'var(--bg-secondary)', borderRadius: '4px', overflow: 'hidden' }}>
                  <div style={{
                    height: '100%',
                    width: `${Math.min(100, (stores.length / (subscription ? subscription.max_stores : 5)) * 100)}%`,
                    background: 'var(--accent)',
                  }} />
                </div>
              </div>

              {/* Users Quota */}
              <div>
                <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.85rem', marginBottom: '4px' }}>
                  <span style={{ fontWeight: 600 }}>Staff User Seats:</span>
                  <span style={{ fontWeight: 700 }}>{users.length} / {subscription ? subscription.max_users : 25} active seats</span>
                </div>
                <div style={{ height: '8px', background: 'var(--bg-secondary)', borderRadius: '4px', overflow: 'hidden' }}>
                  <div style={{
                    height: '100%',
                    width: `${Math.min(100, (users.length / (subscription ? subscription.max_users : 25)) * 100)}%`,
                    background: 'var(--success)',
                  }} />
                </div>
              </div>

              <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.85rem', borderBottom: '1px solid var(--border)', paddingBottom: '8px' }}>
                <span style={{ color: 'var(--text-muted)' }}>Monthly Subscription Cost:</span>
                <span style={{ fontWeight: 800, color: 'var(--accent)', fontSize: '1rem' }}>
                  ₹{Number(subscription?.monthly_cost_inr ?? 7999).toLocaleString()} / month
                </span>
              </div>

              <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.85rem', borderBottom: '1px solid var(--border)', paddingBottom: '8px' }}>
                <span style={{ color: 'var(--text-muted)' }}>Subscription Start Date:</span>
                <span style={{ fontWeight: 700 }}>
                  {(subscription?.started_at || subscription?.created_at)
                    ? new Date(subscription.started_at || subscription.created_at).toLocaleDateString()
                    : '—'}
                </span>
              </div>

              <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.85rem', borderBottom: '1px solid var(--border)', paddingBottom: '8px' }}>
                <span style={{ color: 'var(--text-muted)' }}>Subscription End Date:</span>
                <span style={{ fontWeight: 700 }}>
                  {subscription && subscription.valid_until ? new Date(subscription.valid_until).toLocaleDateString() : 'Annual Continuous'}
                </span>
              </div>

              {subscription?.cost_update_note && (
                <div style={{
                  padding: '10px 12px',
                  borderRadius: '8px',
                  background: 'rgba(245, 158, 11, 0.12)',
                  border: '1px solid rgba(245, 158, 11, 0.4)',
                  fontSize: '0.8rem',
                  color: '#f59e0b',
                }}>
                  <strong>Cost Update from Root Admin:</strong> {subscription.cost_update_note}
                  {subscription.cost_updated_at && (
                    <span style={{ display: 'block', fontSize: '0.72rem', opacity: 0.85, marginTop: '2px' }}>
                      Updated on {new Date(subscription.cost_updated_at).toLocaleString()}
                    </span>
                  )}
                </div>
              )}

              <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.85rem', borderBottom: '1px solid var(--border)', paddingBottom: '8px' }}>
                <span style={{ color: 'var(--text-muted)' }}>Audit Log Retention:</span>
                <span style={{ fontWeight: 700 }}>Immutable Double-Entry</span>
              </div>
            </div>

            <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
              {(currentUserRole === 'RETAILER_ADMIN' || currentUserRole === 'SUPER_ADMIN') && (
                <button
                  className="btn btn-primary"
                  onClick={() => {
                    const rate = Number(subscription?.monthly_cost_inr ?? 7999);
                    setSubPayMonths(1);
                    setSubPayMethod('UPI');
                    setSubPayAmount(rate.toFixed(2));
                    setSubPayReference('');
                    setIsPaySubModalOpen(true);
                  }}
                  style={{ width: '100%', display: 'flex', alignItems: 'center', justifyContent: 'center', gap: '8px', padding: '12px' }}
                >
                  <CreditCard size={16} /> Pay / Extend Subscription
                </button>
              )}

              {currentUserRole === 'SUPER_ADMIN' ? (
                <button
                  className="btn btn-secondary"
                  onClick={() => setIsEditSubModalOpen(true)}
                  style={{ width: '100%', display: 'flex', alignItems: 'center', justifyContent: 'center', gap: '8px' }}
                >
                  <Edit2 size={16} /> Modify Plan &amp; Resource Quotas
                </button>
              ) : (
                <div style={{ padding: '10px 12px', borderRadius: '6px', background: 'var(--bg-secondary)', border: '1px solid var(--border)', fontSize: '0.8rem', color: 'var(--text-muted)', textAlign: 'center' }}>
                  Plan tier &amp; pricing are managed by StockSignal Platform Owner (Root Admin).
                </div>
              )}
            </div>
          </div>

          <div className="card" style={{ padding: '24px' }}>
            <h4 style={{ fontSize: '1rem', fontWeight: 700, margin: '0 0 16px 0' }}>SaaS Enterprise Tier Specs</h4>
            <div style={{ display: 'flex', flexDirection: 'column', gap: '12px', fontSize: '0.85rem' }}>
              <div style={{ padding: '14px', background: 'var(--bg-secondary)', borderRadius: '8px', border: '1px solid var(--border)' }}>
                <div style={{ fontWeight: 700, color: 'var(--text-main)', fontSize: '0.95rem' }}>Starter Tier</div>
                <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)', marginTop: '2px' }}>Up to 2 Stores · 5 Cashier Seats · Basic POS Register · Manual Reorder</div>
              </div>

              <div style={{ padding: '14px', background: 'rgba(59, 130, 246, 0.08)', borderRadius: '8px', border: '1px solid var(--accent)' }}>
                <div style={{ fontWeight: 700, color: 'var(--accent)', fontSize: '0.95rem' }}>Growth Tier (Active Demo Tier)</div>
                <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)', marginTop: '2px' }}>Up to 10 Stores · 50 User Seats · AI Demand Forecasting · Automated FEFO Allocations</div>
              </div>

              <div style={{ padding: '14px', background: 'var(--bg-secondary)', borderRadius: '8px', border: '1px solid var(--border)' }}>
                <div style={{ fontWeight: 700, color: '#9333ea', fontSize: '0.95rem' }}>Enterprise Tier</div>
                <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)', marginTop: '2px' }}>Unlimited Stores · Dedicated Warehouse Topology · Fine-Tuned Local Neural Models · Multi-Tenant White-Label</div>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* -------------------- TAB 5: AUDIT LOGS -------------------- */}
      {activeAdminTab === 'audit' && (
        <div className="card" style={{ padding: '20px' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '16px', flexWrap: 'wrap', gap: '12px' }}>
            <div>
              <h3 style={{ fontSize: '1.1rem', fontWeight: 700, margin: 0 }}>Security & Platform Audit Trail</h3>
              <p style={{ margin: '2px 0 0 0', fontSize: '0.8rem', color: 'var(--text-muted)' }}>
                Tamper-evident logs of logins, user provisioning, store creations, role changes and configuration events
              </p>
            </div>
            <div style={{ display: 'flex', gap: '10px' }}>
              <div style={{ position: 'relative' }}>
                <Search size={14} style={{ position: 'absolute', left: '10px', top: '10px', color: 'var(--text-muted)' }} />
                <input
                  type="text"
                  placeholder="Filter audit events..."
                  value={auditSearch}
                  onChange={(e) => setAuditSearch(e.target.value)}
                  style={{
                    padding: '8px 12px 8px 30px',
                    borderRadius: '6px',
                    border: '1px solid var(--border)',
                    fontSize: '0.85rem',
                    background: 'var(--bg-secondary)',
                    color: 'var(--text-main)',
                  }}
                />
              </div>
              <button
                className="btn"
                onClick={loadAuditLogs}
                style={{ fontSize: '0.85rem', padding: '8px 12px', background: 'var(--bg-secondary)', color: 'var(--text-main)', border: '1px solid var(--border)' }}
              >
                Refresh
              </button>
            </div>
          </div>

          <div style={{ overflowX: 'auto' }}>
            <table>
              <thead>
                <tr>
                  <th>Timestamp</th>
                  <th>Actor Name</th>
                  <th>Action</th>
                  <th>Target Resource</th>
                  <th>Event Details</th>
                  <th>Origin IP</th>
                </tr>
              </thead>
              <tbody>
                {filteredAuditLogs.length === 0 ? (
                  <tr>
                    <td colSpan={6} style={{ padding: '24px', textAlign: 'center', color: 'var(--text-muted)' }}>
                      No audit events matching criteria.
                    </td>
                  </tr>
                ) : (
                  filteredAuditLogs.map(l => (
                    <tr key={l.id}>
                      <td style={{ whiteSpace: 'nowrap', color: 'var(--text-muted)', fontSize: '0.8rem' }}>
                        {new Date(l.created_at).toLocaleString()}
                      </td>
                      <td style={{ fontWeight: 600 }}>{l.actor_name}</td>
                      <td>
                        <code style={{ padding: '2px 6px', borderRadius: '4px', background: 'var(--bg-secondary)', color: 'var(--accent)', fontSize: '0.75rem', fontWeight: 700 }}>
                          {l.action}
                        </code>
                      </td>
                      <td style={{ color: 'var(--text-muted)' }}>{l.resource}</td>
                      <td style={{ color: 'var(--text-main)', maxWidth: '320px', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                        {l.details || '—'}
                      </td>
                      <td style={{ color: 'var(--text-muted)', fontSize: '0.75rem' }}>{l.ip_address || '127.0.0.1'}</td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* -------------------- MODAL: ADD STORE -------------------- */}
      {isAddStoreModalOpen && (
        <div style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.6)', backdropFilter: 'blur(3px)', display: 'flex', alignItems: 'center', justifyContent: 'center', zIndex: 1000, padding: '20px' }}>
          <div className="card" style={{ maxWidth: '440px', width: '100%', padding: '24px' }}>
            <h3 style={{ fontSize: '1.2rem', fontWeight: 700, margin: '0 0 16px 0', display: 'flex', alignItems: 'center', gap: '8px' }}>
              <StoreIcon size={20} color="var(--accent)" />
              Add Retail Store Branch
            </h3>
            <form onSubmit={handleCreateStore} style={{ display: 'flex', flexDirection: 'column', gap: '14px' }}>
              <div>
                <label style={{ display: 'block', fontSize: '0.8rem', fontWeight: 600, marginBottom: '6px' }}>Store Code</label>
                <input
                  type="text"
                  required
                  value={newStoreCode}
                  onChange={(e) => setNewStoreCode(e.target.value)}
                  placeholder="e.g. STR-KOR-02"
                  style={{ width: '100%', padding: '8px 12px', borderRadius: '6px', border: '1px solid var(--border)', background: 'var(--bg-secondary)', color: 'var(--text-main)', fontSize: '0.85rem' }}
                />
              </div>

              <div>
                <label style={{ display: 'block', fontSize: '0.8rem', fontWeight: 600, marginBottom: '6px' }}>Store Name</label>
                <input
                  type="text"
                  required
                  value={newStoreName}
                  onChange={(e) => setNewStoreName(e.target.value)}
                  placeholder="e.g. Koramangala Hypermarket"
                  style={{ width: '100%', padding: '8px 12px', borderRadius: '6px', border: '1px solid var(--border)', background: 'var(--bg-secondary)', color: 'var(--text-main)', fontSize: '0.85rem' }}
                />
              </div>

              <div>
                <label style={{ display: 'block', fontSize: '0.8rem', fontWeight: 600, marginBottom: '6px' }}>Timezone</label>
                <select
                  value={newStoreTimezone}
                  onChange={(e) => setNewStoreTimezone(e.target.value)}
                  style={{ width: '100%', padding: '8px 12px', borderRadius: '6px', border: '1px solid var(--border)', background: 'var(--bg-secondary)', color: 'var(--text-main)', fontSize: '0.85rem' }}
                >
                  <option value="Asia/Kolkata">Asia/Kolkata (IST)</option>
                  <option value="UTC">UTC</option>
                  <option value="America/New_York">America/New_York (EST)</option>
                </select>
              </div>

              <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '10px', marginTop: '20px' }}>
                <button type="button" className="btn" onClick={() => setIsAddStoreModalOpen(false)}>Cancel</button>
                <button type="submit" className="btn btn-primary" disabled={loading}>Create Store</button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* -------------------- MODAL: EDIT STORE -------------------- */}
      {editingStore && (
        <div style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.6)', backdropFilter: 'blur(3px)', display: 'flex', alignItems: 'center', justifyContent: 'center', zIndex: 1000, padding: '20px' }}>
          <div className="card" style={{ maxWidth: '480px', width: '100%', padding: '24px', maxHeight: '90vh', overflowY: 'auto' }}>
            <h3 style={{ fontSize: '1.2rem', fontWeight: 700, margin: '0 0 16px 0', display: 'flex', alignItems: 'center', gap: '8px' }}>
              <Edit2 size={20} color="var(--accent)" />
              Edit Store Branch: {editingStore.store_code}
            </h3>
            {storeModalError && (
              <div style={{ padding: '10px 12px', borderRadius: '6px', background: 'rgba(220, 38, 38, 0.12)', border: '1px solid rgba(220, 38, 38, 0.35)', color: '#ef4444', fontSize: '0.82rem', marginBottom: '12px' }}>
                {storeModalError}
              </div>
            )}
            <form onSubmit={handleUpdateStore} style={{ display: 'flex', flexDirection: 'column', gap: '14px' }}>
              <div>
                <label style={{ display: 'block', fontSize: '0.8rem', fontWeight: 600, marginBottom: '6px' }}>Store Code</label>
                <input
                  type="text"
                  required
                  value={editStoreCode}
                  onChange={(e) => setEditStoreCode(e.target.value)}
                  style={{ width: '100%', padding: '8px 12px', borderRadius: '6px', border: '1px solid var(--border)', background: 'var(--bg-secondary)', color: 'var(--text-main)', fontSize: '0.85rem' }}
                />
              </div>

              <div>
                <label style={{ display: 'block', fontSize: '0.8rem', fontWeight: 600, marginBottom: '6px' }}>Store Name</label>
                <input
                  type="text"
                  required
                  value={editStoreName}
                  onChange={(e) => setEditStoreName(e.target.value)}
                  style={{ width: '100%', padding: '8px 12px', borderRadius: '6px', border: '1px solid var(--border)', background: 'var(--bg-secondary)', color: 'var(--text-main)', fontSize: '0.85rem' }}
                />
              </div>

              <div>
                <label style={{ display: 'block', fontSize: '0.8rem', fontWeight: 600, marginBottom: '6px' }}>Timezone</label>
                <input
                  type="text"
                  value={editStoreTimezone}
                  onChange={(e) => setEditStoreTimezone(e.target.value)}
                  placeholder="Asia/Kolkata"
                  style={{ width: '100%', padding: '8px 12px', borderRadius: '6px', border: '1px solid var(--border)', background: 'var(--bg-secondary)', color: 'var(--text-main)', fontSize: '0.85rem' }}
                />
              </div>

              <div>
                <label style={{ display: 'block', fontSize: '0.8rem', fontWeight: 600, marginBottom: '6px' }}>Operating Status</label>
                <select
                  value={editStoreStatus}
                  onChange={(e) => setEditStoreStatus(e.target.value)}
                  style={{ width: '100%', padding: '8px 12px', borderRadius: '6px', border: '1px solid var(--border)', background: 'var(--bg-secondary)', color: 'var(--text-main)', fontSize: '0.85rem' }}
                >
                  <option value="ACTIVE">ACTIVE (Open for POS Billing & Receiving)</option>
                  <option value="INACTIVE">INACTIVE (Temporarily Closed)</option>
                </select>
              </div>

              <div>
                <label style={{ display: 'block', fontSize: '0.8rem', fontWeight: 600, marginBottom: '6px' }}>
                  Custom Store UPI Payment QR (Displayed at POS Checkout)
                </label>
                <input
                  type="file"
                  accept="image/*"
                  onChange={(e) => {
                    const file = e.target.files?.[0];
                    if (!file) return;
                    if (file.size > 1500000) {
                      setStoreModalError('QR image must be under 1.5 MB.');
                      return;
                    }
                    const reader = new FileReader();
                    reader.onload = () => {
                      setStoreModalError(null);
                      setEditStoreQrDataUrl(String(reader.result || ''));
                    };
                    reader.readAsDataURL(file);
                  }}
                  style={{ width: '100%', fontSize: '0.8rem' }}
                />
                {editStoreQrDataUrl && (
                  <div style={{ marginTop: '10px', display: 'flex', alignItems: 'center', gap: '12px', padding: '10px', background: 'var(--bg-secondary)', borderRadius: '8px', border: '1px solid var(--border)' }}>
                    <img src={editStoreQrDataUrl} alt="Store UPI QR" style={{ width: '84px', height: '84px', objectFit: 'contain', background: '#fff', borderRadius: '6px', padding: '4px' }} />
                    <button
                      type="button"
                      className="btn"
                      onClick={() => setEditStoreQrDataUrl('')}
                      style={{ fontSize: '0.75rem', padding: '4px 10px', color: '#ef4444' }}
                    >
                      Remove QR
                    </button>
                  </div>
                )}
              </div>

              <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '10px', marginTop: '20px' }}>
                <button type="button" className="btn" onClick={() => setEditingStore(null)}>Cancel</button>
                <button type="submit" className="btn btn-primary" disabled={loading}>{loading ? 'Saving...' : 'Save Changes'}</button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* -------------------- MODAL: PROVISION STAFF USER -------------------- */}
      {isAddUserModalOpen && (
        <div style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.6)', backdropFilter: 'blur(3px)', display: 'flex', alignItems: 'center', justifyContent: 'center', zIndex: 1000, padding: '20px' }}>
          <div className="card" style={{ maxWidth: '460px', width: '100%', padding: '24px' }}>
            <h3 style={{ fontSize: '1.2rem', fontWeight: 700, margin: '0 0 16px 0', display: 'flex', alignItems: 'center', gap: '8px' }}>
              <UserPlus size={20} color="var(--accent)" />
              Provision Staff User
            </h3>
            <form onSubmit={handleCreateUser} style={{ display: 'flex', flexDirection: 'column', gap: '14px' }}>
              <div>
                <label style={{ display: 'block', fontSize: '0.8rem', fontWeight: 600, marginBottom: '6px' }}>Full Name</label>
                <input
                  type="text"
                  required
                  value={newFullName}
                  onChange={(e) => setNewFullName(e.target.value)}
                  placeholder="e.g. Anand Cashier"
                  style={{ width: '100%', padding: '8px 12px', borderRadius: '6px', border: '1px solid var(--border)', background: 'var(--bg-secondary)', color: 'var(--text-main)', fontSize: '0.85rem' }}
                />
              </div>

              <div>
                <label style={{ display: 'block', fontSize: '0.8rem', fontWeight: 600, marginBottom: '6px' }}>Email Address</label>
                <input
                  type="email"
                  required
                  value={newEmail}
                  onChange={(e) => setNewEmail(e.target.value)}
                  placeholder="e.g. anand@retailmaster.com"
                  style={{ width: '100%', padding: '8px 12px', borderRadius: '6px', border: '1px solid var(--border)', background: 'var(--bg-secondary)', color: 'var(--text-main)', fontSize: '0.85rem' }}
                />
              </div>

              <div>
                <label style={{ display: 'block', fontSize: '0.8rem', fontWeight: 600, marginBottom: '6px' }}>Temporary Password</label>
                <input
                  type="password"
                  required
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                  style={{ width: '100%', padding: '8px 12px', borderRadius: '6px', border: '1px solid var(--border)', background: 'var(--bg-secondary)', color: 'var(--text-main)', fontSize: '0.85rem' }}
                />
              </div>

              <div>
                <label style={{ display: 'block', fontSize: '0.8rem', fontWeight: 600, marginBottom: '6px' }}>Role Permission</label>
                <select
                  value={newRole}
                  onChange={(e) => setNewRole(e.target.value)}
                  style={{ width: '100%', padding: '8px 12px', borderRadius: '6px', border: '1px solid var(--border)', background: 'var(--bg-secondary)', color: 'var(--text-main)', fontSize: '0.85rem' }}
                >
                  <option value="CASHIER">CASHIER (POS Checkout, Scans & Receipts)</option>
                  <option value="STORE_MANAGER">STORE MANAGER (Floor Audits, GRN, Markdowns)</option>
                  <option value="RETAILER_ADMIN">RETAILER ADMIN (Full Operations & Staff Roster)</option>
                  <option value="SUPER_ADMIN">SUPER ADMIN (Global SaaS Platform)</option>
                </select>
              </div>

              <div>
                <label style={{ display: 'block', fontSize: '0.8rem', fontWeight: 600, marginBottom: '6px' }}>Assigned Store Location</label>
                <select
                  value={newUserStoreId}
                  onChange={(e) => setNewUserStoreId(e.target.value)}
                  style={{ width: '100%', padding: '8px 12px', borderRadius: '6px', border: '1px solid var(--border)', background: 'var(--bg-secondary)', color: 'var(--text-main)', fontSize: '0.85rem' }}
                >
                  <option value="">All Stores / Head Office</option>
                  {stores.map(st => (
                    <option key={st.id} value={st.id}>{st.name} ({st.store_code})</option>
                  ))}
                </select>
              </div>

              <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '10px', marginTop: '20px' }}>
                <button type="button" className="btn" onClick={() => setIsAddUserModalOpen(false)}>Cancel</button>
                <button type="submit" className="btn btn-primary" disabled={loading}>Create User</button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* -------------------- MODAL: EDIT STAFF CREDENTIALS & ACCESS -------------------- */}
      {editingUser && (
        <div style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.6)', backdropFilter: 'blur(3px)', display: 'flex', alignItems: 'center', justifyContent: 'center', zIndex: 1000, padding: '20px', overflowY: 'auto' }}>
          <div className="card" style={{ maxWidth: '460px', width: '100%', padding: '24px' }}>
            <h3 style={{ fontSize: '1.2rem', fontWeight: 700, margin: '0 0 16px 0', display: 'flex', alignItems: 'center', gap: '8px' }}>
              <Edit2 size={20} color="var(--accent)" />
              Edit Credentials: {editingUser.full_name}
            </h3>
            <form onSubmit={handleUpdateUser} style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
              <div>
                <label style={{ display: 'block', fontSize: '0.8rem', fontWeight: 600, marginBottom: '4px' }}>Login Email</label>
                <input
                  type="email"
                  required
                  value={editUserEmail}
                  onChange={(e) => setEditUserEmail(e.target.value)}
                  style={{ width: '100%', padding: '8px 12px', borderRadius: '6px', border: '1px solid var(--border)', background: 'var(--bg-secondary)', color: 'var(--text-main)', fontSize: '0.85rem' }}
                />
              </div>

              <div>
                <label style={{ display: 'block', fontSize: '0.8rem', fontWeight: 600, marginBottom: '4px' }}>Username (Optional)</label>
                <input
                  type="text"
                  placeholder="e.g. cashier_01"
                  value={editUserUsername}
                  onChange={(e) => setEditUserUsername(e.target.value)}
                  style={{ width: '100%', padding: '8px 12px', borderRadius: '6px', border: '1px solid var(--border)', background: 'var(--bg-secondary)', color: 'var(--text-main)', fontSize: '0.85rem' }}
                />
              </div>

              <div>
                <label style={{ display: 'block', fontSize: '0.8rem', fontWeight: 600, marginBottom: '4px' }}>New Password (Leave blank to keep unchanged)</label>
                <input
                  type="password"
                  minLength={6}
                  placeholder="Min 6 characters to reset password"
                  value={editUserPassword}
                  onChange={(e) => setEditUserPassword(e.target.value)}
                  style={{ width: '100%', padding: '8px 12px', borderRadius: '6px', border: '1px solid var(--border)', background: 'var(--bg-secondary)', color: 'var(--text-main)', fontSize: '0.85rem' }}
                />
              </div>

              <div>
                <label style={{ display: 'block', fontSize: '0.8rem', fontWeight: 600, marginBottom: '4px' }}>Role Permission</label>
                <select
                  value={editUserRole}
                  onChange={(e) => setEditUserRole(e.target.value)}
                  style={{ width: '100%', padding: '8px 12px', borderRadius: '6px', border: '1px solid var(--border)', background: 'var(--bg-secondary)', color: 'var(--text-main)', fontSize: '0.85rem' }}
                >
                  <option value="CASHIER">CASHIER</option>
                  <option value="INVENTORY_EXECUTIVE">INVENTORY EXECUTIVE</option>
                  <option value="PROCUREMENT_EXECUTIVE">PROCUREMENT EXECUTIVE</option>
                  <option value="SUPERVISOR">SUPERVISOR</option>
                  {currentUserRole !== 'STORE_MANAGER' && <option value="STORE_MANAGER">STORE MANAGER</option>}
                  {currentUserRole !== 'STORE_MANAGER' && <option value="RETAILER_ADMIN">RETAILER ADMIN</option>}
                  {currentUserRole === 'SUPER_ADMIN' && <option value="SUPER_ADMIN">SUPER ADMIN</option>}
                </select>
              </div>

              <div>
                <label style={{ display: 'block', fontSize: '0.8rem', fontWeight: 600, marginBottom: '6px' }}>Account Status</label>
                <select
                  value={editUserStatus}
                  onChange={(e) => setEditUserStatus(e.target.value)}
                  style={{ width: '100%', padding: '8px 12px', borderRadius: '6px', border: '1px solid var(--border)', background: 'var(--bg-secondary)', color: 'var(--text-main)', fontSize: '0.85rem' }}
                >
                  <option value="ACTIVE">ACTIVE (Authorized to login)</option>
                  <option value="INACTIVE">INACTIVE (Revoked access)</option>
                </select>
              </div>

              <div>
                <label style={{ display: 'block', fontSize: '0.8rem', fontWeight: 600, marginBottom: '6px' }}>Assigned Store Location</label>
                <select
                  value={editUserStoreId}
                  onChange={(e) => setEditUserStoreId(e.target.value)}
                  style={{ width: '100%', padding: '8px 12px', borderRadius: '6px', border: '1px solid var(--border)', background: 'var(--bg-secondary)', color: 'var(--text-main)', fontSize: '0.85rem' }}
                >
                  <option value="">All Stores / Head Office</option>
                  {stores.map(st => (
                    <option key={st.id} value={st.id}>{st.name} ({st.store_code})</option>
                  ))}
                </select>
              </div>

              <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '10px', marginTop: '20px' }}>
                <button type="button" className="btn" onClick={() => setEditingUser(null)}>Cancel</button>
                <button type="submit" className="btn btn-primary" disabled={loading}>Save User</button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* -------------------- MODAL: MODIFY PLAN -------------------- */}
      {isEditSubModalOpen && (
        <div style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.6)', backdropFilter: 'blur(3px)', display: 'flex', alignItems: 'center', justifyContent: 'center', zIndex: 1000, padding: '20px' }}>
          <div className="card" style={{ maxWidth: '440px', width: '100%', padding: '24px' }}>
            <h3 style={{ fontSize: '1.2rem', fontWeight: 700, margin: '0 0 16px 0', display: 'flex', alignItems: 'center', gap: '8px' }}>
              <CreditCard size={20} color="var(--accent)" />
              Configure SaaS Subscription
            </h3>
            <form onSubmit={handleUpdateSubscription} style={{ display: 'flex', flexDirection: 'column', gap: '14px' }}>
              <div>
                <label style={{ display: 'block', fontSize: '0.8rem', fontWeight: 600, marginBottom: '6px' }}>Plan Tier</label>
                <select
                  value={editPlan}
                  onChange={(e) => setEditPlan(e.target.value)}
                  style={{ width: '100%', padding: '8px 12px', borderRadius: '6px', border: '1px solid var(--border)', background: 'var(--bg-secondary)', color: 'var(--text-main)', fontSize: '0.85rem' }}
                >
                  <option value="STARTER">STARTER</option>
                  <option value="GROWTH">GROWTH</option>
                  <option value="ENTERPRISE">ENTERPRISE</option>
                </select>
              </div>

              <div>
                <label style={{ display: 'block', fontSize: '0.8rem', fontWeight: 600, marginBottom: '6px' }}>Max Store Branches</label>
                <input
                  type="number"
                  min="1"
                  max="100"
                  required
                  value={editMaxStores}
                  onChange={(e) => setEditMaxStores(e.target.value)}
                  style={{ width: '100%', padding: '8px 12px', borderRadius: '6px', border: '1px solid var(--border)', background: 'var(--bg-secondary)', color: 'var(--text-main)', fontSize: '0.85rem' }}
                />
              </div>

              <div>
                <label style={{ display: 'block', fontSize: '0.8rem', fontWeight: 600, marginBottom: '6px' }}>Max Staff User Seats</label>
                <input
                  type="number"
                  min="1"
                  max="500"
                  required
                  value={editMaxUsers}
                  onChange={(e) => setEditMaxUsers(e.target.value)}
                  style={{ width: '100%', padding: '8px 12px', borderRadius: '6px', border: '1px solid var(--border)', background: 'var(--bg-secondary)', color: 'var(--text-main)', fontSize: '0.85rem' }}
                />
              </div>

              <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '10px', marginTop: '20px' }}>
                <button type="button" className="btn" onClick={() => setIsEditSubModalOpen(false)}>Cancel</button>
                <button type="submit" className="btn btn-primary" disabled={loading}>Save Plan Changes</button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* -------------------- MODAL: POS-STYLE SUBSCRIPTION PAYMENT -------------------- */}
      {isPaySubModalOpen && (() => {
        const monthlyRate = Number(subscription?.monthly_cost_inr ?? 7999);
        const payableTotal = monthlyRate * Number(subPayMonths || 1);
        const currentEnd = subscription?.valid_until ? new Date(subscription.valid_until) : new Date();
        const baseDate = currentEnd > new Date() ? currentEnd : new Date();
        const nextEnd = new Date(baseDate.getTime() + (subPayMonths === 12 ? 365 : subPayMonths * 30) * 86400000);
        return (
          <div style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.65)', backdropFilter: 'blur(3px)', display: 'flex', alignItems: 'center', justifyContent: 'center', zIndex: 1000, padding: '20px', overflowY: 'auto' }}>
            <div className="card" style={{ maxWidth: '480px', width: '100%', padding: '24px' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '14px' }}>
                <h3 style={{ fontSize: '1.15rem', fontWeight: 700, margin: 0, display: 'flex', alignItems: 'center', gap: '8px' }}>
                  <CreditCard size={20} color="var(--accent)" />
                  Subscription Checkout ({subscription?.plan_name || 'GROWTH'})
                </h3>
                <button type="button" className="btn" onClick={() => setIsPaySubModalOpen(false)} style={{ padding: '4px 8px' }}>✕</button>
              </div>

              <form onSubmit={handlePaySubscription}>
                {/* Summary Box (POS-style) */}
                <div style={{ padding: '14px', background: 'var(--bg-secondary)', borderRadius: '8px', border: '1px solid var(--border)', marginBottom: '16px' }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.82rem', color: 'var(--text-muted)', marginBottom: '6px' }}>
                    <span>Monthly Rate:</span>
                    <span>₹{monthlyRate.toLocaleString()} / month</span>
                  </div>
                  <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.82rem', color: 'var(--text-muted)', marginBottom: '6px' }}>
                    <span>New Valid Until:</span>
                    <span style={{ fontWeight: 600, color: 'var(--text-main)' }}>{nextEnd.toLocaleDateString()}</span>
                  </div>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', borderTop: '1px solid var(--border)', paddingTop: '8px', marginTop: '6px' }}>
                    <span style={{ fontWeight: 700 }}>Grand Total Payable:</span>
                    <span style={{ fontSize: '1.35rem', fontWeight: 800, color: 'var(--accent)' }}>₹{payableTotal.toLocaleString()}</span>
                  </div>
                </div>

                {/* Extension Duration Selector */}
                <div style={{ marginBottom: '14px' }}>
                  <label style={{ display: 'block', fontSize: '0.82rem', fontWeight: 600, marginBottom: '6px' }}>Extension Period</label>
                  <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: '8px' }}>
                    {[1, 3, 6, 12].map((m) => (
                      <button
                        key={m}
                        type="button"
                        className={`btn ${subPayMonths === m ? 'btn-primary' : 'btn-secondary'}`}
                        style={{ fontSize: '0.78rem', padding: '8px 6px' }}
                        onClick={() => {
                          setSubPayMonths(m);
                          setSubPayAmount((monthlyRate * m).toFixed(2));
                        }}
                      >
                        {m === 12 ? '1 Year' : `${m} Mo`}
                      </button>
                    ))}
                  </div>
                </div>

                {/* 3-Column POS Tender Selector */}
                <div style={{ marginBottom: '16px' }}>
                  <label style={{ display: 'block', fontSize: '0.82rem', fontWeight: 600, marginBottom: '6px' }}>Payment Method</label>
                  <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: '10px' }}>
                    <button
                      type="button"
                      onClick={() => { setSubPayMethod('CASH'); setSubPayAmount(payableTotal.toFixed(2)); }}
                      className={`btn ${subPayMethod === 'CASH' ? 'btn-primary' : 'btn-secondary'}`}
                      style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: '6px', padding: '12px 8px' }}
                    >
                      <Banknote size={20} />
                      <span>Cash</span>
                    </button>
                    <button
                      type="button"
                      onClick={() => { setSubPayMethod('UPI'); setSubPayAmount(payableTotal.toFixed(2)); }}
                      className={`btn ${subPayMethod === 'UPI' ? 'btn-primary' : 'btn-secondary'}`}
                      style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: '6px', padding: '12px 8px' }}
                    >
                      <QrCode size={20} />
                      <span>UPI / QR</span>
                    </button>
                    <button
                      type="button"
                      onClick={() => { setSubPayMethod('CARD'); setSubPayAmount(payableTotal.toFixed(2)); }}
                      className={`btn ${subPayMethod === 'CARD' ? 'btn-primary' : 'btn-secondary'}`}
                      style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: '6px', padding: '12px 8px' }}
                    >
                      <CreditCard size={20} />
                      <span>Card / POS</span>
                    </button>
                  </div>
                </div>

                {/* Cash Tender */}
                {subPayMethod === 'CASH' && (
                  <div style={{ marginBottom: '16px', padding: '12px', background: 'var(--bg-secondary)', borderRadius: '8px' }}>
                    <label style={{ display: 'block', fontSize: '0.82rem', fontWeight: 600, marginBottom: '6px' }}>Cash Tendered (₹)</label>
                    <input
                      type="number"
                      step="0.5"
                      value={subPayAmount}
                      onChange={(e) => setSubPayAmount(e.target.value)}
                      style={{ width: '100%', fontSize: '1.05rem', padding: '8px 12px', borderRadius: '6px', border: '1px solid var(--border)', background: 'var(--bg-primary)', color: 'var(--text-main)' }}
                    />
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: '10px', borderTop: '1px solid var(--border)', paddingTop: '8px' }}>
                      <span style={{ fontSize: '0.85rem', color: 'var(--text-muted)' }}>Change to Return:</span>
                      <span style={{ fontSize: '1.1rem', fontWeight: 700, color: (parseFloat(subPayAmount) || 0) >= payableTotal ? '#10b981' : '#f87171' }}>
                        ₹{Math.max(0, (parseFloat(subPayAmount) || 0) - payableTotal).toFixed(2)}
                      </span>
                    </div>
                  </div>
                )}

                {/* UPI QR Display */}
                {subPayMethod === 'UPI' && (
                  <div style={{ marginBottom: '16px', padding: '14px', background: 'var(--bg-secondary)', borderRadius: '8px', border: '1px solid var(--border)', textAlign: 'center' }}>
                    <div style={{ fontSize: '0.88rem', fontWeight: 700, marginBottom: '8px' }}>
                      Scan StockSignal UPI QR — Payable: <span style={{ color: 'var(--accent)' }}>₹{payableTotal.toLocaleString()}</span>
                    </div>
                    {subscription?.billing_qr_data_url ? (
                      <img
                        src={subscription.billing_qr_data_url}
                        alt="Platform Billing UPI QR"
                        style={{ width: '180px', height: '180px', objectFit: 'contain', background: '#ffffff', padding: '8px', borderRadius: '8px', border: '1px solid var(--border)' }}
                      />
                    ) : (
                      <div style={{ display: 'inline-flex', flexDirection: 'column', alignItems: 'center', background: '#ffffff', padding: '12px', borderRadius: '8px', color: '#111827' }}>
                        <QrCode size={120} strokeWidth={1.5} />
                        <span style={{ fontSize: '0.72rem', fontWeight: 700, marginTop: '4px' }}>stocksignal@upi</span>
                      </div>
                    )}
                  </div>
                )}

                {/* Reference / UTR */}
                <div style={{ marginBottom: '16px' }}>
                  <label style={{ display: 'block', fontSize: '0.8rem', color: 'var(--text-muted)', marginBottom: '4px' }}>
                    Transaction / UTR Reference (Optional)
                  </label>
                  <input
                    type="text"
                    placeholder="e.g. UPI-4321987654"
                    value={subPayReference}
                    onChange={(e) => setSubPayReference(e.target.value)}
                    style={{ width: '100%', padding: '8px 10px', borderRadius: '6px', border: '1px solid var(--border)', background: 'var(--bg-secondary)', color: 'var(--text-main)', fontSize: '0.85rem' }}
                  />
                </div>

                <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '10px' }}>
                  <button type="button" className="btn" onClick={() => setIsPaySubModalOpen(false)}>Cancel</button>
                  <button type="submit" className="btn btn-primary" disabled={subPaySubmitting}>
                    <CheckCircle2 size={16} style={{ marginRight: '6px' }} />
                    {subPaySubmitting ? 'Processing...' : `Complete Payment (₹${payableTotal.toLocaleString()})`}
                  </button>
                </div>
              </form>
            </div>
          </div>
        );
      })()}
    </div>
  );
}
