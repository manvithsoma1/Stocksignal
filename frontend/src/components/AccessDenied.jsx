import React from 'react';
import { ShieldAlert, ArrowLeft } from 'lucide-react';

export default function AccessDenied({ requiredPermissions = [], userRole = '', onGoHome }) {
  return (
    <div className="card" style={{ maxWidth: '560px', margin: '48px auto', padding: '32px', textAlign: 'center' }}>
      <div style={{ display: 'inline-flex', padding: '14px', borderRadius: '50%', background: 'rgba(220, 38, 38, 0.12)', marginBottom: '16px' }}>
        <ShieldAlert size={36} color="#ef4444" />
      </div>
      <h2 style={{ fontSize: '1.35rem', fontWeight: 700, marginBottom: '8px' }}>Access Denied (403)</h2>
      <p style={{ color: 'var(--text-muted)', fontSize: '0.9rem', lineHeight: 1.5, marginBottom: '18px' }}>
        Your current account role (<strong>{userRole || 'Unknown'}</strong>) does not have permission to access this module.
        Please contact your Retailer Administrator if you require elevated access.
      </p>
      {requiredPermissions.length > 0 && (
        <div style={{ fontSize: '0.78rem', color: 'var(--text-muted)', marginBottom: '20px' }}>
          Required permission: <code>{requiredPermissions.join(' or ')}</code>
        </div>
      )}
      {onGoHome && (
        <button className="btn btn-primary" onClick={onGoHome} style={{ display: 'inline-flex', alignItems: 'center', gap: '8px' }}>
          <ArrowLeft size={16} /> Return to Permitted Workspace
        </button>
      )}
    </div>
  );
}
