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
  Edit2
} from 'lucide-react';

/**
 * Platform Administration, RBAC & SaaS Multi-Tenancy Workspace (Phases 13 & 14).
 * 
 * Features:
 * - User Management: staff roster, role assignment (CASHIER, STORE_MANAGER, RETAILER_ADMIN, SUPER_ADMIN).
 * - Create Staff User modal with validation.
 * - SaaS Subscription & Resource Quotas (max stores, max users, plan tiers).
 * - Immutable Platform Audit Trail: security events, logins, and operational changes.
 */
export default function AdminWorkspace({ apiBase, organizationId, selectedStore, currentUserRole = 'RETAILER_ADMIN' }) {
  const [activeAdminTab, setActiveAdminTab] = useState('users'); // users, subscription, audit
  const [users, setUsers] = useState([]);
  const [subscription, setSubscription] = useState(null);
  const [auditLogs, setAuditLogs] = useState([]);
  const [loading, setLoading] = useState(false);
  const [statusMessage, setStatusMessage] = useState(null);

  // New user modal
  const [isAddUserModalOpen, setIsAddUserModalOpen] = useState(false);
  const [newEmail, setNewEmail] = useState('');
  const [newFullName, setNewFullName] = useState('');
  const [newPassword, setNewPassword] = useState('Password@123');
  const [newRole, setNewRole] = useState('CASHIER');

  // Edit subscription modal
  const [isEditSubModalOpen, setIsEditSubModalOpen] = useState(false);
  const [editPlan, setEditPlan] = useState('GROWTH');
  const [editMaxStores, setEditMaxStores] = useState(5);
  const [editMaxUsers, setEditMaxUsers] = useState(25);

  // 1. Fetch Users
  const loadUsers = useCallback(async () => {
    if (!organizationId) return;
    try {
      const res = await fetch(`${apiBase}/auth/users?organization_id=${organizationId}`);
      if (res.ok) {
        const data = await res.json();
        setUsers(data.items || []);
      }
    } catch (err) {
      console.error('Failed to load users:', err);
    }
  }, [apiBase, organizationId]);

  // 2. Fetch Subscription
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
      console.error('Failed to load subscription:', err);
    }
  }, [apiBase, organizationId]);

  // 3. Fetch Audit Logs
  const loadAuditLogs = useCallback(async () => {
    if (!organizationId) return;
    try {
      const res = await fetch(`${apiBase}/auth/audit-logs?organization_id=${organizationId}&limit=100`);
      if (res.ok) {
        const data = await res.json();
        setAuditLogs(data.items || []);
      }
    } catch (err) {
      console.error('Failed to load audit logs:', err);
    }
  }, [apiBase, organizationId]);

  const refreshAll = useCallback(async () => {
    setLoading(true);
    await Promise.all([loadUsers(), loadSubscription(), loadAuditLogs()]);
    setLoading(false);
  }, [loadUsers, loadSubscription, loadAuditLogs]);

  useEffect(() => {
    refreshAll();
  }, [organizationId]);

  // 4. Handle Create User
  const handleCreateUser = async () => {
    if (!organizationId || !newEmail || !newFullName) return;
    try {
      setLoading(true);
      setStatusMessage(null);
      const res = await fetch(`${apiBase}/auth/users`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          organization_id: organizationId,
          store_id: selectedStore ? selectedStore.id : undefined,
          email: newEmail.trim(),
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
      setStatusMessage({ type: 'success', text: `✓ Staff user ${created.full_name} (${created.role}) provisioned successfully!` });
      await loadUsers();
      await loadAuditLogs();
    } catch (err) {
      setStatusMessage({ type: 'error', text: `Failed: ${err.message}` });
    } finally {
      setLoading(false);
    }
  };

  // 5. Handle Update Subscription
  const handleUpdateSubscription = async () => {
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
      setStatusMessage({ type: 'success', text: `✓ SaaS Subscription updated to ${updated.plan_name} with ${updated.max_stores} stores and ${updated.max_users} users.` });
      await loadAuditLogs();
    } catch (err) {
      setStatusMessage({ type: 'error', text: `Failed: ${err.message}` });
    } finally {
      setLoading(false);
    }
  };

  const getRoleBadge = (role) => {
    switch (role) {
      case 'SUPER_ADMIN':
        return <span style={{ padding: '3px 8px', borderRadius: '12px', fontSize: '0.75rem', fontWeight: 700, background: 'rgba(168, 85, 247, 0.2)', color: '#c084fc' }}>SUPER ADMIN</span>;
      case 'RETAILER_ADMIN':
        return <span style={{ padding: '3px 8px', borderRadius: '12px', fontSize: '0.75rem', fontWeight: 700, background: 'rgba(59, 130, 246, 0.2)', color: 'var(--accent)' }}>RETAILER ADMIN</span>;
      case 'STORE_MANAGER':
        return <span style={{ padding: '3px 8px', borderRadius: '12px', fontSize: '0.75rem', fontWeight: 700, background: 'rgba(34, 197, 94, 0.2)', color: 'var(--success)' }}>STORE MANAGER</span>;
      default:
        return <span style={{ padding: '3px 8px', borderRadius: '12px', fontSize: '0.75rem', fontWeight: 700, background: 'rgba(245, 158, 11, 0.2)', color: 'var(--warning)' }}>CASHIER</span>;
    }
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '20px' }}>
      {/* Header & Sub-Navigation */}
      <div className="card" style={{ padding: '16px 20px' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '12px' }}>
          <div>
            <h2 style={{ fontSize: '1.25rem', fontWeight: 700, margin: 0, display: 'flex', alignItems: 'center', gap: '8px' }}>
              <Shield size={24} color="var(--accent)" />
              Enterprise Administration & SaaS Control Panel
            </h2>
            <p style={{ margin: '4px 0 0 0', fontSize: '0.85rem', color: 'var(--text-muted)' }}>
              Staff User Directory, Role-Based Access Control (RBAC), Subscription Quotas, and Security Audit Logs
            </p>
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
            <button
              className="btn"
              onClick={refreshAll}
              disabled={loading}
              title="Refresh"
              style={{ padding: '8px' }}
            >
              <RefreshCw size={16} className={loading ? 'spin' : ''} />
            </button>
          </div>
        </div>

        {/* Tab Pills */}
        <div style={{ display: 'flex', gap: '8px', marginTop: '16px' }}>
          <button
            onClick={() => setActiveAdminTab('users')}
            style={{
              padding: '6px 14px',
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
            <Users size={16} /> Staff & RBAC ({users.length})
          </button>

          <button
            onClick={() => setActiveAdminTab('subscription')}
            style={{
              padding: '6px 14px',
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
              padding: '6px 14px',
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
            <FileText size={16} /> Platform Audit Trail ({auditLogs.length})
          </button>
        </div>
      </div>

      {/* Status Message */}
      {statusMessage && (
        <div style={{
          padding: '12px 16px',
          borderRadius: '8px',
          display: 'flex',
          alignItems: 'center',
          gap: '8px',
          fontSize: '0.875rem',
          background: statusMessage.type === 'success' ? 'rgba(34, 197, 94, 0.15)' : 'rgba(239, 68, 68, 0.15)',
          color: statusMessage.type === 'success' ? 'var(--success)' : 'var(--danger)',
          border: `1px solid ${statusMessage.type === 'success' ? 'var(--success)' : 'var(--danger)'}`,
        }}>
          {statusMessage.type === 'success' ? <CheckCircle2 size={18} /> : <XCircle size={18} />}
          <span>{statusMessage.text}</span>
          <button
            onClick={() => setStatusMessage(null)}
            style={{ marginLeft: 'auto', background: 'none', border: 'none', cursor: 'pointer', color: 'inherit' }}
          >
            ✕
          </button>
        </div>
      )}

      {/* TAB 1: USERS & RBAC */}
      {activeAdminTab === 'users' && (
        <div className="card" style={{ padding: '20px' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '16px' }}>
            <div>
              <h3 style={{ fontSize: '1.1rem', fontWeight: 700, margin: 0 }}>Staff User Directory</h3>
              <p style={{ margin: '2px 0 0 0', fontSize: '0.8rem', color: 'var(--text-muted)' }}>
                Multi-tenant isolated users with assigned retail responsibilities.
              </p>
            </div>
            <button
              className="btn btn-primary"
              onClick={() => setIsAddUserModalOpen(true)}
              style={{ display: 'flex', alignItems: 'center', gap: '6px' }}
            >
              <UserPlus size={16} /> Provision Staff User
            </button>
          </div>

          <div style={{ overflowX: 'auto' }}>
            <table style={{ width: '100%', borderCollapse: 'collapse', textAlign: 'left', fontSize: '0.85rem' }}>
              <thead>
                <tr style={{ borderBottom: '2px solid var(--border)', color: 'var(--text-muted)' }}>
                  <th style={{ padding: '10px 12px' }}>Staff Name</th>
                  <th style={{ padding: '10px 12px' }}>Email</th>
                  <th style={{ padding: '10px 12px' }}>Assigned Role</th>
                  <th style={{ padding: '10px 12px' }}>Account Status</th>
                  <th style={{ padding: '10px 12px' }}>Created Date</th>
                </tr>
              </thead>
              <tbody>
                {users.length === 0 ? (
                  <tr>
                    <td colSpan={5} style={{ padding: '24px', textAlign: 'center', color: 'var(--text-muted)' }}>
                      No staff users provisioned yet. Click "Provision Staff User" to add cashiers or managers.
                    </td>
                  </tr>
                ) : (
                  users.map(u => (
                    <tr key={u.id} style={{ borderBottom: '1px solid var(--border)' }}>
                      <td style={{ padding: '10px 12px', fontWeight: 600 }}>{u.full_name}</td>
                      <td style={{ padding: '10px 12px', color: 'var(--text-muted)' }}>{u.email}</td>
                      <td style={{ padding: '10px 12px' }}>{getRoleBadge(u.role)}</td>
                      <td style={{ padding: '10px 12px' }}>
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
                      <td style={{ padding: '10px 12px', color: 'var(--text-muted)', fontSize: '0.8rem' }}>
                        {new Date(u.created_at).toLocaleDateString()}
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* TAB 2: SUBSCRIPTION & QUOTAS */}
      {activeAdminTab === 'subscription' && (
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(320px, 1fr))', gap: '20px' }}>
          <div className="card" style={{ padding: '24px' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: '16px' }}>
              <div>
                <span style={{ fontSize: '0.75rem', fontWeight: 600, color: 'var(--text-muted)', textTransform: 'uppercase' }}>
                  Current SaaS Plan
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
                background: 'rgba(34, 197, 94, 0.2)',
                color: 'var(--success)',
              }}>
                {subscription ? subscription.status : 'ACTIVE'}
              </span>
            </div>

            <p style={{ fontSize: '0.85rem', color: 'var(--text-muted)', marginBottom: '24px' }}>
              Enterprise multi-tenant subscription with high-availability double-entry inventory ledger guarantee.
            </p>

            <div style={{ display: 'flex', flexDirection: 'column', gap: '14px', marginBottom: '24px' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.85rem', borderBottom: '1px solid var(--border)', paddingBottom: '8px' }}>
                <span style={{ color: 'var(--text-muted)' }}>Store Locations Allowed:</span>
                <span style={{ fontWeight: 700 }}>{subscription ? subscription.max_stores : 5} Stores</span>
              </div>
              <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.85rem', borderBottom: '1px solid var(--border)', paddingBottom: '8px' }}>
                <span style={{ color: 'var(--text-muted)' }}>Staff User Seats Allowed:</span>
                <span style={{ fontWeight: 700 }}>{subscription ? subscription.max_users : 25} Users ({users.length} active)</span>
              </div>
              <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.85rem', borderBottom: '1px solid var(--border)', paddingBottom: '8px' }}>
                <span style={{ color: 'var(--text-muted)' }}>Audit Log Retention:</span>
                <span style={{ fontWeight: 700 }}>Unlimited Immutable</span>
              </div>
            </div>

            <button
              className="btn btn-primary"
              onClick={() => setIsEditSubModalOpen(true)}
              style={{ width: '100%', display: 'flex', alignItems: 'center', justifyContent: 'center', gap: '8px' }}
            >
              <Edit2 size={16} /> Modify Plan & Quota Limits
            </button>
          </div>

          <div className="card" style={{ padding: '24px' }}>
            <h4 style={{ fontSize: '1rem', fontWeight: 700, margin: '0 0 12px 0' }}>SaaS Plan Tiers Overview</h4>
            <div style={{ display: 'flex', flexDirection: 'column', gap: '12px', fontSize: '0.85rem' }}>
              <div style={{ padding: '12px', background: 'var(--bg-secondary)', borderRadius: '6px', border: '1px solid var(--border)' }}>
                <div style={{ fontWeight: 700, color: 'var(--text-main)' }}>Starter Plan</div>
                <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>Up to 2 Stores · 5 Cashier Seats · Basic POS</div>
              </div>
              <div style={{ padding: '12px', background: 'rgba(59, 130, 246, 0.08)', borderRadius: '6px', border: '1px solid var(--accent)' }}>
                <div style={{ fontWeight: 700, color: 'var(--accent)' }}>Growth Plan (Active)</div>
                <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>Up to 10 Stores · 50 User Seats · AI Forecasting & FEFO</div>
              </div>
              <div style={{ padding: '12px', background: 'var(--bg-secondary)', borderRadius: '6px', border: '1px solid var(--border)' }}>
                <div style={{ fontWeight: 700, color: '#c084fc' }}>Enterprise Plan</div>
                <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>Unlimited Stores & Seats · Dedicated Model Training · Multi-Tenant API</div>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* TAB 3: PLATFORM AUDIT LOGS */}
      {activeAdminTab === 'audit' && (
        <div className="card" style={{ padding: '20px' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '16px' }}>
            <div>
              <h3 style={{ fontSize: '1.1rem', fontWeight: 700, margin: 0 }}>Security & Compliance Audit Trail</h3>
              <p style={{ margin: '2px 0 0 0', fontSize: '0.8rem', color: 'var(--text-muted)' }}>
                Tamper-evident logs of authentication, inventory movements, and configuration events.
              </p>
            </div>
            <span style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>
              Showing latest {auditLogs.length} events
            </span>
          </div>

          <div style={{ overflowX: 'auto' }}>
            <table style={{ width: '100%', borderCollapse: 'collapse', textAlign: 'left', fontSize: '0.8rem' }}>
              <thead>
                <tr style={{ borderBottom: '2px solid var(--border)', color: 'var(--text-muted)' }}>
                  <th style={{ padding: '8px 10px' }}>Timestamp</th>
                  <th style={{ padding: '8px 10px' }}>Actor</th>
                  <th style={{ padding: '8px 10px' }}>Action</th>
                  <th style={{ padding: '8px 10px' }}>Resource Target</th>
                  <th style={{ padding: '8px 10px' }}>Details</th>
                </tr>
              </thead>
              <tbody>
                {auditLogs.length === 0 ? (
                  <tr>
                    <td colSpan={5} style={{ padding: '24px', textAlign: 'center', color: 'var(--text-muted)' }}>
                      No audit events recorded yet.
                    </td>
                  </tr>
                ) : (
                  auditLogs.map(l => (
                    <tr key={l.id} style={{ borderBottom: '1px solid var(--border)' }}>
                      <td style={{ padding: '8px 10px', whiteSpace: 'nowrap', color: 'var(--text-muted)' }}>
                        {new Date(l.created_at).toLocaleString()}
                      </td>
                      <td style={{ padding: '8px 10px', fontWeight: 600 }}>{l.actor_name}</td>
                      <td style={{ padding: '8px 10px' }}>
                        <code style={{ padding: '2px 6px', borderRadius: '4px', background: 'var(--bg-secondary)', color: 'var(--accent)', fontSize: '0.75rem' }}>
                          {l.action}
                        </code>
                      </td>
                      <td style={{ padding: '8px 10px', color: 'var(--text-muted)' }}>{l.resource}</td>
                      <td style={{ padding: '8px 10px', color: 'var(--text-main)', maxWidth: '300px', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                        {l.details || '—'}
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* MODAL: Provision Staff User */}
      {isAddUserModalOpen && (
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
          <div className="card" style={{ maxWidth: '460px', width: '100%', padding: '24px' }}>
            <h3 style={{ fontSize: '1.2rem', fontWeight: 700, margin: '0 0 16px 0', display: 'flex', alignItems: 'center', gap: '8px' }}>
              <UserPlus size={20} color="var(--accent)" />
              Provision New Staff User
            </h3>

            <div style={{ display: 'flex', flexDirection: 'column', gap: '14px' }}>
              <div>
                <label style={{ display: 'block', fontSize: '0.8rem', fontWeight: 600, marginBottom: '6px' }}>
                  Full Name
                </label>
                <input
                  type="text"
                  value={newFullName}
                  onChange={(e) => setNewFullName(e.target.value)}
                  placeholder="e.g. Ramesh Cashier"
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
                  Email Address
                </label>
                <input
                  type="email"
                  value={newEmail}
                  onChange={(e) => setNewEmail(e.target.value)}
                  placeholder="e.g. ramesh@retailmaster.com"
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
                  Initial Password
                </label>
                <input
                  type="password"
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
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
                  Assigned Role (RBAC)
                </label>
                <select
                  value={newRole}
                  onChange={(e) => setNewRole(e.target.value)}
                  style={{
                    width: '100%',
                    padding: '8px 12px',
                    borderRadius: '6px',
                    border: '1px solid var(--border)',
                    background: 'var(--bg-secondary)',
                    color: 'var(--text-main)',
                    fontSize: '0.85rem',
                  }}
                >
                  <option value="CASHIER">CASHIER (POS Checkout & Receipts)</option>
                  <option value="STORE_MANAGER">STORE MANAGER (Counts, GRN, Markdowns, Approvals)</option>
                  <option value="RETAILER_ADMIN">RETAILER ADMIN (Full Store Operations & Staff)</option>
                  <option value="SUPER_ADMIN">SUPER ADMIN (Platform SaaS & Tenant Control)</option>
                </select>
              </div>
            </div>

            <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '10px', marginTop: '24px' }}>
              <button className="btn" onClick={() => setIsAddUserModalOpen(false)}>
                Cancel
              </button>
              <button
                className="btn btn-primary"
                onClick={handleCreateUser}
                disabled={loading || !newEmail || !newFullName}
              >
                Create Staff User
              </button>
            </div>
          </div>
        </div>
      )}

      {/* MODAL: Modify SaaS Plan */}
      {isEditSubModalOpen && (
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
          <div className="card" style={{ maxWidth: '440px', width: '100%', padding: '24px' }}>
            <h3 style={{ fontSize: '1.2rem', fontWeight: 700, margin: '0 0 16px 0', display: 'flex', alignItems: 'center', gap: '8px' }}>
              <Edit2 size={20} color="var(--accent)" />
              Configure SaaS Subscription
            </h3>

            <div style={{ display: 'flex', flexDirection: 'column', gap: '14px' }}>
              <div>
                <label style={{ display: 'block', fontSize: '0.8rem', fontWeight: 600, marginBottom: '6px' }}>
                  Plan Name
                </label>
                <select
                  value={editPlan}
                  onChange={(e) => setEditPlan(e.target.value)}
                  style={{
                    width: '100%',
                    padding: '8px 12px',
                    borderRadius: '6px',
                    border: '1px solid var(--border)',
                    background: 'var(--bg-secondary)',
                    color: 'var(--text-main)',
                    fontSize: '0.85rem',
                  }}
                >
                  <option value="STARTER">STARTER</option>
                  <option value="GROWTH">GROWTH</option>
                  <option value="ENTERPRISE">ENTERPRISE</option>
                </select>
              </div>

              <div>
                <label style={{ display: 'block', fontSize: '0.8rem', fontWeight: 600, marginBottom: '6px' }}>
                  Max Store Locations
                </label>
                <input
                  type="number"
                  min="1"
                  max="100"
                  value={editMaxStores}
                  onChange={(e) => setEditMaxStores(e.target.value)}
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
                  Max Staff User Seats
                </label>
                <input
                  type="number"
                  min="1"
                  max="500"
                  value={editMaxUsers}
                  onChange={(e) => setEditMaxUsers(e.target.value)}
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
            </div>

            <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '10px', marginTop: '24px' }}>
              <button className="btn" onClick={() => setIsEditSubModalOpen(false)}>
                Cancel
              </button>
              <button className="btn btn-primary" onClick={handleUpdateSubscription} disabled={loading}>
                Save Plan Changes
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
