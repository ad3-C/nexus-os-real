import os
import random
import razorpay
import hmac
import hashlib
import pyotp
import qrcode
import bcrypt
import base64
import io
from datetime import datetime, timedelta
from typing import Optional
from fastapi import FastAPI, HTTPException, Request, Header
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy import create_engine, Column, Integer, String, Float, DateTime, Text, Boolean
from sqlalchemy.orm import declarative_base, sessionmaker
from jose import jwt

# --- CONFIG ---
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./nexus.db")
connect_args = {"check_same_thread": False} if "sqlite" in DATABASE_URL else {}
SECRET_KEY = os.getenv("SECRET_KEY", "nexus-os-secret-key-2026-change-me")
ALGORITHM = "HS256"
TOKEN_EXPIRE_HOURS = 24

engine = create_engine(DATABASE_URL, connect_args=connect_args)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

# --- RAZORPAY ---
RAZORPAY_KEY_ID = os.getenv("RAZORPAY_KEY_ID", "")
RAZORPAY_KEY_SECRET = os.getenv("RAZORPAY_KEY_SECRET", "")
RAZORPAY_WEBHOOK_SECRET = os.getenv("RAZORPAY_WEBHOOK_SECRET", "")
razorpay_client = razorpay.Client(auth=(RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET)) if RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET else None

# --- DATABASE MODELS ---
class Admin(Base):
    __tablename__ = "admins"
    id = Column(Integer, primary_key=True)
    username = Column(String, unique=True)
    email = Column(String, unique=True)
    password_hash = Column(String)
    totp_secret = Column(String, nullable=True)
    totp_enabled = Column(Boolean, default=False)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    last_login = Column(DateTime, nullable=True)

class Settlement(Base):
    __tablename__ = "settlements"
    id = Column(Integer, primary_key=True)
    total_generated = Column(Float, default=0.0)
    total_received = Column(Float, default=0.0)
    settled = Column(Float, default=0.0)
    pending = Column(Float, default=0.0)

class AIContent(Base):
    __tablename__ = "ai_content"
    id = Column(Integer, primary_key=True)
    title = Column(String)
    industry = Column(String)
    description = Column(Text)
    est_views = Column(Integer, default=0)
    est_revenue = Column(Float, default=0.0)
    created_at = Column(DateTime, default=datetime.utcnow)

class SharedContent(Base):
    __tablename__ = "shared_content"
    id = Column(Integer, primary_key=True)
    content_id = Column(Integer)
    title = Column(String)
    platform = Column(String)
    share_url = Column(String)
    status = Column(String, default="pending")
    views = Column(Integer, default=0)
    actual_revenue = Column(Float, default=0.0)
    monetized_at = Column(DateTime, nullable=True)

class Payment(Base):
    __tablename__ = "payments"
    id = Column(Integer, primary_key=True)
    payment_link_id = Column(String, unique=True)
    payment_link_url = Column(String)
    amount = Column(Float)
    status = Column(String, default="created")
    purpose = Column(String, default="general")
    customer_email = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    paid_at = Column(DateTime, nullable=True)

class Inquiry(Base):
    __tablename__ = "inquiries"
    id = Column(Integer, primary_key=True)
    name = Column(String)
    email = Column(String)
    subject = Column(String)
    message = Column(Text)
    category = Column(String, default="general")
    ip_address = Column(String)
    user_agent = Column(String)
    ai_response = Column(Text)
    response_time = Column(Float, default=0.0)
    status = Column(String, default="responded")
    created_at = Column(DateTime, default=datetime.utcnow)

class ActivityLog(Base):
    __tablename__ = "activity_logs"
    id = Column(Integer, primary_key=True)
    action = Column(String)
    details = Column(Text)
    ip_address = Column(String)
    user_agent = Column(String)
    user_type = Column(String, default="public")
    status = Column(String, default="success")
    created_at = Column(DateTime, default=datetime.utcnow)

class Referral(Base):
    __tablename__ = "referrals"
    id = Column(Integer, primary_key=True)
    referral_code = Column(String, unique=True)
    email = Column(String)
    referred_by = Column(String, nullable=True)
    status = Column(String, default="active")
    commission = Column(Float, default=0.0)
    created_at = Column(DateTime, default=datetime.utcnow)

