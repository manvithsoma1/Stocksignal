import React, { useState, useEffect, useCallback } from 'react';
import {
  Building2,
  CreditCard,
  Shield,
  Users,
  Store,
  Plus,
  RefreshCw,
  CheckCircle2,
  AlertCircle,
  Ban,
  PlayCircle,
  Edit2,
  Activity,
} from 'lucide-react';

/**
 * Software Owner (Root Admin / SUPER_ADMIN) Platform Governance Console.
 * Completely separate from individual supermarket chain operations:
 * - Platform Overview & SaaS MRR
 * - Client Supermarket Chain Organizations (Onboard, Suspend, Activate)
 * - Client Subscriptions & Quotas (Plan tier, Store/User limits, Expiry)
 * - Cross-Organization Platform Audit Logs
 */
export default function RootAdminWorkspace({ apiBase }) {
  const [subTab, setSubTab] = useState('overview'); // overview | clients | subscriptions | audit
  const [loading, setLoading] = useState(false);
  const [statusMsg, setStatusMsg] = useState(null);

  const [overview, setOverview] = useState(null);
  const [clients, setClients] = useState([]);
  const [auditLogs, setAuditLogs] = useState([]);

  // Onboard Client Modal
  const [isOnboardOpen, setIsOnboardOpen] = useState(false);
  const [orgName, setOrgName] = useState('');
  const [orgCode, setOrgCode] = useState('');
  const [planName, setPlanName] = useState('GROWTH');
  const [maxStores, setMaxStores] = useState(5);
  const [maxUsers, setMaxUsers] = useState(25);
  const [adminName, setAdminName] = useState('');
  const [adminEmail, setAdminEmail] = useState('');
  const [adminPassword, setAdminPassword] = useState('Admin@123');

  // Edit Client Subscription Modal
  const [editingSubClient, setEditingSubClient] = useState(null);
  const [editPlan, setEditPlan] = useState('GROWTH');
  const [editSubStatus, setEditSubStatus] = useState('ACTIVE');
  const [editMaxStores, setEditMaxStores] = useState(5);
  const [editMaxUsers, setEditMaxUsers] = useState(25);
  const [editMonthlyCost, setEditMonthlyCost] = useState(7999);
  const [editCostNote, setEditCostNote] = useState('');
  const [editStartDate, setEditStartDate] = useState('');
  const [editEndDate, setEditEndDate] = useState('');
  const [editBillingQr, setEditBillingQr] = useState('');
  const [extendDays, setExtendDays] = useState(0);

  const loadPlatformData = useCallback(async () => {
    setLoading(true);
    try {
      const [ovRes, orgRes, audRes] = await Promise.all([
        fetch(`${apiBase}/platform/overview`),
        fetch(`${apiBase}/platform/organizations`),
        fetch(`${apiBase}/platform/audit-logs?limit=100`),
      ]);
      if (ovRes.ok) setOverview(await ovRes.json());
      if (orgRes.ok) {
        const d = await orgRes.json();
        setClients(d.items || []);
      }
      if (audRes.ok) {
        const a = await audRes.json();
        setAuditLogs(a.items || []);
      }
    } catch (err) {
      setStatusMsg({ type: 'error', text: `Failed to load platform data: ${err.message}` });
    } finally {
      setLoading(false);
    }
  }, [apiBase]);

  useEffect(() => {
    loadPlatformData();
  }, [loadPlatformData]);

  const handleOnboardClient = async (e) => {
    e.preventDefault();
    setStatusMsg(null);
    setLoading(true);
    try {
      const res = await fetch(`${apiBase}/platform/organizations`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          name: orgName.trim(),
          code: orgCode.trim().toUpperCase(),
          plan_name: planName,
          max_stores: Number(maxStores),
          max_users: Number(maxUsers),
          admin_full_name: adminName.trim(),
          admin_email: adminEmail.trim(),
          admin_password: adminPassword,
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Onboarding failed');
      setIsOnboardOpen(false);
      setOrgName('');
      setOrgCode('');
      setAdminName('');
      setAdminEmail('');
      setStatusMsg({ type: 'success', text: `Onboarded client chain '${data.name}' (${data.code}) with Retailer Admin ${data.admin_email}` });
      await loadPlatformData();
    } catch (err) {
      setStatusMsg({ type: 'error', text: err.message });
    } finally {
      setLoading(false);
    }
  };

  const handleToggleOrgStatus = async (client) => {
    const nextStatus = client.status === 'ACTIVE' ? 'SUSPENDED' : 'ACTIVE';
    setStatusMsg(null);
    try {
      const res = await fetch(`${apiBase}/platform/organizations/${client.id}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ status: nextStatus }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Update failed');
      setStatusMsg({ type: 'success', text: `Client '${data.name}' is now ${data.status}.` });
      await loadPlatformData();
    } catch (err) {
      setStatusMsg({ type: 'error', text: err.message });
    }
  };

  const handleUpdateSubscription = async (e) => {
    e.preventDefault();
    if (!editingSubClient) return;
    setStatusMsg(null);
    setLoading(true);
    try {
      const body = {
        plan_name: editPlan,
        status: editSubStatus,
        max_stores: Number(editMaxStores),
        max_users: Number(editMaxUsers),
        monthly_cost_inr: Number(editMonthlyCost),
        cost_update_note: editCostNote.trim() || undefined,
        billing_qr_data_url: editBillingQr || '',
      };
      if (editStartDate) body.started_at = new Date(editStartDate).toISOString();
      if (editEndDate) body.valid_until = new Date(editEndDate).toISOString();
      if (Number(extendDays) > 0) body.extend_days = Number(extendDays);
      const res = await fetch(`${apiBase}/platform/subscriptions/${editingSubClient.id}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Subscription update failed');
      setEditingSubClient(null);
      setStatusMsg({ type: 'success', text: `Updated ${data.organization_name}: ${data.plan_name} (${data.status})` });
      await loadPlatformData();
    } catch (err) {
      setStatusMsg({ type: 'error', text: err.message });
    } finally {
      setLoading(false);
    }
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '18px' }}>
      <div className="card" style={{ padding: '18px 20px', marginBottom: 0 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '12px' }}>
          <div>
            <h2 style={{ margin: 0, fontSize: '1.25rem', fontWeight: 700, display: 'flex', alignItems: 'center', gap: '8px' }}>
              <Shield size={22} color="var(--accent)" />
              StockSignal SaaS Owner Console (Root Admin)
            </h2>
            <p style={{ margin: '4px 0 0', fontSize: '0.82rem', color: 'var(--text-muted)' }}>
              Manage supermarket chain clients, SaaS subscription plans, store/user quotas, and platform security.
            </p>
          </div>
          <div style={{ display: 'flex', gap: '8px' }}>
            <button className="btn btn-primary" onClick={() => setIsOnboardOpen(true)} style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
              <Plus size={16} /> Onboard Client Chain
            </button>
            <button className="btn" onClick={loadPlatformData} disabled={loading} style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
              <RefreshCw size={15} className={loading ? 'spin' : ''} /> Refresh
            </button>
          </div>
        </div>

        <div style={{ display: 'flex', gap: '8px', marginTop: '16px', borderTop: '1px solid var(--border)', paddingTop: '12px', flexWrap: 'wrap' }}>
          {[
            { id: 'overview', label: 'Platform Overview', icon: Activity },
            { id: 'clients', label: `Client Organizations (${clients.length})`, icon: Building2 },
            { id: 'subscriptions', label: 'Client Subscriptions & Quotas', icon: CreditCard },
            { id: 'audit', label: 'Platform Audit Logs', icon: Shield },
          ].map((t) => {
            const Icon = t.icon;
            return (
              <button
                key={t.id}
                onClick={() => setSubTab(t.id)}
                className={`btn ${subTab === t.id ? 'btn-primary' : ''}`}
                style={{ display: 'flex', alignItems: 'center', gap: '6px', fontSize: '0.82rem' }}
              >
                <Icon size={15} /> {t.label}
              </button>
            );
          })}
        </div>
      </div>

      {statusMsg && (
        <div style={{
          display: 'flex',
          alignItems: 'center',
          gap: '8px',
          padding: '10px 14px',
          borderRadius: '6px',
          background: statusMsg.type === 'error' ? 'rgba(220, 38, 38, 0.12)' : 'rgba(16, 185, 129, 0.12)',
          border: `1px solid ${statusMsg.type === 'error' ? 'rgba(220, 38, 38, 0.35)' : 'rgba(16, 185, 129, 0.35)'}`,
          color: statusMsg.type === 'error' ? '#ef4444' : '#10b981',
          fontSize: '0.86rem',
        }}>
          {statusMsg.type === 'error' ? <AlertCircle size={16} /> : <CheckCircle2 size={16} />}
          <span>{statusMsg.text}</span>
        </div>
      )}

      {subTab === 'overview' && overview && (
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(210px, 1fr))', gap: '14px' }}>
          <div className="stat-card">
            <div className="stat-label">Client Supermarket Chains</div>
            <div className="stat-value">{overview.total_organizations}</div>
            <div style={{ fontSize: '0.78rem', color: 'var(--text-muted)' }}>
              {overview.active_organizations} active • {overview.suspended_organizations} suspended
            </div>
          </div>
          <div className="stat-card">
            <div className="stat-label">Estimated Monthly SaaS MRR</div>
            <div className="stat-value" style={{ color: '#10b981' }}>₹{Number(overview.estimated_mrr_inr || 0).toLocaleString('en-IN')}</div>
            <div style={{ fontSize: '0.78rem', color: 'var(--text-muted)' }}>
              {overview.active_subscriptions} paying • {overview.trial_subscriptions} trial
            </div>
          </div>
          <div className="stat-card">
            <div className="stat-label">Total Stores Hosted</div>
            <div className="stat-value" style={{ color: 'var(--accent)' }}>{overview.total_stores}</div>
            <div style={{ fontSize: '0.78rem', color: 'var(--text-muted)' }}>Across all client chains</div>
          </div>
          <div className="stat-card">
            <div className="stat-label">Total Platform Accounts</div>
            <div className="stat-value">{overview.total_users}</div>
            <div style={{ fontSize: '0.78rem', color: 'var(--text-muted)' }}>Admins, Managers &amp; Cashiers</div>
          </div>
        </div>
      )}

      {(subTab === 'clients' || subTab === 'subscriptions') && (
        <div className="card">
          <div className="card-title">
            <span>{subTab === 'clients' ? 'Registered Supermarket Chain Clients' : 'Client Subscription Plans, Quotas & Renewals'}</span>
          </div>
          <div style={{ overflowX: 'auto' }}>
            <table>
              <thead>
                <tr>
                  <th>Client Chain</th>
                  <th>Code</th>
                  <th>Org Status</th>
                  <th>Plan Tier</th>
                  <th>Sub Status</th>
                  <th>Monthly Cost</th>
                  <th>Stores (Used / Limit)</th>
                  <th>Users (Used / Limit)</th>
                  <th>Start Date</th>
                  <th>End Date</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {clients.map((c) => (
                  <tr key={c.id}>
                    <td><strong>{c.name}</strong></td>
                    <td><code>{c.code}</code></td>
                    <td>
                      <span className={`badge ${c.status === 'ACTIVE' ? 'badge-safe' : 'badge-critical'}`}>{c.status}</span>
                    </td>
                    <td><span className="badge badge-watch">{c.plan_name}</span></td>
                    <td>
                      <span className={`badge ${c.subscription_status === 'ACTIVE' ? 'badge-safe' : 'badge-critical'}`}>
                        {c.subscription_status}
                      </span>
                    </td>
                    <td style={{ fontWeight: 700, color: 'var(--accent)' }}>₹{Number(c.monthly_cost_inr ?? 7999).toLocaleString()}/mo</td>
                    <td><Store size={13} style={{ display: 'inline', marginRight: '4px' }} />{c.store_count} / {c.max_stores}</td>
                    <td><Users size={13} style={{ display: 'inline', marginRight: '4px' }} />{c.user_count} / {c.max_users}</td>
                    <td style={{ fontSize: '0.8rem' }}>{c.started_at ? new Date(c.started_at).toLocaleDateString() : '—'}</td>
                    <td style={{ fontSize: '0.8rem' }}>{c.valid_until ? new Date(c.valid_until).toLocaleDateString() : '—'}</td>
                    <td>
                      <div style={{ display: 'flex', gap: '6px' }}>
                        <button
                          className="btn"
                          style={{ fontSize: '0.74rem', padding: '4px 8px' }}
                          onClick={() => {
                            setEditingSubClient(c);
                            setEditPlan(c.plan_name);
                            setEditSubStatus(c.subscription_status);
                            setEditMaxStores(c.max_stores);
                            setEditMaxUsers(c.max_users);
                            setEditMonthlyCost(c.monthly_cost_inr ?? 7999);
                            setEditCostNote('');
                            setEditStartDate(c.started_at ? c.started_at.slice(0, 10) : '');
                            setEditEndDate(c.valid_until ? c.valid_until.slice(0, 10) : '');
                            setEditBillingQr(c.billing_qr_data_url || '');
                            setExtendDays(0);
                          }}
                        >
                          <Edit2 size={12} /> Plan / Cost
                        </button>
                        <button
                          className="btn"
                          style={{ fontSize: '0.74rem', padding: '4px 8px', color: c.status === 'ACTIVE' ? '#ef4444' : '#10b981' }}
                          onClick={() => handleToggleOrgStatus(c)}
                        >
                          {c.status === 'ACTIVE' ? <><Ban size={12} /> Suspend</> : <><PlayCircle size={12} /> Activate</>}
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {subTab === 'audit' && (
        <div className="card">
          <div className="card-title"><span>Cross-Organization Platform Security &amp; Billing Audit Trail</span></div>
          <div style={{ overflowX: 'auto' }}>
            <table>
              <thead>
                <tr>
                  <th>Timestamp</th>
                  <th>Client Organization</th>
                  <th>Actor</th>
                  <th>Action</th>
                  <th>Details</th>
                </tr>
              </thead>
              <tbody>
                {auditLogs.map((l) => (
                  <tr key={l.id}>
                    <td style={{ fontSize: '0.78rem', whiteSpace: 'nowrap' }}>{l.created_at ? new Date(l.created_at).toLocaleString() : '—'}</td>
                    <td><strong>{l.organization_name}</strong></td>
                    <td>{l.actor_name}</td>
                    <td><code>{l.action}</code></td>
                    <td style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>{l.details}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Modal: Onboard Client Chain */}
      {isOnboardOpen && (
        <div style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.6)', display: 'flex', alignItems: 'center', justifyContent: 'center', zIndex: 1000, padding: '20px' }}>
          <div className="card" style={{ maxWidth: '480px', width: '100%', padding: '24px' }}>
            <h3 style={{ margin: '0 0 14px 0' }}>Onboard New Supermarket Chain Client</h3>
            <form onSubmit={handleOnboardClient} style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
              <input required placeholder="Client Chain Name (e.g. FreshMart Supermarkets)" value={orgName} onChange={(e) => setOrgName(e.target.value)} style={{ padding: '8px 10px', borderRadius: '6px', border: '1px solid var(--border)', background: 'var(--bg-secondary)', color: 'var(--text-main)' }} />
              <input required placeholder="Client Code (e.g. FRESHMART)" value={orgCode} onChange={(e) => setOrgCode(e.target.value)} style={{ padding: '8px 10px', borderRadius: '6px', border: '1px solid var(--border)', background: 'var(--bg-secondary)', color: 'var(--text-main)' }} />
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: '8px' }}>
                <select value={planName} onChange={(e) => setPlanName(e.target.value)} style={{ padding: '8px', borderRadius: '6px', border: '1px solid var(--border)', background: 'var(--bg-secondary)', color: 'var(--text-main)' }}>
                  <option value="STARTER">STARTER</option>
                  <option value="GROWTH">GROWTH</option>
                  <option value="ENTERPRISE">ENTERPRISE</option>
                </select>
                <input type="number" min={1} value={maxStores} onChange={(e) => setMaxStores(e.target.value)} placeholder="Max Stores" style={{ padding: '8px', borderRadius: '6px', border: '1px solid var(--border)', background: 'var(--bg-secondary)', color: 'var(--text-main)' }} />
                <input type="number" min={1} value={maxUsers} onChange={(e) => setMaxUsers(e.target.value)} placeholder="Max Users" style={{ padding: '8px', borderRadius: '6px', border: '1px solid var(--border)', background: 'var(--bg-secondary)', color: 'var(--text-main)' }} />
              </div>
              <input required placeholder="Retailer Admin Full Name" value={adminName} onChange={(e) => setAdminName(e.target.value)} style={{ padding: '8px 10px', borderRadius: '6px', border: '1px solid var(--border)', background: 'var(--bg-secondary)', color: 'var(--text-main)' }} />
              <input required type="email" placeholder="Retailer Admin Email" value={adminEmail} onChange={(e) => setAdminEmail(e.target.value)} style={{ padding: '8px 10px', borderRadius: '6px', border: '1px solid var(--border)', background: 'var(--bg-secondary)', color: 'var(--text-main)' }} />
              <input required type="password" minLength={6} placeholder="Initial Password" value={adminPassword} onChange={(e) => setAdminPassword(e.target.value)} style={{ padding: '8px 10px', borderRadius: '6px', border: '1px solid var(--border)', background: 'var(--bg-secondary)', color: 'var(--text-main)' }} />
              <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '8px', marginTop: '10px' }}>
                <button type="button" className="btn" onClick={() => setIsOnboardOpen(false)}>Cancel</button>
                <button type="submit" className="btn btn-primary" disabled={loading}>Create Client</button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Modal: Update Client Subscription & Costing */}
      {editingSubClient && (
        <div style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.6)', display: 'flex', alignItems: 'center', justifyContent: 'center', zIndex: 1000, padding: '20px', overflowY: 'auto' }}>
          <div className="card" style={{ maxWidth: '480px', width: '100%', padding: '24px' }}>
            <h3 style={{ margin: '0 0 14px 0' }}>Subscription &amp; Costing: {editingSubClient.name}</h3>
            <form onSubmit={handleUpdateSubscription} style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '8px' }}>
                <div>
                  <label style={{ display: 'block', fontSize: '0.8rem', marginBottom: '4px' }}>Plan Tier</label>
                  <select
                    value={editPlan}
                    onChange={(e) => {
                      const next = e.target.value;
                      setEditPlan(next);
                      const defaults = { STARTER: 2999, GROWTH: 7999, ENTERPRISE: 19999 };
                      if (defaults[next]) setEditMonthlyCost(defaults[next]);
                    }}
                    style={{ width: '100%', padding: '8px', borderRadius: '6px', border: '1px solid var(--border)', background: 'var(--bg-secondary)', color: 'var(--text-main)' }}
                  >
                    <option value="STARTER">STARTER</option>
                    <option value="GROWTH">GROWTH</option>
                    <option value="ENTERPRISE">ENTERPRISE</option>
                  </select>
                </div>
                <div>
                  <label style={{ display: 'block', fontSize: '0.8rem', marginBottom: '4px' }}>Subscription Status</label>
                  <select value={editSubStatus} onChange={(e) => setEditSubStatus(e.target.value)} style={{ width: '100%', padding: '8px', borderRadius: '6px', border: '1px solid var(--border)', background: 'var(--bg-secondary)', color: 'var(--text-main)' }}>
                    <option value="TRIAL">TRIAL</option>
                    <option value="ACTIVE">ACTIVE</option>
                    <option value="PAST_DUE">PAST_DUE</option>
                    <option value="SUSPENDED">SUSPENDED</option>
                    <option value="CANCELLED">CANCELLED</option>
                    <option value="EXPIRED">EXPIRED</option>
                  </select>
                </div>
              </div>
              <div>
                <label style={{ display: 'block', fontSize: '0.8rem', marginBottom: '4px' }}>Monthly Cost (₹ / month — notifies Retailer)</label>
                <input type="number" min={0} step="1" value={editMonthlyCost} onChange={(e) => setEditMonthlyCost(e.target.value)} style={{ width: '100%', padding: '8px', borderRadius: '6px', border: '1px solid var(--border)', background: 'var(--bg-secondary)', color: 'var(--text-main)', fontWeight: 700 }} />
              </div>
              <div>
                <label style={{ display: 'block', fontSize: '0.8rem', marginBottom: '4px' }}>Cost Update Note (Optional — shown to Retailer)</label>
                <input type="text" placeholder="e.g. Revised annual contract pricing" value={editCostNote} onChange={(e) => setEditCostNote(e.target.value)} style={{ width: '100%', padding: '8px', borderRadius: '6px', border: '1px solid var(--border)', background: 'var(--bg-secondary)', color: 'var(--text-main)' }} />
              </div>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '8px' }}>
                <div>
                  <label style={{ display: 'block', fontSize: '0.8rem', marginBottom: '4px' }}>Start Date</label>
                  <input type="date" value={editStartDate} onChange={(e) => setEditStartDate(e.target.value)} style={{ width: '100%', padding: '8px', borderRadius: '6px', border: '1px solid var(--border)', background: 'var(--bg-secondary)', color: 'var(--text-main)' }} />
                </div>
                <div>
                  <label style={{ display: 'block', fontSize: '0.8rem', marginBottom: '4px' }}>End Date</label>
                  <input type="date" value={editEndDate} onChange={(e) => setEditEndDate(e.target.value)} style={{ width: '100%', padding: '8px', borderRadius: '6px', border: '1px solid var(--border)', background: 'var(--bg-secondary)', color: 'var(--text-main)' }} />
                </div>
              </div>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: '8px' }}>
                <div>
                  <label style={{ display: 'block', fontSize: '0.8rem', marginBottom: '4px' }}>Max Stores</label>
                  <input type="number" min={1} value={editMaxStores} onChange={(e) => setEditMaxStores(e.target.value)} style={{ width: '100%', padding: '8px', borderRadius: '6px', border: '1px solid var(--border)', background: 'var(--bg-secondary)', color: 'var(--text-main)' }} />
                </div>
                <div>
                  <label style={{ display: 'block', fontSize: '0.8rem', marginBottom: '4px' }}>Max Users</label>
                  <input type="number" min={1} value={editMaxUsers} onChange={(e) => setEditMaxUsers(e.target.value)} style={{ width: '100%', padding: '8px', borderRadius: '6px', border: '1px solid var(--border)', background: 'var(--bg-secondary)', color: 'var(--text-main)' }} />
                </div>
                <div>
                  <label style={{ display: 'block', fontSize: '0.8rem', marginBottom: '4px' }}>+ Extend Days</label>
                  <input type="number" min={0} value={extendDays} onChange={(e) => setExtendDays(e.target.value)} style={{ width: '100%', padding: '8px', borderRadius: '6px', border: '1px solid var(--border)', background: 'var(--bg-secondary)', color: 'var(--text-main)' }} />
                </div>
              </div>
              <div>
                <label style={{ display: 'block', fontSize: '0.8rem', marginBottom: '4px' }}>Platform Billing UPI QR (Optional, shown on Retailer Payment)</label>
                <input
                  type="file"
                  accept="image/*"
                  onChange={(e) => {
                    const file = e.target.files?.[0];
                    if (!file) return;
                    const reader = new FileReader();
                    reader.onload = () => setEditBillingQr(String(reader.result || ''));
                    reader.readAsDataURL(file);
                  }}
                  style={{ fontSize: '0.8rem' }}
                />
              </div>
              <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '8px', marginTop: '8px' }}>
                <button type="button" className="btn" onClick={() => setEditingSubClient(null)}>Cancel</button>
                <button type="submit" className="btn btn-primary" disabled={loading}>Save Subscription &amp; Cost</button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
