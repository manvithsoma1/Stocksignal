"""
Canonical Role-Based Access Control (RBAC) Permission Matrix for StockSignal.

Defines platform roles, granular permission keys, effective permission resolution,
and privilege-escalation prevention rules shared across backend enforcement and
frontend dynamic navigation.
"""
from __future__ import annotations

from typing import Iterable, Optional

# Canonical role hierarchy (lowest to highest privilege)
ROLE_HIERARCHY = [
    "CASHIER",
    "INVENTORY_EXECUTIVE",
    "PROCUREMENT_EXECUTIVE",
    "SUPERVISOR",
    "STORE_MANAGER",
    "RETAILER_ADMIN",
    "SUPER_ADMIN",
]

VALID_ROLES = set(ROLE_HIERARCHY)

# Granular permission keys
ALL_PERMISSIONS = [
    # Platform / Root Admin
    "platform:view",
    "platform:orgs:manage",
    "platform:plans:manage",
    "platform:billing:view",
    "platform:transactions:view",
    "platform:audit:view",
    "platform:settings:manage",
    # Organization & Store Administration
    "org:view",
    "stores:view",
    "stores:manage",
    "users:view",
    "users:manage",
    "users:manage_store",
    "users:assign_roles",
    "subscription:view",
    "subscription:manage",
    "audit:view",
    "audit:view_store",
    # Catalog, Procurement & Inventory
    "products:view",
    "products:manage",
    "pricing:manage",
    "procurement:view",
    "procurement:manage",
    "grn:view",
    "grn:manage",
    "ledger:view",
    "stock_counts:view",
    "stock_counts:manage",
    "uploads:manage",
    # POS & Returns
    "pos:access",
    "pos:discount",
    "pos:invoices:view_own",
    "pos:invoices:view_store",
    "pos:invoices:view_org",
    "returns:process",
    # Forecasting & Decision Support
    "forecasting:view",
    "perishables:view",
    "recommendations:view",
    "recommendations:view_own",
    "recommendations:approve",
    "recommendations:assign",
    "recommendations:execute",
    "recommendations:verify",
    # Self-service & password governance
    "profile:view",
    "password:manage",
]

ROLE_PERMISSIONS: dict[str, set[str]] = {
    "SUPER_ADMIN": set(ALL_PERMISSIONS),
    "RETAILER_ADMIN": {
        "org:view",
        "stores:view",
        "stores:manage",
        "users:view",
        "users:manage",
        "users:manage_store",
        "users:assign_roles",
        "subscription:view",
        "audit:view",
        "audit:view_store",
        "products:view",
        "products:manage",
        "pricing:manage",
        "procurement:view",
        "procurement:manage",
        "grn:view",
        "grn:manage",
        "ledger:view",
        "stock_counts:view",
        "stock_counts:manage",
        "uploads:manage",
        "pos:access",
        "pos:discount",
        "pos:invoices:view_own",
        "pos:invoices:view_store",
        "pos:invoices:view_org",
        "returns:process",
        "forecasting:view",
        "perishables:view",
        "recommendations:view",
        "recommendations:approve",
        "recommendations:assign",
        "recommendations:execute",
        "recommendations:verify",
        "profile:view",
        "password:manage",
    },
    "STORE_MANAGER": {
        "stores:view",
        "users:view",
        "users:manage_store",
        "audit:view_store",
        "products:view",
        "products:manage",
        "pricing:manage",
        "procurement:view",
        "procurement:manage",
        "grn:view",
        "grn:manage",
        "ledger:view",
        "stock_counts:view",
        "stock_counts:manage",
        "pos:access",
        "pos:discount",
        "pos:invoices:view_own",
        "pos:invoices:view_store",
        "returns:process",
        "forecasting:view",
        "perishables:view",
        "recommendations:view",
        "recommendations:approve",
        "recommendations:assign",
        "recommendations:execute",
        "recommendations:verify",
        "profile:view",
        "password:manage",
    },
    "SUPERVISOR": {
        "stores:view",
        "products:view",
        "products:manage",
        "ledger:view",
        "stock_counts:view",
        "pos:access",
        "pos:discount",
        "pos:invoices:view_own",
        "pos:invoices:view_store",
        "returns:process",
        "perishables:view",
        "recommendations:view",
        "recommendations:execute",
        "profile:view",
    },
    "INVENTORY_EXECUTIVE": {
        "stores:view",
        "products:view",
        "products:manage",
        "grn:view",
        "grn:manage",
        "ledger:view",
        "stock_counts:view",
        "stock_counts:manage",
        "perishables:view",
        "recommendations:view",
        "recommendations:execute",
        "profile:view",
    },
    "PROCUREMENT_EXECUTIVE": {
        "stores:view",
        "products:view",
        "products:manage",
        "procurement:view",
        "procurement:manage",
        "grn:view",
        "grn:manage",
        "forecasting:view",
        "recommendations:view",
        "recommendations:execute",
        "profile:view",
    },
    "CASHIER": {
        "pos:access",
        "pos:invoices:view_own",
        "products:view",
        "products:manage",
        "recommendations:view_own",
        "recommendations:execute",
        "profile:view",
    },
}


def get_effective_permissions(
    role: str,
    custom_permissions: Optional[Iterable[str]] = None,
) -> list[str]:
    """Resolve sorted effective permissions for a role plus optional additive overrides."""
    base = set(ROLE_PERMISSIONS.get(role.upper(), set()))
    if custom_permissions:
        valid_set = set(ALL_PERMISSIONS)
        for perm in custom_permissions:
            if perm in valid_set:
                # Never allow non-SUPER_ADMIN to gain platform:* permissions via custom overrides
                if perm.startswith("platform:") and role.upper() != "SUPER_ADMIN":
                    continue
                base.add(perm)
    return sorted(base)


def has_permission(
    role: str,
    required_permission: str,
    custom_permissions: Optional[Iterable[str]] = None,
) -> bool:
    """Check whether a role/custom-permissions pair includes the required permission."""
    return required_permission in get_effective_permissions(role, custom_permissions)


def can_assign_role(actor_role: str, target_role: str) -> bool:
    """
    Enforce strict privilege-escalation rules:
    - SUPER_ADMIN can assign any role.
    - RETAILER_ADMIN can assign any role except SUPER_ADMIN.
    - STORE_MANAGER can assign store operational roles (CASHIER, INVENTORY_EXECUTIVE,
      PROCUREMENT_EXECUTIVE, SUPERVISOR), never STORE_MANAGER, RETAILER_ADMIN, or SUPER_ADMIN.
    - All other roles cannot assign roles.
    """
    actor = actor_role.upper()
    target = target_role.upper()
    if target not in VALID_ROLES:
        return False
    if actor == "SUPER_ADMIN":
        return True
    if actor == "RETAILER_ADMIN":
        return target != "SUPER_ADMIN"
    if actor == "STORE_MANAGER":
        return target in {"CASHIER", "INVENTORY_EXECUTIVE", "PROCUREMENT_EXECUTIVE", "SUPERVISOR"}
    return False
