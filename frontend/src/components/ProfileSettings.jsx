import React, { useState } from 'react';
import { User, KeyRound, ShieldCheck, CheckCircle2, AlertCircle, Store } from 'lucide-react';

export default function ProfileSettings({ apiBase, authUser, organizationName, assignedStores = [], permissions = [], onPasswordChanged }) {
  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [loading, setLoading] = useState(false);
  const [status, setStatus] = useState(null);

  const handleChangePassword = async (e) => {
    e.preventDefault();
    setStatus(null);
    if (newPassword !== confirmPassword) {
      setStatus({ type: 'error', text: 'New password and confirmation do not match.' });
      return;
    }
    setLoading(true);
    try {
      const res = await fetch(`${apiBase}/auth/change-password`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          current_password: currentPassword,
          new_password: newPassword,
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Password change failed');
      setStatus({ type: 'success', text: data.message });
      setCurrentPassword('');
      setNewPassword('');
      setConfirmPassword('');
      if (onPasswordChanged) {
        setTimeout(() => onPasswordChanged(), 1200);
      }
    } catch (err) {
      setStatus({ type: 'error', text: err.message });
    } finally {
      setLoading(false);
    }
  };

  return (
    <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(340px, 1fr))', gap: '20px' }}>
      <div className="card" style={{ marginBottom: 0 }}>
        <div className="card-title" style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
          <User size={18} color="var(--accent)" />
          <span>Employee Account &amp; Scope</span>
        </div>
        <div style={{ display: 'flex', flexDirection: 'column', gap: '10px', fontSize: '0.88rem' }}>
          <div><strong>Full Name:</strong> {authUser?.full_name}</div>
          <div><strong>Email:</strong> {authUser?.email}</div>
          <div><strong>Role:</strong> <span className="badge badge-safe">{authUser?.role}</span></div>
          <div><strong>Organization:</strong> {organizationName || authUser?.organization_id}</div>
          <div>
            <strong>Last Login:</strong>{' '}
            {authUser?.last_login_at ? new Date(authUser.last_login_at).toLocaleString() : 'Current session'}
          </div>
          <div>
            <strong style={{ display: 'flex', alignItems: 'center', gap: '6px', marginBottom: '6px' }}>
              <Store size={14} /> Assigned Stores ({assignedStores.length})
            </strong>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: '6px' }}>
              {assignedStores.length > 0 ? assignedStores.map((s) => (
                <span key={s.id} className="badge" style={{ background: 'var(--bg-secondary)', border: '1px solid var(--border)' }}>
                  {s.name} ({s.store_code})
                </span>
              )) : <span style={{ color: 'var(--text-muted)' }}>Organization-wide</span>}
            </div>
          </div>
          <div style={{ marginTop: '6px' }}>
            <strong style={{ display: 'flex', alignItems: 'center', gap: '6px', marginBottom: '6px' }}>
              <ShieldCheck size={14} /> Active Permissions ({permissions.length})
            </strong>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: '4px', maxHeight: '140px', overflowY: 'auto' }}>
              {permissions.map((p) => (
                <code key={p} style={{ fontSize: '0.7rem', padding: '2px 6px', borderRadius: '4px', background: 'var(--bg-secondary)', border: '1px solid var(--border)' }}>
                  {p}
                </code>
              ))}
            </div>
          </div>
        </div>
      </div>

      <div className="card" style={{ marginBottom: 0 }}>
        <div className="card-title" style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
          <KeyRound size={18} color="var(--accent)" />
          <span>Password &amp; Login Security</span>
        </div>
        {!['STORE_MANAGER', 'RETAILER_ADMIN', 'SUPER_ADMIN'].includes(authUser?.role) ? (
          <div style={{ padding: '14px', borderRadius: '8px', background: 'var(--bg-secondary)', border: '1px solid var(--border)', fontSize: '0.86rem', color: 'var(--text-muted)', lineHeight: 1.5 }}>
            <strong>Managed by Administration:</strong> Only a <strong>Store Manager</strong>, <strong>Retailer Admin</strong>, or <strong>Root Admin</strong> can update or reset your password and login credentials.
          </div>
        ) : (
          <>
        {status && (
          <div style={{
            display: 'flex',
            alignItems: 'center',
            gap: '8px',
            padding: '10px 12px',
            borderRadius: '6px',
            marginBottom: '14px',
            fontSize: '0.84rem',
            background: status.type === 'error' ? 'rgba(220, 38, 38, 0.12)' : 'rgba(16, 185, 129, 0.12)',
            color: status.type === 'error' ? '#ef4444' : '#10b981',
          }}>
            {status.type === 'error' ? <AlertCircle size={16} /> : <CheckCircle2 size={16} />}
            <span>{status.text}</span>
          </div>
        )}
        <form onSubmit={handleChangePassword} style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
          <div>
            <label style={{ display: 'block', fontSize: '0.8rem', marginBottom: '4px' }}>Current Password</label>
            <input
              type="password"
              required
              value={currentPassword}
              onChange={(e) => setCurrentPassword(e.target.value)}
              style={{ width: '100%', padding: '8px 10px', borderRadius: '6px', border: '1px solid var(--border)', background: 'var(--bg-secondary)', color: 'var(--text-main)' }}
            />
          </div>
          <div>
            <label style={{ display: 'block', fontSize: '0.8rem', marginBottom: '4px' }}>New Password (min 6 chars)</label>
            <input
              type="password"
              required
              minLength={6}
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              style={{ width: '100%', padding: '8px 10px', borderRadius: '6px', border: '1px solid var(--border)', background: 'var(--bg-secondary)', color: 'var(--text-main)' }}
            />
          </div>
          <div>
            <label style={{ display: 'block', fontSize: '0.8rem', marginBottom: '4px' }}>Confirm New Password</label>
            <input
              type="password"
              required
              minLength={6}
              value={confirmPassword}
              onChange={(e) => setConfirmPassword(e.target.value)}
              style={{ width: '100%', padding: '8px 10px', borderRadius: '6px', border: '1px solid var(--border)', background: 'var(--bg-secondary)', color: 'var(--text-main)' }}
            />
          </div>
          <button type="submit" disabled={loading} className="btn btn-primary" style={{ marginTop: '4px' }}>
            {loading ? 'Updating Password...' : 'Update Password'}
          </button>
        </form>
          </>
        )}
      </div>
    </div>
  );
}
