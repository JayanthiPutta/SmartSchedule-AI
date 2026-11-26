import os
from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select
from .auth import hash_password
from .database import Base, DATABASE_URL, SessionLocal, engine
from .models import User
from .routers import auth as auth_routes, data as data_routes, resources, timetable
from .seed import is_first_run, load_college_data

app = FastAPI(title="SmartSchedule AI", version="3.0.0")
app.add_middleware(CORSMiddleware, allow_origins=os.getenv("CORS_ORIGINS", "http://localhost:5173").split(","),
                   allow_methods=["*"], allow_headers=["*"])

api = APIRouter(prefix="/api")
api.include_router(auth_routes.router)
api.include_router(auth_routes.users_router)
api.include_router(resources.router)
api.include_router(timetable.router)
api.include_router(timetable.analytics_router)
api.include_router(data_routes.router)
app.include_router(api)


@app.on_event("startup")
def startup():
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        if is_first_run(db):                       # a brand new database starts with the college's data
            load_college_data(db)
        if not db.scalar(select(User).where(User.role == "admin")):
            db.add(User(username=os.getenv("ADMIN_USERNAME", "admin"), full_name="Administrator", role="admin",
                        password_hash=hash_password(os.getenv("ADMIN_PASSWORD", "admin123"))))
            db.commit()
    print(f"SmartSchedule AI is using the database: {DATABASE_URL}")


@app.get("/api/health")
def health():
    return {"status": "ok"}
