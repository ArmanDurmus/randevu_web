from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from backend.routers import auth, booking, procedures, staff
from backend.settings import settings

# Tables are created and changed by Alembic migrations (alembic upgrade head),
# not at startup.
app = FastAPI()

# The frontend is served from a different origin, so the browser needs CORS permission
# to call the API (and to send the Authorization header on admin requests).
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_base_url],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(booking.router)
app.include_router(procedures.router)
app.include_router(staff.router)
