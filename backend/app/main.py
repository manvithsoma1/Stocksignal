from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from app.db.session import engine
from app.api.inventory import router as inventory_router
from app.api.decision_support import router as decision_support_router
from app.api.uploads import router as uploads_router
from app.api.products import router as products_router
from app.api.procurement import router as procurement_router
from app.api.grn import router as grn_router
from app.api.pos import router as pos_router
from app.api.returns import router as returns_router
from app.api.stock_counts import router as stock_counts_router
from app.api.auth import router as auth_router
from app.api.platform import router as platform_router

app = FastAPI(title="StockSignal API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(inventory_router)
app.include_router(decision_support_router)
app.include_router(uploads_router)
app.include_router(products_router)
app.include_router(procurement_router)
app.include_router(grn_router)
app.include_router(pos_router)
app.include_router(returns_router)
app.include_router(stock_counts_router)
app.include_router(auth_router)
app.include_router(platform_router)

@app.get("/")
def root():
    return {"service": "StockSignal API", "status": "running"}

@app.get("/health")
def health():
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))
    return {"status": "healthy", "database": "connected"}

