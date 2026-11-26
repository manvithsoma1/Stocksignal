"""
Comprehensive Tests for Authentication, RBAC, SaaS Subscriptions, and Audit Logging (Phases 13 & 14).
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from decimal import Decimal
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool
from fastapi import HTTPException

from app.models.core import (
    Base,
    Organization,
    PlatformAuditLog,
    SaaSSubscription,
    Store,
    User,
)
from app.schemas.auth import (
    SaaSSubscriptionUpdateRequest,
    UserCreateRequest,
    UserLoginRequest,
    UserUpdateRequest,
)
from app.services import auth_service
from app.api.auth import (
    create_user as api_create_user,
    get_subscription as api_get_subscription,
    list_audit_logs as api_list_audit_logs,
    list_users as api_list_users,
    login as api_login,
    update_subscription as api_update_subscription,
    update_user as api_update_user,
)


@pytest.fixture
def db_session():
    """Create in-memory SQLite database for auth tests."""
    engine = create_engine(
        "sqlite:///:memory:",
        echo=False,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Organization.__table__.create(bind=engine)
    Store.__table__.create(bind=engine)
    User.__table__.create(bind=engine)
    SaaSSubscription.__table__.create(bind=engine)
    PlatformAuditLog.__table__.create(bind=engine)

    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def setup_auth_environment(db_session: Session):
    org = Organization(name="OmniRetail Global", code="ORG-AUTH")
    db_session.add(org)
    db_session.flush()

    store = Store(organization_id=org.id, store_code="STR-IND-01", name="Indiranagar Flagship")
    db_session.add(store)
    db_session.flush()

    db_session.commit()
    return {"org": org, "store": store}


def test_01_password_hashing_and_verification():
    raw = "SuperSecret#2026"
    hashed = auth_service.hash_password(raw)
    assert ":" in hashed
    assert auth_service.verify_password(raw, hashed) is True
    assert auth_service.verify_password("WrongPassword", hashed) is False


def test_02_create_user_and_enforce_subscription_limits(db_session, setup_auth_environment):
    env = setup_auth_environment
    org_id = env["org"].id

    # Configure sub with max 2 users
    sub = auth_service.get_or_create_subscription(db_session, org_id)
    sub.max_users = 2
    db_session.commit()

    # User 1
    u1 = auth_service.create_user(
        db=db_session,
        req=UserCreateRequest(
            organization_id=org_id,
            email="cashier1@omniretail.com",
            full_name="Ramesh Cashier",
            password="Password@123",
            role="CASHIER",
        ),
    )
    assert u1.email == "cashier1@omniretail.com"
    assert u1.role == "CASHIER"

    # User 2
    u2 = auth_service.create_user(
        db=db_session,
        req=UserCreateRequest(
            organization_id=org_id,
            email="manager1@omniretail.com",
            full_name="Priya Manager",
            password="Password@123",
            role="STORE_MANAGER",
        ),
    )
    assert u2.role == "STORE_MANAGER"

    # User 3 should exceed plan limit
    with pytest.raises(ValueError, match="Subscription limit reached"):
        auth_service.create_user(
            db=db_session,
            req=UserCreateRequest(
                organization_id=org_id,
                email="admin1@omniretail.com",
                full_name="Arun Admin",
                password="Password@123",
                role="RETAILER_ADMIN",
            ),
        )


def test_03_authenticate_user_success_and_failure(db_session, setup_auth_environment):
    env = setup_auth_environment
    org_id = env["org"].id

    auth_service.create_user(
        db=db_session,
        req=UserCreateRequest(
            organization_id=org_id,
            email="login_test@omniretail.com",
            full_name="Login Tester",
            password="ValidPassword@123",
            role="STORE_MANAGER",
        ),
    )

    # Success
    login_res = auth_service.authenticate_user(
        db=db_session,
        email="login_test@omniretail.com",
        password="ValidPassword@123",
        org_id=org_id,
    )
    assert login_res.access_token is not None
    assert login_res.user.email == "login_test@omniretail.com"
    assert login_res.user.role == "STORE_MANAGER"

    # Invalid password
    with pytest.raises(ValueError, match="Invalid email or password"):
        auth_service.authenticate_user(
            db=db_session,
            email="login_test@omniretail.com",
            password="WrongPassword",
            org_id=org_id,
        )

    # Non-existent email
    with pytest.raises(ValueError, match="Invalid email or password"):
        auth_service.authenticate_user(
            db=db_session,
            email="nonexistent@omniretail.com",
            password="ValidPassword@123",
            org_id=org_id,
        )


def test_04_user_update_and_role_management(db_session, setup_auth_environment):
    env = setup_auth_environment
    org_id = env["org"].id

    u = auth_service.create_user(
        db=db_session,
        req=UserCreateRequest(
            organization_id=org_id,
            email="promoted@omniretail.com",
            full_name="Staff Junior",
            password="Password@123",
            role="CASHIER",
        ),
    )

    # Promote to Store Manager
    updated = auth_service.update_user(
        db=db_session,
        org_id=org_id,
        user_id=u.id,
        req=UserUpdateRequest(
            full_name="Staff Senior",
            role="STORE_MANAGER",
        ),
    )
    assert updated.role == "STORE_MANAGER"
    assert updated.full_name == "Staff Senior"


def test_05_saas_subscription_update_and_audit_logging(db_session, setup_auth_environment):
    env = setup_auth_environment
    org_id = env["org"].id

    sub_res = auth_service.update_subscription(
        db=db_session,
        org_id=org_id,
        req=SaaSSubscriptionUpdateRequest(
            plan_name="ENTERPRISE",
            max_stores=20,
            max_users=100,
        ),
    )
    assert sub_res.plan_name == "ENTERPRISE"
    assert sub_res.max_stores == 20
    assert sub_res.max_users == 100

    # Verify audit logs captured
    logs = auth_service.list_audit_logs(db_session, org_id)
    assert len(logs) >= 1
    action_types = [l.action for l in logs]
    assert "SUBSCRIPTION_UPDATED" in action_types


def test_06_api_auth_endpoints_integration(db_session, setup_auth_environment):
    env = setup_auth_environment
    org_id = env["org"].id

    # 1. API Create User
    created = api_create_user(
        payload=UserCreateRequest(
            organization_id=org_id,
            email="api_user@omniretail.com",
            full_name="API User",
            password="SecurePassword@123",
            role="CASHIER",
        ),
        db=db_session,
    )
    assert created.id is not None

    # 2. API Login
    login_res = api_login(
        payload=UserLoginRequest(
            email="api_user@omniretail.com",
            password="SecurePassword@123",
            organization_id=org_id,
        ),
        db=db_session,
    )
    assert login_res.access_token is not None

    # 3. API List Users
    user_list = api_list_users(organization_id=org_id, db=db_session)
    assert user_list.total >= 1

    # 4. API Update User
    up_user = api_update_user(
        user_id=created.id,
        payload=UserUpdateRequest(role="STORE_MANAGER"),
        organization_id=org_id,
        db=db_session,
    )
    assert up_user.role == "STORE_MANAGER"

    # 5. API Get & Update Subscription
    sub_get = api_get_subscription(organization_id=org_id, db=db_session)
    assert sub_get.plan_name is not None

    sub_up = api_update_subscription(
        payload=SaaSSubscriptionUpdateRequest(plan_name="ENTERPRISE"),
        organization_id=org_id,
        db=db_session,
    )
    assert sub_up.plan_name == "ENTERPRISE"

    # 6. API List Audit Logs
    audit_list = api_list_audit_logs(organization_id=org_id, db=db_session)
    assert audit_list.total >= 1