# --- INIT DB ---
def init_db():
    try:
        Base.metadata.create_all(bind=engine)
        db = SessionLocal()
        if db.query(Admin).count() == 0:
            pwd_hash = bcrypt.hashpw("Admin@12345".encode(), bcrypt.gensalt()).decode()
            db.add(Admin(username="admin", email="admin@nexusos.com", password_hash=pwd_hash))
        if db.query(Settlement).count() == 0:
            db.add(Settlement(total_generated=0.0, total_received=0.0, settled=0.0, pending=0.0))
        db.commit()
        db.close()
    except Exception as e:
        print(f"DB Init Error: {e}")

init_db()

app = FastAPI(title="Nexus OS Professional", version="7.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

# --- LOGGING MIDDLEWARE ---
@app.middleware("http")
async def log_all_requests(request: Request, call_next):
    response = await call_next(request)
    try:
        if not request.url.path.startswith(('/static', '/favicon')):
            db = SessionLocal()
            db.add(ActivityLog(
                action=f"{request.method} {request.url.path}",
                details=f"Status: {response.status_code}",
                ip_address=request.client.host if request.client else "unknown",
                user_agent=request.headers.get("user-agent", "unknown")[:200],
                user_type="public",
                status="success" if response.status_code < 400 else "failed"
            ))
            db.commit()
            db.close()
    except:
        pass
    return response

def log_activity(action, details, ip, ua, user_type="public", status="success"):
    try:
        db = SessionLocal()
        db.add(ActivityLog(action=action, details=details, ip_address=ip, user_agent=ua[:200], user_type=user_type, status=status))
        db.commit()
        db.close()
    except:
        pass

# --- JWT HELPERS ---
def create_token(data: dict):
    expire = datetime.utcnow() + timedelta(hours=TOKEN_EXPIRE_HOURS)
    to_encode = data.copy()
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)

def verify_token(auth_header: Optional[str]):
    if not auth_header:
        return None
    try:
        token = auth_header.replace("Bearer ", "")
        return jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    except:
        return None

def get_client_info(request: Request):
    return (
        request.client.host if request.client else "unknown",
        request.headers.get("user-agent", "unknown")[:200]
    )

# --- REQUEST MODELS ---
class LoginReq(BaseModel):
    username: str
    password: str
    totp_code: Optional[str] = None

class GenReq(BaseModel):
    topic: str = "Tech"
    industry: str = "Technology"

class ShareReq(BaseModel):
    content_id: int
    platform: str

class MonetizeReq(BaseModel):
    share_id: int
    actual_views: int
    actual_revenue: float

class PaymentLinkReq(BaseModel):
    amount: float
    customer_email: Optional[str] = None
    purpose: str = "general"

class InquiryReq(BaseModel):
    name: str
    email: str
    subject: str
    message: str
    category: str = "general"

class PasswordChangeReq(BaseModel):
    current_password: str
    new_password: str

class ReferralReq(BaseModel):
    email: str
    referred_by: Optional[str] = None

PLATFORMS = {
    "YouTube": {"cpm": 5.25, "url": "https://studio.youtube.com", "icon": "📺"},
    "TikTok": {"cpm": 3.50, "url": "https://www.tiktok.com/upload", "icon": "🎵"},
    "Instagram": {"cpm": 4.10, "url": "https://www.instagram.com/", "icon": "📸"},
    "X (Twitter)": {"cpm": 2.80, "url": "https://twitter.com/compose/tweet", "icon": "🐦"},
    "LinkedIn": {"cpm": 6.50, "url": "https://www.linkedin.com/feed/?shareActive=true", "icon": "💼"},
    "Facebook": {"cpm": 3.20, "url": "https://www.facebook.com/", "icon": "👥"},
    "Medium": {"cpm": 5.80, "url": "https://medium.com/new-story", "icon": "📝"},
    "Reddit": {"cpm": 2.50, "url": "https://www.reddit.com/submit", "icon": "🔴"}
}

