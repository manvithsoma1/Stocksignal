"""
Phase 1 HTTP Security, Authentication, Session, RBAC, and Tenant Isolation Tests.
Uses FastAPI TestClient to verify server-side enforcement on real HTTP routes.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool


@compiles(JSONB, "sqlite")
def _compile_jsonb_sqlite(type_, compiler, **kw):
    return "JSON"

from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models.core import (
    LoginHistory,
    Organization,
    PasswordResetToken,
    PlatformAuditLog,
    SaaSSubscription,
    Store,
    User,
    UserSession,
    UserStoreAssignment,
)
from app.services import auth_service


@pytest.fixture
def http_env():
    engine = create_engine(
        "sqlite:///:memory:",
        echo=False,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)

    db = TestingSessionLocal()
    try:
        org_a = Organization(id=uuid.uuid4(), name="Alpha Retail", code="ALPHA")
        org_b = Organization(id=uuid.uuid4(), name="Beta Retail", code="BETA")
        db.add_all([org_a, org_b])
        db.flush()

        store_a1 = Store(id=uuid.uuid4(), organization_id=org_a.id, store_code="A-01", name="Alpha Store 1")
        store_a2 = Store(id=uuid.uuid4(), organization_id=org_a.id, store_code="A-02", name="Alpha Store 2")
        store_b1 = Store(id=uuid.uuid4(), organization_id=org_b.id, store_code="B-01", name="Beta Store 1")
        db.add_all([store_a1, store_a2, store_b1])
        db.flush()

        pwd = auth_service.hash_password("Secret@123")
        super_admin = User(
            id=uuid.uuid4(),
            organization_id=org_a.id,
            email="root@stocksignal.io",
            username="rootadmin",
            hashed_password=pwd,
            full_name="Root Admin",
            role="SUPER_ADMIN",
            status="ACTIVE",
        )
        retailer_a = User(
            id=uuid.uuid4(),
            organization_id=org_a.id,
            email="admin@alpha.com",
            username="alpha_admin",
            hashed_password=pwd,
            full_name="Alpha Admin",
            role="RETAILER_ADMIN",
            status="ACTIVE",
        )
        manager_a1 = User(
            id=uuid.uuid4(),
            organization_id=org_a.id,
            store_id=store_a1.id,
            email="mgr1@alpha.com",
            username="alpha_mgr1",
            hashed_password=pwd,
            full_name="Alpha Manager 1",
            role="STORE_MANAGER",
            status="ACTIVE",
        )
        cashier_a1 = User(
            id=uuid.uuid4(),
            organization_id=org_a.id,
            store_id=store_a1.id,
            email="cashier1@alpha.com",
            username="alpha_cashier1",
            hashed_password=pwd,
            full_name="Alpha Cashier 1",
            role="CASHIER",
            status="ACTIVE",
        )
        inactive_user = User(
            id=uuid.uuid4(),
            organization_id=org_a.id,
            store_id=store_a1.id,
            email="disabled@alpha.com",
            hashed_password=pwd,
            full_name="Disabled Staff",
            role="CASHIER",
            status="INACTIVE",
        )
        db.add_all([super_admin, retailer_a, manager_a1, cashier_a1, inactive_user])
        db.commit()

        yield {
            "client": client,
            "db": db,
            "org_a": org_a,
            "org_b": org_b,
            "store_a1": store_a1,
            "store_a2": store_a2,
            "store_b1": store_b1,
            "super_admin": super_admin,
            "retailer_a": retailer_a,
            "manager_a1": manager_a1,
            "cashier_a1": cashier_a1,
            "inactive_user": inactive_user,
        }
    finally:
        db.close()
        app.dependency_overrides.clear()


def _login(client: TestClient, identifier: str, password: str = "Secret@123") -> dict:
    res = client.post("/api/v1/auth/login", json={"email": identifier, "password": password})
    assert res.status_code == 200, res.text
    return res.json()


def test_unauthenticated_requests_rejected_401(http_env):
    c = http_env["client"]
    org_a = http_env["org_a"].id
    assert c.get("/api/v1/auth/me").status_code == 401
    assert c.get(f"/api/v1/auth/users?organization_id={org_a}").status_code == 401
    assert c.get(f"/api/v1/auth/stores?organization_id={org_a}").status_code == 401
    assert c.get(f"/api/v1/pos/invoices?organization_id={org_a}").status_code == 401


def test_login_by_username_and_logout_revokes_session(http_env):
    c = http_env["client"]
    data = _login(c, "alpha_cashier1")
    token = data["access_token"]
    assert "pos:access" in data["permissions"]
    assert "users:manage" not in data["permissions"]

    # /me succeeds with valid token
    me_res = c.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me_res.status_code == 200
    assert me_res.json()["user"]["last_login_at"] is not None

    # Logout revokes jti
    out_res = c.post("/api/v1/auth/logout", headers={"Authorization": f"Bearer {token}"})
    assert out_res.status_code == 200

    # Reusing same token after logout must fail with 401
    me_after = c.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me_after.status_code == 401


def test_disabled_user_cannot_login_and_lockout_enforced(http_env):
    c = http_env["client"]
    res_disabled = c.post("/api/v1/auth/login", json={"email": "disabled@alpha.com", "password": "Secret@123"})
    assert res_disabled.status_code == 401
    assert "INACTIVE" in res_disabled.json()["detail"]

    # 5 failed logins lock the account
    for _ in range(5):
        r = c.post("/api/v1/auth/login", json={"email": "cashier1@alpha.com", "password": "WrongPassword"})
        assert r.status_code == 401

    # Even correct password is rejected while locked
    locked_res = c.post("/api/v1/auth/login", json={"email": "cashier1@alpha.com", "password": "Secret@123"})
    assert locked_res.status_code == 401
    assert "locked" in locked_res.json()["detail"].lower()


def test_cashier_rbac_blocks_admin_and_management_endpoints(http_env):
    c = http_env["client"]
    org_a = http_env["org_a"].id
    token = _login(c, "cashier1@alpha.com")["access_token"]
    hdrs = {"Authorization": f"Bearer {token}"}

    # Cashier blocked from user list, user create, subscription, audit logs, recommendation approval
    assert c.get(f"/api/v1/auth/users?organization_id={org_a}", headers=hdrs).status_code == 403
    assert c.patch(f"/api/v1/auth/subscription?organization_id={org_a}", json={"plan_name": "ENTERPRISE"}, headers=hdrs).status_code == 403
    assert c.get(f"/api/v1/auth/audit-logs?organization_id={org_a}", headers=hdrs).status_code == 403
    assert c.post(
        f"/api/v1/decision-support/recommendations/{uuid.uuid4()}/approve",
        json={"organization_id": str(org_a)},
        headers=hdrs,
    ).status_code == 403


def test_store_manager_cannot_escalate_privileges_or_access_unassigned_store(http_env):
    c = http_env["client"]
    org_a = http_env["org_a"].id
    store_a1 = http_env["store_a1"].id
    store_a2 = http_env["store_a2"].id
    token = _login(c, "mgr1@alpha.com")["access_token"]
    hdrs = {"Authorization": f"Bearer {token}"}

    # Privilege escalation: STORE_MANAGER cannot create RETAILER_ADMIN or SUPER_ADMIN
    esc_res = c.post(
        "/api/v1/auth/users",
        json={
            "organization_id": str(org_a),
            "store_id": str(store_a1),
            "email": "rogue@alpha.com",
            "password": "Password@123",
            "full_name": "Rogue Admin",
            "role": "RETAILER_ADMIN",
        },
        headers=hdrs,
    )
    assert esc_res.status_code == 403

    # STORE_MANAGER can create CASHIER in assigned store_a1
    ok_res = c.post(
        "/api/v1/auth/users",
        json={
            "organization_id": str(org_a),
            "store_id": str(store_a1),
            "email": "newcashier@alpha.com",
            "password": "Password@123",
            "full_name": "New Cashier",
            "role": "CASHIER",
        },
        headers=hdrs,
    )
    assert ok_res.status_code == 201

    # STORE_MANAGER cannot access unassigned store_a2 overview
    unassigned_res = c.get(
        f"/api/v1/decision-support/overview?organization_id={org_a}&store_id={store_a2}",
        headers=hdrs,
    )
    assert unassigned_res.status_code == 403


def test_cross_tenant_isolation_blocks_retailer_admin(http_env):
    c = http_env["client"]
    org_b = http_env["org_b"].id
    token = _login(c, "admin@alpha.com")["access_token"]
    hdrs = {"Authorization": f"Bearer {token}"}

    # Alpha Retailer Admin cannot read Beta Org users, stores, or subscription
    assert c.get(f"/api/v1/auth/users?organization_id={org_b}", headers=hdrs).status_code == 403
    assert c.get(f"/api/v1/auth/stores?organization_id={org_b}", headers=hdrs).status_code == 403
    assert c.get(f"/api/v1/auth/subscription?organization_id={org_b}", headers=hdrs).status_code == 403
    assert c.get(f"/api/v1/decision-support/organization-overview?organization_id={org_b}", headers=hdrs).status_code == 403


def test_password_change_and_reset_workflow(http_env):
    c = http_env["client"]
    db = http_env["db"]
    token = _login(c, "admin@alpha.com")["access_token"]
    hdrs = {"Authorization": f"Bearer {token}"}

    # Change password
    chg = c.post(
        "/api/v1/auth/change-password",
        json={"current_password": "Secret@123", "new_password": "NewSecret@456"},
        headers=hdrs,
    )
    assert chg.status_code == 200

    # Old session revoked
    assert c.get("/api/v1/auth/me", headers=hdrs).status_code == 401

    # Login with new password works
    new_token = _login(c, "admin@alpha.com", "NewSecret@456")["access_token"]
    assert c.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {new_token}"}).status_code == 200

    # Password reset token workflow
    raw_reset = auth_service.create_password_reset_token(db, "admin@alpha.com")
    assert raw_reset is not None
    conf = c.post(
        "/api/v1/auth/password-reset/confirm",
        json={"token": raw_reset, "new_password": "ResetSecret@789"},
    )
    assert conf.status_code == 200
    assert _login(c, "admin@alpha.com", "ResetSecret@789")["access_token"] is not None
