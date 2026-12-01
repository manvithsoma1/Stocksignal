StockSignal
AI-Assisted Retail Inventory Integrity & Decision-Support Platform

StockSignal is a multi-tenant retail inventory management and decision-support application designed for supermarkets and multi-branch retail businesses. It connects product and barcode management, procurement, goods receiving, POS billing, returns, physical stock audits, inventory reconciliation, perishable-batch monitoring, and demand forecasting in one platform.

Live application: https://stocksignal-steel.vercel.app

Table of Contents
- Overview
- Problem Statement
- Key Features
- Application Workflow
- Technology Stack
- System Architecture
- Core Logic
- Security
- Project Structure
- Local Setup
- Testing
- Deployment
- Current Limitations
- Future Enhancements
- License
Overview
StockSignal helps retail teams maintain reliable stock records and act on operational inventory signals. Rather than relying only on manually updated stock quantities, the application records stock changes as auditable inventory movements and derives balances from ledger postings.

The platform supports organization-level and store-level operations with role-based access for platform administrators, retailer administrators, store managers, and operational staff.
Problem Statement
Retail businesses can experience inventory discrepancies when stock is updated through isolated or manually edited quantity records. Disconnected purchasing, receiving, sales, returns, and stock-count workflows make it difficult to trace stock changes and reconcile balances. Perishable products also require batch-level expiry visibility so that stock approaching expiry can be prioritized.

StockSignal addresses these challenges by connecting retail workflows through a traceable inventory ledger and providing expiry-risk and demand-forecasting information to support store-level decisions.
Key Features
Organization and Store Management
- Multi-tenant organization and branch management.
- Seven-tier role-based access control.
- Store-scoped operational access.
- Subscription and platform administration.
Product Catalogue and Barcodes
- Product and SKU management.
- Multiple barcodes per product.
- Store-specific product mapping.
- Store-level selling-price overrides and reorder levels.
Inventory Ledger
- Append-only inventory movement records.
- Bucket-based quantity postings.
- Stock balance calculation from signed quantity changes.
- Adjustments, transfers, reversals, alerts, and reconciliation.
- Idempotency support to help prevent duplicate postings.
Procurement and Goods Receipt
- Supplier management.
- Purchase-order lifecycle management.
- Goods Receipt Note (GRN) creation and receiving.
- Batch creation and inventory receipt posting.
Point of Sale (POS)
- Barcode-based product lookup.
- USB HID barcode scanner support.
- Mobile camera barcode scanning.
- Cart validation and checkout.
- Invoice creation and retrieval.
- Store-specific price and sellable-stock validation.
Returns and Physical Stock Audits
- Invoice lookup and return processing.
- Sellable and unsellable return classification.
- Stock-count sessions and barcode-assisted counting.
- Variance review and authorized adjustment commit.
Perishable Inventory Monitoring
- Batch-level expiry tracking.
- First-Expiry-First-Out (FEFO) allocation during checkout.
- Expiry-risk tiers:
  - SAFE
  - WATCH — 7 to 14 days
  - CRITICAL — 7 days or fewer
  - EXPIRED