INDUSTRIES = {
    "Technology": {"cpm": 5.85, "views": (15000, 50000)},
    "Finance": {"cpm": 7.75, "views": (10000, 35000)},
    "Health": {"cpm": 4.90, "views": (20000, 80000)},
    "Education": {"cpm": 5.25, "views": (12000, 40000)},
    "Entertainment": {"cpm": 3.50, "views": (50000, 200000)}
}

# --- AI ASSISTANT FOR INQUIRIES ---
def ai_assistant_response(inquiry):
    category = inquiry.category.lower()
    msg = inquiry.message.lower()
    
    if "revenue" in msg or "revenue" in category:
        return f"Thank you for your inquiry about revenue generation (Ref: #{inquiry.id}). Our platform uses AI-powered content creation and multi-platform distribution. Average CPM ranges from ₹200-600 based on industry and platform. Our team will respond within 24 hours with detailed insights."
    elif "payment" in msg or "payment" in category:
        return f"Thank you for your payment inquiry (Ref: #{inquiry.id}). We use Razorpay - a PCI-DSS compliant payment gateway. All transactions are encrypted. Settlements happen within 2-3 business days. Our support team will contact you shortly."
    elif "technical" in msg or "technical" in category:
        return f"Thank you for your technical inquiry (Ref: #{inquiry.id}). Our platform is built on FastAPI with PostgreSQL backend, ensuring 99.9% uptime. Your request has been forwarded to our engineering team for detailed response within 24 hours."
    elif "partnership" in msg or "partnership" in category:
        return f"Thank you for your partnership interest (Ref: #{inquiry.id}). We offer revenue sharing, white-label solutions, and enterprise licensing. Our partnerships team will contact you within 48 hours to discuss collaboration opportunities."
    else:
        return f"Thank you for contacting Nexus OS (Ref: #{inquiry.id}). Your inquiry has been received and categorized as '{inquiry.category}'. Our AI assistant has logged your request. A team member will respond within 24 hours. For urgent matters, please mention 'URGENT' in your subject."

# --- HOMEPAGE ---
@app.get("/", response_class=HTMLResponse)
def home():
    try:
        with open("index.html", "r", encoding="utf-8") as f:
            return f.read()
    except Exception as e:
        return HTMLResponse(f"<h1 style='background:#0f172a;color:white;padding:40px;'>Backend Live! Error: {str(e)}</h1>")

@app.get("/api/test")
def test():
    return {"status": "ok", "message": "Backend working perfectly"}

# --- AUTH ENDPOINTS ---
@app.post("/api/auth/login")
def login(req: LoginReq, request: Request):
    ip, ua = get_client_info(request)
    db = SessionLocal()
    try:
        admin = db.query(Admin).filter(Admin.username == req.username).first()
        
        if not admin or not bcrypt.checkpw(req.password.encode(), admin.password_hash.encode()):
            log_activity("LOGIN_FAILED", f"User: {req.username}", ip, ua, "system", "failed")
            raise HTTPException(status_code=401, detail="Invalid credentials")
        
        # 2FA Check
        if admin.totp_enabled:
            if not req.totp_code:
                return {"status": "2fa_required", "message": "Enter 2FA code from authenticator app"}
            totp = pyotp.TOTP(admin.totp_secret)
            if not totp.verify(req.totp_code, valid_window=1):
                log_activity("2FA_FAILED", f"User: {req.username}", ip, ua, "admin", "failed")
                raise HTTPException(status_code=401, detail="Invalid 2FA code")
        
        admin.last_login = datetime.utcnow()
        db.commit()
        
        token = create_token({"sub": admin.username, "id": admin.id})
        log_activity("LOGIN_SUCCESS", f"User: {req.username}", ip, ua, "admin", "success")
        
        return {"status": "success", "token": token, "username": admin.username, "email": admin.email}
    finally:
        db.close()

