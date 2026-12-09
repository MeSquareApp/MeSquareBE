# The following file was generated with the assistance of VT ARC LLM: GLM-5.3-thinking-high.
# FastAPI application: CORS, rate limiting, lifespan cleanup, and registration of all API routers.

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from app.api.routes.chat import router as chat_router
from app.api.routes.health import router as health_router
from app.api.routes.patient import router as patient_router  # Import the patient router
from app.api.routes.physician import router as physician_router # Import the physician router
from app.api.routes.users import router as users_router  # Import the user onboarding router
from app.api.routes.lab_results_bio_extract import router as extract_biomarkers_from_lab_results
from app.api.routes.vitals_bio_extract import router as extract_vitals_from_visit_summary
from app.core.config import settings
from app.core.db import engine
from app.core.rate_limit import limiter

@asynccontextmanager
async def lifespan(app: FastAPI):
    yield
    await engine.dispose()


app = FastAPI(lifespan=lifespan)

# In-memory rate limiting (see app/core/rate_limit.py for the caveats).
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register the routers to the application
app.include_router(health_router)
app.include_router(patient_router)  
app.include_router(physician_router)
app.include_router(users_router)
app.include_router(extract_biomarkers_from_lab_results)
app.include_router(extract_vitals_from_visit_summary)
app.include_router(chat_router)


@app.get("/")
async def root():
    return {"message": "Hello World"}