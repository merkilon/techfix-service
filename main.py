import hashlib
import hmac
import os
import re
import secrets
import time
from datetime import datetime, timezone
from typing import Optional

from fastapi import Depends, FastAPI, Header, HTTPException, status
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import Column, DateTime, Integer, String, create_engine, inspect, text
from sqlalchemy.orm import Session, declarative_base, sessionmaker

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./techfix.db")
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)

ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "admin2026")
SECRET_KEY = os.getenv("SECRET_KEY", f"techfix-secret-{ADMIN_PASSWORD}")

if DATABASE_URL.startswith("sqlite"):
    engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
else:
    engine = create_engine(DATABASE_URL, pool_pre_ping=True)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

ALLOWED_STATUSES = [
    "Прийнято в роботу",
    "Діагностика",
    "В ремонті",
    "Готово до видачі",
]


def normalize_ua_phone(raw: str) -> Optional[str]:
    cleaned = re.sub(r"[\s\-\(\)]", "", raw.strip())
    if not re.match(r"^\+?3?8?0\d{9}$", cleaned):
        return None
    if cleaned.startswith("0"):
        return "+38" + cleaned
    if cleaned.startswith("380"):
        return "+" + cleaned
    return cleaned


class OrderModel(Base):
    __tablename__ = "orders"

    id = Column(Integer, primary_key=True, index=True)
    track_code = Column(String(20), unique=True, index=True, nullable=False)
    client_name = Column(String(100), nullable=False)
    phone = Column(String(25), index=True, nullable=False)
    device_type = Column(String(80), nullable=False)
    issue = Column(String(500), nullable=False)
    estimated_price = Column(String(80), default="За результатами діагностики")
    status = Column(String(50), default="Прийнято в роботу", nullable=False)
    admin_comment = Column(String(600), default="", nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class B2BRequestModel(Base):
    __tablename__ = "b2b_requests"

    id = Column(Integer, primary_key=True, index=True)
    company_name = Column(String(120), nullable=False)
    contact_person = Column(String(100), nullable=False)
    contact_info = Column(String(120), nullable=False)
    cooperation_type = Column(String(100), nullable=False)
    details = Column(String(600), nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


Base.metadata.create_all(bind=engine)


def ensure_schema():
    inspector = inspect(engine)
    if "orders" in inspector.get_table_names():
        columns = [col["name"] for col in inspector.get_columns("orders")]
        if "admin_comment" not in columns:
            with engine.begin() as conn:
                conn.execute(text("ALTER TABLE orders ADD COLUMN admin_comment VARCHAR(600) DEFAULT ''"))


ensure_schema()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def seed_initial_data():
    db = SessionLocal()
    try:
        if db.query(OrderModel).count() == 0:
            demo_orders = [
                OrderModel(
                    track_code="TF-101",
                    client_name="Олександр Коваленко",
                    phone="+380671112233",
                    device_type="Ноутбук",
                    issue="Заміна термопасти Arctic MX-4, чистка системи охолодження та заміна кулера",
                    estimated_price="950 грн",
                    status="Готово до видачі",
                    admin_comment="Система охолодження очищена, температура під навантаженням знизилась на 18°C. Можна забирати.",
                ),
                OrderModel(
                    track_code="TF-102",
                    client_name="Ірина Мельник",
                    phone="+380504445566",
                    device_type="Мережеве обладнання",
                    issue="Налаштування маршрутизатора MikroTik, DHCP та резервного каналу",
                    estimated_price="1200 грн",
                    status="В ремонті",
                    admin_comment="Конфігурацію збережено, тестуємо автоматичне перемикання каналів.",
                ),
                OrderModel(
                    track_code="TF-103",
                    client_name="Дмитро Савченко",
                    phone="+380937778899",
                    device_type="ПК / Робоча станція",
                    issue="Не вмикається після стрибка напруги, перевірка блоку живлення",
                    estimated_price="від 600 грн",
                    status="Діагностика",
                    admin_comment="Перевіряємо ланцюги живлення материнської плати та БЖ.",
                ),
            ]
            db.add_all(demo_orders)
            db.commit()
    finally:
        db.close()


seed_initial_data()


class OrderCreate(BaseModel):
    client_name: str = Field(..., min_length=2, max_length=100)
    phone: str = Field(..., min_length=10, max_length=25)
    device_type: str = Field(..., min_length=2, max_length=80)
    issue: str = Field(..., min_length=5, max_length=500)
    estimated_price: Optional[str] = Field(default="За результатами діагностики", max_length=80)

    @field_validator("client_name", "device_type", "issue")
    @classmethod
    def strip_text(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Поле не може бути порожнім")
        return cleaned

    @field_validator("phone")
    @classmethod
    def validate_ua_phone(cls, v: str) -> str:
        normalized = normalize_ua_phone(v)
        if not normalized:
            raise ValueError("Введіть коректний номер телефону (формат +380XXXXXXXXX або 0XXXXXXXXX)")
        return normalized


class OrderUpdate(BaseModel):
    status: Optional[str] = None
    issue: Optional[str] = Field(default=None, min_length=3, max_length=500)
    estimated_price: Optional[str] = Field(default=None, min_length=1, max_length=80)
    admin_comment: Optional[str] = Field(default=None, max_length=600)

    @field_validator("status")
    @classmethod
    def validate_status(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and v not in ALLOWED_STATUSES:
            raise ValueError("Неприпустимий статус замовлення")
        return v

    @field_validator("issue", "estimated_price")
    @classmethod
    def not_blank_optional(cls, v: Optional[str]) -> Optional[str]:
        if v is not None:
            cleaned = v.strip()
            if not cleaned:
                raise ValueError("Поле не може бути порожнім")
            return cleaned
        return v

    @field_validator("admin_comment")
    @classmethod
    def clean_comment(cls, v: Optional[str]) -> Optional[str]:
        if v is not None:
            return v.strip()
        return v


class B2BCreate(BaseModel):
    company_name: str = Field(..., min_length=2, max_length=120)
    contact_person: str = Field(..., min_length=2, max_length=100)
    contact_info: str = Field(..., min_length=5, max_length=120)
    cooperation_type: str = Field(..., min_length=2, max_length=100)
    details: str = Field(..., min_length=5, max_length=600)

    @field_validator("company_name", "contact_person", "cooperation_type", "details")
    @classmethod
    def not_blank(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Поле не може бути порожнім")
        return cleaned

    @field_validator("contact_info")
    @classmethod
    def validate_contact_info(cls, v: str) -> str:
        cleaned = v.strip()
        email_pattern = r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$"
        if re.match(email_pattern, cleaned):
            return cleaned.lower()

        normalized_phone = normalize_ua_phone(cleaned)
        if normalized_phone:
            return normalized_phone

        raise ValueError("Введіть коректний Email або номер телефону (0XXXXXXXXX)")


class AdminLoginRequest(BaseModel):
    password: str = Field(..., min_length=1)


def create_admin_token() -> str:
    expires = str(int(time.time()) + 60 * 60 * 12)
    signature = hmac.new(SECRET_KEY.encode(), expires.encode(), hashlib.sha256).hexdigest()
    return f"{expires}.{signature}"


def verify_admin_token(authorization: Optional[str] = Header(default=None)):
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Потрібна авторизація адміністратора")
    token = authorization.split(" ", 1)[1]
    try:
        expires_str, signature = token.split(".", 1)
        if int(expires_str) < int(time.time()):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Термін дії сесії вичерпано")
        expected_sig = hmac.new(SECRET_KEY.encode(), expires_str.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(signature, expected_sig):
            raise ValueError("Invalid signature")
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Недійсний токен доступу")


def serialize_public_order(order: OrderModel) -> dict:
    return {
        "track_code": order.track_code,
        "client_name": order.client_name,
        "device_type": order.device_type,
        "issue": order.issue,
        "estimated_price": order.estimated_price,
        "status": order.status,
        "admin_comment": order.admin_comment or "",
        "created_at": order.created_at.isoformat(),
    }


app = FastAPI(title="TechFix Service Center API", version="1.3.0")

if os.path.isdir("static"):
    app.mount("/static", StaticFiles(directory="static"), name="static")


@app.get("/", include_in_schema=False)
def serve_frontend():
    return FileResponse("static/index.html")


@app.get("/api/health")
def health_check():
    return {"status": "ok", "db": "postgresql" if not DATABASE_URL.startswith("sqlite") else "sqlite"}


@app.post("/api/orders", status_code=status.HTTP_201_CREATED)
def create_order(payload: OrderCreate, db: Session = Depends(get_db)):
    new_order = OrderModel(
        track_code=f"TMP-{secrets.token_hex(4)}",
        client_name=payload.client_name,
        phone=payload.phone,
        device_type=payload.device_type,
        issue=payload.issue,
        estimated_price=payload.estimated_price or "За результатами діагностики",
        status="Прийнято в роботу",
        admin_comment="",
    )
    db.add(new_order)
    db.flush()
    new_order.track_code = f"TF-{100 + new_order.id}"
    db.commit()
    db.refresh(new_order)
    res = serialize_public_order(new_order)
    res["id"] = new_order.id
    return res


@app.get("/api/orders/lookup")
def lookup_orders(query: str, db: Session = Depends(get_db)):
    raw = query.strip()
    if not raw:
        raise HTTPException(status_code=400, detail="Введіть трек-код або номер телефону")

    normalized_phone = normalize_ua_phone(raw)
    if normalized_phone:
        orders = (
            db.query(OrderModel)
            .filter(OrderModel.phone == normalized_phone)
            .order_by(OrderModel.id.desc())
            .all()
        )
        if not orders:
            raise HTTPException(status_code=404, detail="Заявок за цим номером телефону не знайдено")
        return {
            "search_type": "phone",
            "orders": [serialize_public_order(o) for o in orders],
        }

    normalized_code = raw.upper()
    order = db.query(OrderModel).filter(OrderModel.track_code == normalized_code).first()
    if not order:
        raise HTTPException(
            status_code=404,
            detail=f"Замовлення «{normalized_code}» не знайдено. Перевірте код або введіть номер телефону (0XXXXXXXXX).",
        )
    return {
        "search_type": "track_code",
        "orders": [serialize_public_order(order)],
    }


@app.get("/api/orders/{track_code}")
def get_order_by_track(track_code: str, db: Session = Depends(get_db)):
    normalized = track_code.strip().upper()
    order = db.query(OrderModel).filter(OrderModel.track_code == normalized).first()
    if not order:
        raise HTTPException(status_code=404, detail=f"Замовлення з кодом {normalized} не знайдено")
    return serialize_public_order(order)


@app.post("/api/b2b", status_code=status.HTTP_201_CREATED)
def create_b2b_request(payload: B2BCreate, db: Session = Depends(get_db)):
    item = B2BRequestModel(
        company_name=payload.company_name,
        contact_person=payload.contact_person,
        contact_info=payload.contact_info,
        cooperation_type=payload.cooperation_type,
        details=payload.details,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return {"id": item.id, "message": "Запит на співпрацю успішно зареєстровано"}


@app.post("/api/admin/login")
def admin_login(payload: AdminLoginRequest):
    if not secrets.compare_digest(payload.password, ADMIN_PASSWORD):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Невірний пароль адміністратора")
    return {"token": create_admin_token()}


@app.get("/api/admin/orders", dependencies=[Depends(verify_admin_token)])
def admin_list_orders(db: Session = Depends(get_db)):
    orders = db.query(OrderModel).order_by(OrderModel.id.desc()).all()
    return [
        {
            "id": o.id,
            "track_code": o.track_code,
            "client_name": o.client_name,
            "phone": o.phone,
            "device_type": o.device_type,
            "issue": o.issue,
            "estimated_price": o.estimated_price,
            "status": o.status,
            "admin_comment": o.admin_comment or "",
            "created_at": o.created_at.isoformat(),
        }
        for o in orders
    ]


@app.patch("/api/admin/orders/{track_code}", dependencies=[Depends(verify_admin_token)])
def admin_update_order(track_code: str, payload: OrderUpdate, db: Session = Depends(get_db)):
    normalized = track_code.strip().upper()
    order = db.query(OrderModel).filter(OrderModel.track_code == normalized).first()
    if not order:
        raise HTTPException(status_code=404, detail="Замовлення не знайдено")

    if payload.status is not None:
        order.status = payload.status
    if payload.issue is not None:
        order.issue = payload.issue
    if payload.estimated_price is not None:
        order.estimated_price = payload.estimated_price
    if payload.admin_comment is not None:
        order.admin_comment = payload.admin_comment

    db.commit()
    db.refresh(order)
    return {
        "track_code": order.track_code,
        "status": order.status,
        "issue": order.issue,
        "estimated_price": order.estimated_price,
        "admin_comment": order.admin_comment or "",
    }


@app.delete("/api/admin/orders/{track_code}", dependencies=[Depends(verify_admin_token)])
def admin_delete_order(track_code: str, db: Session = Depends(get_db)):
    normalized = track_code.strip().upper()
    order = db.query(OrderModel).filter(OrderModel.track_code == normalized).first()
    if not order:
        raise HTTPException(status_code=404, detail="Замовлення не знайдено")
    db.delete(order)
    db.commit()
    return {"deleted": normalized}


@app.get("/api/admin/b2b", dependencies=[Depends(verify_admin_token)])
def admin_list_b2b(db: Session = Depends(get_db)):
    items = db.query(B2BRequestModel).order_by(B2BRequestModel.id.desc()).all()
    return [
        {
            "id": b.id,
            "company_name": b.company_name,
            "contact_person": b.contact_person,
            "contact_info": b.contact_info,
            "cooperation_type": b.cooperation_type,
            "details": b.details,
            "created_at": b.created_at.isoformat(),
        }
        for b in items
    ]


@app.delete("/api/admin/b2b/{b2b_id}", dependencies=[Depends(verify_admin_token)])
def admin_delete_b2b(b2b_id: int, db: Session = Depends(get_db)):
    item = db.query(B2BRequestModel).filter(B2BRequestModel.id == b2b_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="B2B-запит не знайдено")
    db.delete(item)
    db.commit()
    return {"deleted": b2b_id}