@app.post("/api/auth/setup-2fa")
def setup_2fa(authorization: str = Header(None)):
    payload = verify_token(authorization)
    if not payload:
        raise HTTPException(status_code=401, detail="Unauthorized")
    
    db = SessionLocal()
    try:
        admin = db.query(Admin).filter(Admin.id == payload["id"]).first()
        secret = pyotp.random_base32()
        admin.totp_secret = secret
        db.commit()
        
        totp = pyotp.TOTP(secret)
        uri = totp.provisioning_uri(name=admin.email, issuer_name="Nexus OS")
        
        qr = qrcode.QRCode(version=1, box_size=10, border=5)
        qr.add_data(uri)
        qr.make(fit=True)
        img = qr.make_image(fill_color="black", back_color="white")
        
        buffer = io.BytesIO()
        img.save(buffer, format="PNG")
        qr_b64 = base64.b64encode(buffer.getvalue()).decode()
        
        return {"status": "success", "secret": secret, "qr_code": f"data:image/png;base64,{qr_b64}"}
    finally:
        db.close()

@app.post("/api/auth/verify-2fa")
def verify_2fa(code: str, authorization: str = Header(None)):
    payload = verify_token(authorization)
    if not payload:
        raise HTTPException(status_code=401, detail="Unauthorized")
    
    db = SessionLocal()
    try:
        admin = db.query(Admin).filter(Admin.id == payload["id"]).first()
        totp = pyotp.TOTP(admin.totp_secret)
        if totp.verify(code):
            admin.totp_enabled = True
            db.commit()
            return {"status": "success", "message": "2FA enabled"}
        raise HTTPException(status_code=400, detail="Invalid code")
    finally:
        db.close()

@app.post("/api/auth/change-password")
def change_password(req: PasswordChangeReq, authorization: str = Header(None)):
    payload = verify_token(authorization)
    if not payload:
        raise HTTPException(status_code=401, detail="Unauthorized - Please login again")
    
    db = SessionLocal()
    try:
        admin = db.query(Admin).filter(Admin.id == payload["id"]).first()
        if not admin:
            raise HTTPException(status_code=404, detail="Admin not found")
        
        if not bcrypt.checkpw(req.current_password.encode(), admin.password_hash.encode()):
            raise HTTPException(status_code=400, detail="Current password is incorrect")
        
        if len(req.new_password) < 6:
            raise HTTPException(status_code=400, detail="New password must be at least 6 characters")
        
        admin.password_hash = bcrypt.hashpw(req.new_password.encode(), bcrypt.gensalt()).decode()
        db.commit()
        
        return {"status": "success", "message": "Password changed successfully"}
    finally:
        db.close()

@app.get("/api/auth/me")
def get_me(authorization: str = Header(None)):
    payload = verify_token(authorization)
    if not payload:
        raise HTTPException(status_code=401, detail="Unauthorized")
    return {"status": "success", "username": payload["sub"], "id": payload["id"]}

# --- ADMIN DASHBOARD ---
@app.get("/api/admin/dashboard")
def admin_dashboard(authorization: str = Header(None)):
    payload = verify_token(authorization)
    if not payload:
        raise HTTPException(status_code=401, detail="Unauthorized")
    
    db = SessionLocal()
    try:
        s = db.query(Settlement).order_by(Settlement.id.desc()).first() or Settlement()
        today = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
        return {
            "total_generated": s.total_generated,
            "total_received": s.total_received,
            "settled": s.settled,
            "pending": s.pending,
            "total_inquiries": db.query(Inquiry).count(),
            "pending_inquiries": db.query(Inquiry).filter(Inquiry.status == "pending").count(),
            "total_logs": db.query(ActivityLog).count(),
            "today_logs": db.query(ActivityLog).filter(ActivityLog.created_at >= today).count(),
            "total_payments": db.query(Payment).filter(Payment.status == "paid").count(),
            "total_referrals": db.query(Referral).count()
        }
    finally:
        db.close()

@app.get("/api/admin/logs")
def get_logs(limit: int = 100, authorization: str = Header(None)):
    payload = verify_token(authorization)
    if not payload:
        raise HTTPException(status_code=401, detail="Unauthorized")
    
    db = SessionLocal()
    try:
        logs = db.query(ActivityLog).order_by(ActivityLog.id.desc()).limit(limit).all()
        return [{
            "id": l.id, "action": l.action, "details": l.details,
            "ip_address": l.ip_address, "user_agent": l.user_agent[:80],
            "user_type": l.user_type, "status": l.status,
            "timestamp": l.created_at.strftime("%Y-%m-%d %H:%M:%S")
        } for l in logs]
    finally:
        db.close()