- Markdown-review recommendations for stock requiring attention.
Demand Forecasting and Decision Support
- LightGBM-based demand forecasting.
- 14-day forward forecast horizon in the application.
- Reorder-level and stockout signals.
- Recommendation workflow for approval, rejection, assignment, execution, and verification.
Bulk Data Ingestion
- CSV and Excel file ingestion.
- Upload preview and validation.
- SHA-256 file hashing to help prevent identical file uploads.
Application Workflow
1. Organization setup: A platform administrator onboards a retail organization.
2. Store setup: The retailer administrator creates stores and assigns staff roles.
3. Product setup: Products, barcodes, store mappings, prices, and reorder levels are configured.
4. Procurement: Staff create and process purchase orders.
5. Goods receiving: Received products are recorded through GRNs and associated batches.
6. Inventory posting: Receipt quantities are recorded as inventory movements and bucket postings.
7. POS billing: Cashiers scan products, validate the cart, and complete checkout.
8. Stock deduction: Sold quantities are deducted from eligible batches using FEFO allocation.
9. Returns and audits: Returns and physical stock counts create traceable inventory updates.
10. Decision support: Managers review expiry alerts, forecasts, replenishment signals, and recommendations.
Technology Stack
Layer	Technologies
Frontend	React 19, Vite 8, JavaScript
UI icons	lucide-react
Barcode scanning	@zxing/browser
Backend	Python 3.12, FastAPI, Uvicorn
API validation	Pydantic
ORM	SQLAlchemy 2
Database migrations	Alembic
Database	PostgreSQL 15 / Neon Serverless PostgreSQL
Data processing	Pandas, NumPy, OpenPyXL
Machine learning	LightGBM
Backend testing	Pytest, HTTPX
Frontend hosting	Vercel
Backend hosting configuration	Render Docker Web Service


Confirm dependency versions against the current project configuration before publishing.
System Architecture
StockSignal follows a three-tier architecture:
                       USERS
                         |
                         v
             React Frontend (Vite SPA)
                         |
                    REST API Calls
                         |
                         v
                  FastAPI Backend
                         |
           +-------------+-------------+
           |             |             |
           v             v             v
       API Routers    Services     Security / RBAC
           |             |             |
           +-------------+-------------+
                         |
                         v
                   SQLAlchemy ORM
                         |
                         v
                    PostgreSQL
                         |
                  Alembic Migrations
Main Backend Responsibilities
- Authentication and authorization.
- Organization and store scope enforcement.
- Product and barcode operations.
- Inventory ledger transactions.
- Procurement, GRN, POS, returns, and stock counts.
- Forecasting, perishable-risk analysis, and recommendations.
- Data ingestion and audit logging.
Main Frontend Workspaces
- POS workspace.
- Product catalogue.
- Procurement workspace.
- GRN workspace.
- Returns workspace.
- Stock-count workspace.
- Unified inventory ledger.
- Retailer administration.
- Platform/root administration.
- Overview, forecasting, perishable-risk, and decision-support views.
Core Logic
Ledger-Based Stock Calculation
Stock balances are derived by aggregating signed quantity changes in inventory movement postings. The system records movements rather than relying only on directly edited stock counters.

Illustrative example:
Goods receipt        +10 SELLABLE
Customer sale         -2 SELLABLE
Physical adjustment  -1 SELLABLE
---------------------------------
Derived balance        7 SELLABLE
This example explains the calculation and is not a measured production result.
FEFO Allocation
FEFO means First-Expiry-First-Out. During checkout, eligible batches are prioritized by earliest expiry date so that the batch expiring soonest is consumed first.
Recommendation Priorities
The rule-based recommendation engine uses signals such as expiry risk, reorder-level breaches, and stockout indicators. Its priority order is:
1. PHYSICAL_COUNT
2. MARKDOWN_REVIEW
3. REPLENISH
4. INVESTIGATE
5. MONITOR
6. NO_ACTION
Recommendations are designed for review and action by authorized staff.
Security
The codebase includes:
- PBKDF2-HMAC-SHA256 password hashing with per-user salt.
- HMAC-SHA256 signed authentication tokens.
- Server-side session records and session revocation.
- Account lockout after repeated failed login attempts.
- Role-based permission checks.
- Organization-level and store-level access enforcement.
- Audit records for selected administrative and authentication events.
Keep credentials, tokens, database URLs, and private keys in environment variables. Never commit secrets or production customer data to the repository.
Project Structure
Simplified project structure (refer to the repository for the exact current tree):
StockSignal/
|
+-- backend/
|   +-- app/
|   |   +-- api/              # FastAPI routers and endpoints
|   |   +-- core/             # Configuration, permissions, security
|   |   +-- models/           # SQLAlchemy database models
|   |   +-- schemas/          # Request and response schemas
|   |   +-- services/         # Business logic and domain services
|   |   |   +-- forecasting/  # Forecasting pipelines and inference
|   |   +-- main.py           # FastAPI application entry point
|   +-- migrations/           # Alembic migrations
|   +-- tests/                # Backend test suites
|   +-- requirements.txt
|   +-- Dockerfile
|
+-- frontend/
|   +-- src/
|   |   +-- components/       # React workspaces and UI components
|   |   +-- utils/            # Frontend utilities
|   |   +-- App.jsx
|   +-- package.json
|   +-- vercel.json
|
+-- render.yaml
+-- README.md
Local Setup
Prerequisites
- Python 3.12
- Node.js and npm compatible with the project
- PostgreSQL 15 or an accessible PostgreSQL-compatible database
- Git
1. Clone the Repository
git clone <YOUR_GITHUB_REPOSITORY_URL>
cd StockSignal
Replace the placeholder with your actual repository URL.
2. Set Up the Backend
cd backend
python -m venv .venv
Activate the virtual environment.

