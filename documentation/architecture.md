# NEXUS Architecture

## High-Level Layers
1. **Presentation Layer (`frontend/`)** — React + TypeScript SPA with 9 dedicated modules, Cytoscape.js interactive network explorer, and Recharts analytics. No detection logic lives in React components.
2. **API Layer (`backend/app/api/`)** — FastAPI REST endpoints with JWT auth, RBAC (`Administrator`, `Investigator`, `Analyst`), input validation, and audit logging.
3. **Intelligence Engines (`backend/app/engines/`)**
   - `graphtwin/`: Deterministic synthetic banking environment & transaction generator.
   - `traceweave/`: NetworkX directed graph traversal, cycle-aware forward/reverse tracing, split/convergence & velocity analysis.
   - `merchantshield/`: Expected vs. observed merchant behavioural deviation & Legitimate Hub Protection Score.
   - `risk_engine/`: Unified explainable risk scorer and evaluation harness (precision, recall, FPR, confusion matrix).
4. **Data Layer (`backend/app/models/`, `backend/app/database/`)** — SQLAlchemy ORM with 13 normalized tables, SQLite-ready for prototype and PostgreSQL-ready for enterprise deployment.