@app.get("/api/admin/inquiries")
def get_inquiries(authorization: str = Header(None)):
    payload = verify_token(authorization)
    if not payload:
        raise HTTPException(status_code=401, detail="Unauthorized")
    
    db = SessionLocal()
    try:
        return [{
            "id": i.id, "name": i.name, "email": i.email, "subject": i.subject,
            "message": i.message, "category": i.category, "status": i.status,
            "ip_address": i.ip_address, "ai_response": i.ai_response,
            "response_time": i.response_time,
            "created_at": i.created_at.strftime("%Y-%m-%d %H:%M")
        } for i in db.query(Inquiry).order_by(Inquiry.id.desc()).limit(50).all()]
    finally:
        db.close()

# --- PUBLIC INQUIRY ---
@app.post("/api/inquiry")
def create_inquiry(req: InquiryReq, request: Request):
    ip, ua = get_client_info(request)
    db = SessionLocal()
    try:
        start = datetime.utcnow()
        inquiry = Inquiry(
            name=req.name, email=req.email, subject=req.subject,
            message=req.message, category=req.category,
            ip_address=ip, user_agent=ua
        )
        db.add(inquiry)
        db.commit()
        db.refresh(inquiry)
        
        ai_response = ai_assistant_response(inquiry)
        inquiry.ai_response = ai_response
        inquiry.response_time = (datetime.utcnow() - start).total_seconds()
        db.commit()
        
        log_activity("INQUIRY_CREATED", f"Inquiry #{inquiry.id} from {req.email}", ip, ua, "public")
        
        return {
            "status": "success", "inquiry_id": inquiry.id,
            "ai_response": ai_response, "response_time": inquiry.response_time
        }
    finally:
        db.close()

# --- REFERRAL SYSTEM ---
@app.post("/api/referral/generate")
def generate_referral(req: ReferralReq, request: Request):
    ip, ua = get_client_info(request)
    db = SessionLocal()
    try:
        code = f"NXS{random.randint(100000, 999999)}"
        ref = Referral(referral_code=code, email=req.email, referred_by=req.referred_by)
        db.add(ref)
        db.commit()
        
        log_activity("REFERRAL_GENERATED", f"Code: {code} for {req.email}", ip, ua, "public")
        
        return {
            "status": "success", "referral_code": code,
            "referral_url": f"{request.base_url}?ref={code}"
        }
    finally:
        db.close()

@app.get("/api/referrals")
def get_referrals():
    db = SessionLocal()
    try:
        return [{
            "id": r.id, "code": r.referral_code, "email": r.email,
            "referred_by": r.referred_by, "status": r.status,
            "commission": r.commission,
            "created_at": r.created_at.strftime("%Y-%m-%d")
        } for r in db.query(Referral).order_by(Referral.id.desc()).limit(20).all()]
    finally:
        db.close()

# --- DASHBOARD ---
@app.get("/api/dashboard")
def dashboard():
    db = SessionLocal()
    try:
        s = db.query(Settlement).order_by(Settlement.id.desc()).first()
        if not s:
            s = Settlement(total_generated=0.0, total_received=0.0, settled=0.0, pending=0.0)
            db.add(s)
            db.commit()
            db.refresh(s)
        
        platform_stats = {}
        for share in db.query(SharedContent).filter(SharedContent.actual_revenue > 0).all():
            if share.platform not in platform_stats:
                platform_stats[share.platform] = {"revenue": 0.0, "views": 0, "icon": PLATFORMS.get(share.platform, {}).get("icon", "📊")}
            platform_stats[share.platform]["revenue"] += share.actual_revenue
            platform_stats[share.platform]["views"] += share.views
        
        payment_revenue = sum(p.amount for p in db.query(Payment).filter(Payment.status == "paid").all())
        
        return {
            "total_generated": s.total_generated,
            "total_received": s.total_received,
            "settled": s.settled,
            "pending": s.pending,
            "payment_revenue": payment_revenue,
            "platforms": platform_stats
        }
    finally:
        db.close()