Windows PowerShell
.venv\Scripts\Activate.ps1
macOS / Linux
source .venv/bin/activate
Install dependencies:
pip install -r requirements.txt
3. Configure Environment Variables
Create the backend environment file using the exact variable names expected by the application configuration.

Example only:
DATABASE_URL=postgresql+psycopg://USER:PASSWORD@HOST:5432/DATABASE
AUTH_SECRET=REPLACE_WITH_A_LONG_RANDOM_SECRET
Use your own secure values. Do not commit .env files.
4. Apply Database Migrations
From the backend directory:
alembic upgrade head
5. Start the Backend
If the configured FastAPI entry point is app.main:app, run:
uvicorn app.main:app --reload
The health endpoint is available at:
/health
6. Set Up and Start the Frontend
Open a second terminal:
cd frontend
npm install
npm run dev
Open the local URL printed by Vite.

Check the repository README, configuration, and deployment files for the exact environment variable names, scripts, and startup commands used by your current checkout.
Testing
Run backend tests from the backend directory:
pytest -v
Run a specific test module:
pytest -v tests/test_pos_billing.py
Build the frontend:
cd frontend
npm run build
Previously recorded project checks included:
- 16 authentication/RBAC tests passed in selected test modules.
- 28 POS/scanner tests passed in selected test modules.
- Frontend production build completed with 2,313 modules and no reported build errors.
These are selected recorded results, not a claim that every test in the complete suite has passed.
Deployment
Frontend
The frontend is deployed on Vercel:

Live application: https://stocksignal-steel.vercel.app
Backend
The backend includes a Dockerfile and Render deployment configuration. Configure the production database connection, authentication secret, CORS/origin settings, and other required environment variables in the hosting provider.
Database
The application uses PostgreSQL. The project configuration identifies PostgreSQL 15 for local development and Neon Serverless PostgreSQL as a cloud database option.
Current Limitations
- Mobile camera scanning requires HTTPS in production or localhost during local development.
- Live payment-provider webhook verification is not yet implemented; payment references are recorded within the application.
- Automated frontend end-to-end tests for camera streams are not yet configured.
- Remote mobile-to-laptop POS scanner synchronization is planned but not implemented.
- Forecast accuracy and business impact must be evaluated using documented datasets and real retailer validation before making performance claims.
Future Enhancements
- Remote mobile-to-laptop barcode scanner synchronization using WebSockets or Server-Sent Events.
- Payment gateway integration with verified payment webhooks.
- Scheduled LightGBM model retraining using validated operational data.
- Offline-first POS support with local queueing and synchronization.
- Automated frontend end-to-end testing using Playwright.
- Forecast evaluation using documented baselines and error metrics.
- Retailer pilot validation and operational feedback.
License
No license information was supplied when this README was prepared. Add a LICENSE file and update this section before allowing reuse or redistribution.
StockSignal — Making retail inventory more traceable, connected, and actionable.
