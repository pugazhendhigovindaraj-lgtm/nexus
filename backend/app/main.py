from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.core.security import hash_password
from app.database.session import Base, engine, SessionLocal
from app.models.entities import User
from app.api.routes import auth, nexus


def seed_demo_users():
    db = SessionLocal()
    try:
        defaults = [
            ("admin", "NEXUS Administrator", "admin@zorvique.demo", "NexusAdmin@2026", "Administrator"),
            ("investigator", "Lead Fraud Investigator", "investigator@zorvique.demo", "NexusInv@2026", "Investigator"),
            ("analyst", "Risk Intelligence Analyst", "analyst@zorvique.demo", "NexusAna@2026", "Analyst"),
        ]
        for username, full_name, email, pwd, role in defaults:
            if not db.query(User).filter(User.username == username).first():
                db.add(User(
                    username=username,
                    full_name=full_name,
                    email=email,
                    hashed_password=hash_password(pwd),
                    role=role,
                ))
        db.commit()
    finally:
        db.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    seed_demo_users()
    yield


app = FastAPI(title=settings.APP_NAME, version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(nexus.router)


@app.get("/api/health")
def health():
    return {"status": "ok", "platform": "NEXUS", "provider": "Zorvique Technologies"}