# --- AI CONTENT ---
@app.post("/api/generate-ai")
def generate_ai(req: GenReq):
    industry = req.industry or "Technology"
    topic = req.topic or "General Tech"
    data = INDUSTRIES.get(industry, INDUSTRIES["Technology"])
    views = random.randint(data["views"][0], data["views"][1])
    revenue = round((views / 1000) * data["cpm"], 2)
    title = f"How {topic} is Revolutionizing {industry}"
    desc = f"Critical Insight: {topic} shows 45% higher engagement in {industry}."
    
    db = SessionLocal()
    try:
        content = AIContent(title=title, industry=industry, description=desc, est_views=views, est_revenue=revenue)
        db.add(content)
        db.commit()
        db.refresh(content)
        return {"status": "success", "content_id": content.id, "title": title, "description": desc, "metrics": {"views": views, "revenue": revenue}}
    finally:
        db.close()

@app.get("/api/ai-content")
def ai_content():
    db = SessionLocal()
    try:
        return [{"id": c.id, "title": c.title, "industry": c.industry, "views": c.est_views, "revenue": c.est_revenue} for c in db.query(AIContent).order_by(AIContent.id.desc()).limit(10).all()]
    finally:
        db.close()

# --- SHARE ---
@app.post("/api/share-content")
def share_content(req: ShareReq):
    db = SessionLocal()
    try:
        content = db.query(AIContent).filter(AIContent.id == req.content_id).first()
        if not content:
            raise HTTPException(status_code=404, detail="Content not found")
        p = PLATFORMS.get(req.platform, {"cpm": 3.0, "url": "#"})
        views = int(content.est_views * 0.6)
        db.add(SharedContent(content_id=content.id, title=content.title, platform=req.platform, share_url=p["url"], status="pending", views=views))
        db.commit()
        return {"status": "success", "share_url": p["url"], "estimated_revenue": round((views / 1000) * p["cpm"], 2)}
    finally:
        db.close()

@app.get("/api/shared-content")
def shared_content():
    db = SessionLocal()
    try:
        return [{"id": s.id, "title": s.title, "platform": s.platform, "share_url": s.share_url, "status": s.status, "views": s.views, "actual_revenue": s.actual_revenue} for s in db.query(SharedContent).order_by(SharedContent.id.desc()).limit(20).all()]
    finally:
        db.close()

@app.post("/api/monetize-content")
def monetize_content(req: MonetizeReq):
    db = SessionLocal()
    try:
        share = db.query(SharedContent).filter(SharedContent.id == req.share_id).first()
        if not share:
            raise HTTPException(status_code=404, detail="Share not found")
        
        share.status = "monetized"
        share.views = req.actual_views
        share.actual_revenue = req.actual_revenue
        share.monetized_at = datetime.utcnow()
        
        s = db.query(Settlement).order_by(Settlement.id.desc()).first()
        if not s:
            s = Settlement(total_generated=0.0, total_received=0.0, settled=0.0, pending=0.0)
        s.total_generated += req.actual_revenue
        s.total_received += req.actual_revenue
        s.pending += req.actual_revenue
        db.commit()
        
        return {"status": "success", "actual_revenue": req.actual_revenue}
    finally:
        db.close()

# --- PAYMENT LINKS ---
@app.post("/api/create-payment-link")
def create_payment_link(req: PaymentLinkReq):
    if not razorpay_client:
        raise HTTPException(status_code=500, detail="Razorpay not configured")
    try:
        amount_paise = int(req.amount * 100)
        link = razorpay_client.payment_link.create({
            "amount": amount_paise, "currency": "INR",
            "description": req.purpose, "notify": {"email": True}
        })
        
        db = SessionLocal()
        try:
            db.add(Payment(
                payment_link_id=link["id"], payment_link_url=link["short_url"],
                amount=req.amount, status="created", purpose=req.purpose,
                customer_email=req.customer_email
            ))
            db.commit()
        finally:
            db.close()
        
        return {"status": "success", "payment_link_url": link["short_url"], "amount": req.amount}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/payments")
