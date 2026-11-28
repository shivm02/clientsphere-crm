import hmac
import os
from contextlib import asynccontextmanager
from fastapi import FastAPI, Depends, Header, HTTPException, UploadFile, File, Query
from psycopg_pool import AsyncConnectionPool
from app.lead_processing import LeadScoringConfig, process_csv_leads, LeadImportReport
from app.analytics import compute_sales_intelligence, SalesIntelligenceReport

DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql://cs_app:changeme_dev@postgres:5432/clientsphere")
SERVICE_API_KEY = os.environ.get("SERVICE_API_KEY", "dev_internal_key")
pool: AsyncConnectionPool | None = None


@asynccontextmanager
async def lifespan(_app: FastAPI):
    global pool
    pool = AsyncConnectionPool(conninfo=DATABASE_URL, min_size=2, max_size=10, open=False)
    await pool.open()
    yield
    await pool.close()


app = FastAPI(title="ClientSphere Intelligence Service", version="1.0.0", lifespan=lifespan)


def verify_service_key(x_service_key: str = Header(..., alias="X-Service-Key")) -> None:
    if not hmac.compare_digest(x_service_key, SERVICE_API_KEY):
        raise HTTPException(status_code=401, detail={"code": "UNAUTHORIZED_SERVICE", "message": "Invalid service key."})


@app.get("/health/ready")
async def health_ready():
    if pool is None:
        raise HTTPException(status_code=503, detail="DB not ready")
    async with pool.connection() as conn:
        await conn.execute("SELECT 1")
    return {"status": "ready"}


@app.post("/v1/leads/import-analyze", response_model=LeadImportReport, dependencies=[Depends(verify_service_key)])
async def analyze_lead_csv(organization_id: str = Query(...), file: UploadFile = File(...)):
    raw_bytes = await file.read()
    existing_records = []
    if pool is not None:
        async with pool.connection() as conn:
            cur = await conn.execute("SELECT id::text, first_name, last_name, email, phone_e164, company_name FROM leads WHERE organization_id = %s AND deleted_at IS NULL", (organization_id,))
            existing_records = [{"id": r[0], "first_name": r[1], "last_name": r[2], "email": r[3], "phone_e164": r[4], "company_name": r[5]} for r in await cur.fetchall()]
    return process_csv_leads(raw_bytes, existing_records, LeadScoringConfig())


@app.get("/v1/analytics/sales-intelligence", response_model=SalesIntelligenceReport, dependencies=[Depends(verify_service_key)])
async def sales_intelligence(organization_id: str = Query(...), lookback_days: int = Query(90, ge=7, le=365)):
    async with pool.connection() as conn:
        return await compute_sales_intelligence(conn, organization_id, lookback_days)
