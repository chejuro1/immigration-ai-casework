# ============================================================
# 1. Load environment variables FIRST
# ============================================================

from dotenv import load_dotenv

load_dotenv()

# ============================================================
# 2. Import application modules
# ============================================================

from fastapi import FastAPI

from app.api.routes.cases import router as cases_router
from app.api.routes.documents import router as documents_router
from app.api.routes.assignments import router as assignments_router
from app.api.routes.approvals import router as approvals_router

# ============================================================
# 3. Initialize FastAPI
# ============================================================

app = FastAPI(
    title="Immigration Case Management API",
    description="API for AI-assisted immigration casework",
    version="0.2.0",
)

# ============================================================
# 4. Register API routes
# ============================================================

app.include_router(cases_router)
app.include_router(documents_router)
app.include_router(assignments_router)
app.include_router(approvals_router)


# ============================================================
# 5. Health check
# ============================================================

@app.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "service": "case-management-api",
        "version": "0.2.0",
    }