def get_payments():
    db = SessionLocal()
    try:
        return [{
            "id": p.id, "amount": p.amount, "status": p.status, "purpose": p.purpose,
            "link_url": p.payment_link_url,
            "created_at": p.created_at.strftime("%Y-%m-%d %H:%M"),
            "paid_at": p.paid_at.strftime("%Y-%m-%d %H:%M") if p.paid_at else None
        } for p in db.query(Payment).order_by(Payment.id.desc()).limit(30).all()]
    finally:
        db.close()

@app.post("/api/webhook/razorpay")
async def razorpay_webhook(request: Request):
    try:
        body = await request.body()
        payload = await request.json()
        if payload.get("event") == "payment_link.paid":
            data = payload["payload"]["payment_link"]["entity"]
            amount = data["amount"] / 100
            
            db = SessionLocal()
            try:
                payment = db.query(Payment).filter(Payment.payment_link_id == data["id"]).first()
                if payment:
                    payment.status = "paid"
                    payment.paid_at = datetime.utcnow()
                
                s = db.query(Settlement).order_by(Settlement.id.desc()).first()
                if not s:
                    s = Settlement(total_generated=0.0, total_received=0.0, settled=0.0, pending=0.0)
                s.total_generated += amount
                s.total_received += amount
                s.settled += amount
                db.commit()
            finally:
                db.close()
        return JSONResponse(content={"status": "ok"})
    except Exception as e:
        return JSONResponse(content={"status": "error"}, status_code=500)

# --- LEGAL PAGES ---
@app.get("/privacy", response_class=HTMLResponse)
def privacy():
    return """<!DOCTYPE html><html><head><meta charset="UTF-8"><title>Privacy Policy</title>
<style>body{background:#0f172a;color:#e2e8f0;padding:40px;font-family:sans-serif;max-width:800px;margin:auto;line-height:1.6}h1,h2{color:#38bdf8}</style></head>
<body>
<h1>🔒 Privacy Policy - Nexus OS</h1>
<p><strong>Last Updated:</strong> December 2026</p>
<h2>1. Data We Collect</h2>
<p>We collect minimal data: IP addresses, user agents, inquiry details, and transaction records for service delivery and security.</p>
<h2>2. How We Use Data</h2>
<p>Data is used for: service delivery, security monitoring, revenue tracking, and platform improvement. We never sell your data.</p>
<h2>3. Data Security</h2>
<p>All data is encrypted (HTTPS). Passwords are hashed with bcrypt. 2FA is available for admin accounts. Regular security audits are performed.</p>
<h2>4. Third Parties</h2>
<p>We integrate with Razorpay (payments) and content platforms as per their privacy policies.</p>
<h2>5. Your Rights</h2>
<p>You can request data access, deletion, or correction anytime by contacting privacy@nexusos.com.</p>
<h2>6. Transparency</h2>
<p>All activity is logged for audit purposes. Admins can view logs but user data is protected.</p>
<h2>7. Contact</h2>
<p>Privacy concerns: privacy@nexusos.com</p>
</body></html>"""

@app.get("/terms", response_class=HTMLResponse)
def terms():
    return """<!DOCTYPE html><html><head><meta charset="UTF-8"><title>Terms of Service</title>
<style>body{background:#0f172a;color:#e2e8f0;padding:40px;font-family:sans-serif;max-width:800px;margin:auto;line-height:1.6}h1,h2{color:#38bdf8}</style></head>
<body>
<h1>📜 Terms of Service - Nexus OS</h1>
<h2>1. Service Description</h2>
<p>Nexus OS provides AI-powered content generation, multi-platform distribution, and revenue tracking services.</p>
<h2>2. Fair Use</h2>
<p>Users must provide accurate information, not misuse the platform, and comply with all laws. Respect intellectual property.</p>
<h2>3. Revenue & Payments</h2>
<p>Revenue estimates are projections. Actual earnings depend on platform performance. Payments via Razorpay are secure and PCI-compliant.</p>
<h2>4. Referral Program</h2>
<p>Referral commissions are paid fairly and transparently. Commission structure: 10% direct, 5% 2nd level, 2% 3rd level.</p>
<h2>5. Limitation of Liability</h2>
<p>Service is provided "as is". We are not liable for indirect damages.</p>
<h2>6. Termination</h2>
<p>We may terminate accounts for violations. Users can delete accounts anytime.</p>
</body></html>"""
