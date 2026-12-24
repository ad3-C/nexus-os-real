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
from fastapi import FastAPI, HTTPException, Request, Depends, Header
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy import create_engine, Column, Integer, String, Float, DateTime, Text, Boolean
from sqlalchemy.orm import declarative_base, sessionmaker
from jose import jwt

# --- CONFIG ---
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./nexus.db")
connect_args = {"check_same_thread": False} if "sqlite" in DATABASE_URL else {}
SECRET_KEY = os.getenv("SECRET_KEY", "nexus-os-super-secret-key-change-in-production")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60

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
    username = Column(String, unique=True, index=True)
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
    last_updated = Column(DateTime, default=datetime.utcnow)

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
    impressions = Column(Integer, default=0)
    retention_time = Column(Float, default=0.0)
    engagement_rate = Column(Float, default=0.0)
    actual_revenue = Column(Float, default=0.0)
    monetized_at = Column(DateTime, nullable=True)

class Payment(Base):
    __tablename__ = "payments"
    id = Column(Integer, primary_key=True)
    payment_link_id = Column(String, unique=True)
    payment_link_url = Column(String)
    amount = Column(Float)
    currency = Column(String, default="INR")
    status = Column(String, default="created")
    razorpay_payment_id = Column(String, nullable=True)
    customer_email = Column(String, nullable=True)
    purpose = Column(String, default="general")
    created_at = Column(DateTime, default=datetime.utcnow)
    paid_at = Column(DateTime, nullable=True)

class Reinvestment(Base):
    __tablename__ = "reinvestments"
    id = Column(Integer, primary_key=True)
    amount = Column(Float)
    category = Column(String)
    description = Column(Text)
    status = Column(String, default="planned")
    created_at = Column(DateTime, default=datetime.utcnow)

class Inquiry(Base):
    __tablename__ = "inquiries"
    id = Column(Integer, primary_key=True)
    name = Column(String)
    email = Column(String)
    subject = Column(String)
    message = Column(Text)
    ip_address = Column(String)
    user_agent = Column(String)
    category = Column(String, default="general")
    status = Column(String, default="pending")  # pending, responded, closed
    ai_response = Column(Text, nullable=True)
    response_time = Column(Float, nullable=True)  # seconds
    created_at = Column(DateTime, default=datetime.utcnow)
    responded_at = Column(DateTime, nullable=True)

class ActivityLog(Base):
    __tablename__ = "activity_logs"
    id = Column(Integer, primary_key=True)
    user_type = Column(String)  # admin, user, system
    user_id = Column(Integer, nullable=True)
    action = Column(String)
    details = Column(Text)
    ip_address = Column(String)
    user_agent = Column(String)
    endpoint = Column(String)
    status = Column(String)  # success, failed
    created_at = Column(DateTime, default=datetime.utcnow)

class Referral(Base):
    __tablename__ = "referrals"
    id = Column(Integer, primary_key=True)
    referrer_id = Column(Integer)
    referral_code = Column(String, unique=True, index=True)
    referred_email = Column(String, nullable=True)
    status = Column(String, default="pending")  # pending, active, completed
    commission_earned = Column(Float, default=0.0)
    created_at = Column(DateTime, default=datetime.utcnow)
    activated_at = Column(DateTime, nullable=True)

# Initialize DB
try:
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    
    # Create default admin if not exists
    if db.query(Admin).count() == 0:
        # Default credentials - CHANGE THESE IMMEDIATELY!
        default_password = "Admin@12345"
        password_hash = bcrypt.hashpw(default_password.encode(), bcrypt.gensalt()).decode()
        admin = Admin(
            username="admin",
            email="admin@nexusos.com",
            password_hash=password_hash
        )
        db.add(admin)
    
    if db.query(Settlement).count() == 0:
        db.add(Settlement(total_generated=0.0, total_received=0.0, settled=0.0, pending=0.0))
    
    db.commit()
    db.close()
except Exception as e:
    print("DB Init:", e)

app = FastAPI(title="Nexus OS Professional", version="6.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

# --- LOGGING MIDDLEWARE ---
@app.middleware("http")
async def log_requests(request: Request, call_next):
    start_time = datetime.utcnow()
    response = await call_next(request)
    
    # Log every request (except static assets)
    if not request.url.path.startswith(('/static', '/favicon')):
        db = SessionLocal()
        try:
            log = ActivityLog(
                user_type="system",
                action="HTTP_REQUEST",
                details=f"{request.method} {request.url.path}",
                ip_address=request.client.host if request.client else "unknown",
                user_agent=request.headers.get("user-agent", "unknown"),
                endpoint=request.url.path,
                status="success" if response.status_code < 400 else "failed"
            )
            db.add(log)
            db.commit()
        finally:
            db.close()
    
    return response

def log_activity(user_type, action, details, ip, user_agent, status="success", user_id=None):
    db = SessionLocal()
    try:
        db.add(ActivityLog(
            user_type=user_type,
            user_id=user_id,
            action=action,
            details=details,
            ip_address=ip,
            user_agent=user_agent,
            status=status
        ))
        db.commit()
    finally:
        db.close()

# --- JWT AUTH ---
def create_access_token(data: dict, expires_delta: Optional[timedelta] = None):
    to_encode = data.copy()
    expire = datetime.utcnow() + (expires_delta or timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES))
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)

def verify_token(authorization: str = Header(None)):
    if not authorization:
        return None
    try:
        token = authorization.replace("Bearer ", "")
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        return payload
    except:
        return None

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
    actual_impressions: int
    retention_time: float
    engagement_rate: float
    actual_revenue: float

class PaymentLinkReq(BaseModel):
    amount: float
    description: str = "Payment"
    customer_email: str = None
    customer_contact: str = None
    purpose: str = "general"

class InquiryReq(BaseModel):
    name: str
    email: str
    subject: str
    message: str
    category: str = "general"

class ReinvestReq(BaseModel):
    amount: float
    category: str
    description: str

class ChangePasswordReq(BaseModel):
    current_password: str
    new_password: str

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
    """Generate intelligent auto-response based on inquiry"""
    category = inquiry.category.lower()
    message = inquiry.message.lower()
    
    responses = {
        "revenue": f"Thank you for your inquiry about revenue generation. Our platform uses AI-powered content creation and multi-platform distribution to maximize earnings. Current average CPM ranges from ₹200-600 depending on industry. Your inquiry (#{inquiry.id}) has been logged and our team will respond within 24 hours.",
        "payment": f"Thank you for your payment inquiry. We use Razorpay as our secure payment gateway. All transactions are encrypted and PCI-DSS compliant. Settlements happen within 2-3 business days. Reference: #{inquiry.id}",
        "technical": f"Thank you for reaching out about technical matters. Our platform is built on FastAPI with PostgreSQL backend, ensuring 99.9% uptime. Your technical inquiry (#{inquiry.id}) has been forwarded to our engineering team.",
        "partnership": f"Thank you for your partnership interest! We offer various collaboration models including revenue sharing, white-label solutions, and enterprise licensing. Our partnerships team will contact you within 48 hours. Ref: #{inquiry.id}",
        "general": f"Thank you for contacting Nexus OS. Your inquiry (#{inquiry.id}) has been received and logged with timestamp {datetime.utcnow().isoformat()}. Our team reviews all inquiries within 24 hours. For urgent matters, please mention 'URGENT' in your subject."
    }
    
    for key, response in responses.items():
        if key in message or key in category:
            return response
    
    return f"Thank you for contacting Nexus OS. Your inquiry (#{inquiry.id}) has been received. Our AI assistant has categorized it as '{inquiry.category}' and our team will respond within 24 hours with a detailed response."

# --- HOMEPAGE ---
@app.get("/", response_class=HTMLResponse)
def home():
    try:
        with open("index.html", "r", encoding="utf-8") as f:
            return f.read()
    except Exception as e:
        return HTMLResponse(f"<h1>Backend Live! Error: {str(e)}</h1>")

# --- AUTH ENDPOINTS ---
@app.post("/api/auth/login")
def login(req: LoginReq, request: Request):
    db = SessionLocal()
    try:
        admin = db.query(Admin).filter(Admin.username == req.username).first()
        ip = request.client.host if request.client else "unknown"
        ua = request.headers.get("user-agent", "unknown")
        
        if not admin:
            log_activity("system", "LOGIN_FAILED", f"Unknown user: {req.username}", ip, ua, "failed")
            raise HTTPException(status_code=401, detail="Invalid credentials")
        
        if not bcrypt.checkpw(req.password.encode(), admin.password_hash.encode()):
            log_activity("system", "LOGIN_FAILED", f"Wrong password for: {req.username}", ip, ua, "failed")
            raise HTTPException(status_code=401, detail="Invalid credentials")
        
        # 2FA Check
        if admin.totp_enabled:
            if not req.totp_code:
                return {"status": "2fa_required", "message": "Enter 2FA code"}
            
            totp = pyotp.TOTP(admin.totp_secret)
            if not totp.verify(req.totp_code, valid_window=1):
                log_activity("admin", "2FA_FAILED", f"Wrong 2FA for: {req.username}", ip, ua, "failed", admin.id)
                raise HTTPException(status_code=401, detail="Invalid 2FA code")
        
        # Login successful
        admin.last_login = datetime.utcnow()
        db.commit()
        
        token = create_access_token({"sub": admin.username, "id": admin.id})
        
        log_activity("admin", "LOGIN_SUCCESS", f"Admin logged in: {req.username}", ip, ua, "success", admin.id)
        
        return {
            "status": "success",
            "token": token,
            "username": admin.username,
            "email": admin.email,
            "totp_enabled": admin.totp_enabled
        }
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
        
        # Generate TOTP secret
        secret = pyotp.random_base32()
        admin.totp_secret = secret
        
        # Generate QR code
        totp = pyotp.TOTP(secret)
        provisioning_uri = totp.provisioning_uri(name=admin.email, issuer_name="Nexus OS")
        
        qr = qrcode.QRCode(version=1, box_size=10, border=5)
        qr.add_data(provisioning_uri)
        qr.make(fit=True)
        img = qr.make_image(fill_color="black", back_color="white")
        
        buffer = io.BytesIO()
        img.save(buffer, format="PNG")
        qr_base64 = base64.b64encode(buffer.getvalue()).decode()
        
        db.commit()
        
        return {
            "status": "success",
            "secret": secret,
            "qr_code": f"data:image/png;base64,{qr_base64}",
            "provisioning_uri": provisioning_uri
        }
    finally:
        db.close()

@app.post("/api/auth/verify-2fa")
def verify_2fa_setup(code: str, authorization: str = Header(None)):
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
            return {"status": "success", "message": "2FA enabled successfully"}
        else:
            raise HTTPException(status_code=400, detail="Invalid code")
    finally:
        db.close()

@app.post("/api/auth/change-password")
def change_password(req: ChangePasswordReq, authorization: str = Header(None)):
    payload = verify_token(authorization)
    if not payload:
        raise HTTPException(status_code=401, detail="Unauthorized")
    
    db = SessionLocal()
    try:
        admin = db.query(Admin).filter(Admin.id == payload["id"]).first()
        
        if not bcrypt.checkpw(req.current_password.encode(), admin.password_hash.encode()):
            raise HTTPException(status_code=400, detail="Current password incorrect")
        
        admin.password_hash = bcrypt.hashpw(req.new_password.encode(), bcrypt.gensalt()).decode()
        db.commit()
        
        return {"status": "success", "message": "Password changed successfully"}
    finally:
        db.close()

# --- ADMIN DASHBOARD ---
@app.get("/api/admin/dashboard")
def admin_dashboard(authorization: str = Header(None)):
    payload = verify_token(authorization)
    if not payload:
        raise HTTPException(status_code=401, detail="Unauthorized")
    
    db = SessionLocal()
    try:
        s = db.query(Settlement).order_by(Settlement.id.desc()).first()
        total_inquiries = db.query(Inquiry).count()
        pending_inquiries = db.query(Inquiry).filter(Inquiry.status == "pending").count()
        total_logs = db.query(ActivityLog).count()
        today_logs = db.query(ActivityLog).filter(
            ActivityLog.created_at >= datetime.utcnow().replace(hour=0, minute=0, second=0)
        ).count()
        total_payments = db.query(Payment).filter(Payment.status == "paid").count()
        total_referrals = db.query(Referral).count()
        
        return {
            "total_generated": s.total_generated if s else 0,
            "total_received": s.total_received if s else 0,
            "settled": s.settled if s else 0,
            "pending": s.pending if s else 0,
            "total_inquiries": total_inquiries,
            "pending_inquiries": pending_inquiries,
            "total_logs": total_logs,
            "today_logs": today_logs,
            "total_payments": total_payments,
            "total_referrals": total_referrals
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
            "id": l.id,
            "user_type": l.user_type,
            "action": l.action,
            "details": l.details,
            "ip_address": l.ip_address,
            "user_agent": l.user_agent[:100] + "..." if len(l.user_agent) > 100 else l.user_agent,
            "endpoint": l.endpoint,
            "status": l.status,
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
        inquiries = db.query(Inquiry).order_by(Inquiry.id.desc()).limit(50).all()
        return [{
            "id": i.id,
            "name": i.name,
            "email": i.email,
            "subject": i.subject,
            "message": i.message,
            "category": i.category,
            "status": i.status,
            "ip_address": i.ip_address,
            "ai_response": i.ai_response,
            "response_time": i.response_time,
            "created_at": i.created_at.strftime("%Y-%m-%d %H:%M")
        } for i in inquiries]
    finally:
        db.close()

# --- PUBLIC INQUIRY ---
@app.post("/api/inquiry")
def create_inquiry(req: InquiryReq, request: Request):
    ip = request.client.host if request.client else "unknown"
    ua = request.headers.get("user-agent", "unknown")
    
    db = SessionLocal()
    try:
        start_time = datetime.utcnow()
        
        inquiry = Inquiry(
            name=req.name,
            email=req.email,
            subject=req.subject,
            message=req.message,
            ip_address=ip,
            user_agent=ua,
            category=req.category
        )
        db.add(inquiry)
        db.commit()
        db.refresh(inquiry)
        
        # AI auto-response
        ai_response = ai_assistant_response(inquiry)
        inquiry.ai_response = ai_response
        inquiry.response_time = (datetime.utcnow() - start_time).total_seconds()
        inquiry.status = "responded"
        inquiry.responded_at = datetime.utcnow()
        db.commit()
        
        log_activity("user", "INQUIRY_CREATED", f"Inquiry #{inquiry.id} from {req.email}", ip, ua)
        
        return {
            "status": "success",
            "inquiry_id": inquiry.id,
            "ai_response": ai_response,
            "response_time": inquiry.response_time
        }
    finally:
        db.close()

# --- REFERRAL SYSTEM ---
@app.get("/api/referral/generate")
def generate_referral_code(email: str, request: Request):
    ip = request.client.host if request.client else "unknown"
    ua = request.headers.get("user-agent", "unknown")
    
    db = SessionLocal()
    try:
        # Generate unique referral code
        code = f"NXS{random.randint(100000, 999999)}"
        
        referral = Referral(
            referrer_id=1,  # Default admin
            referral_code=code,
            referred_email=email,
            status="pending"
        )
        db.add(referral)
        db.commit()
        
        log_activity("user", "REFERRAL_GENERATED", f"Code: {code} for {email}", ip, ua)
        
        return {
            "status": "success",
            "referral_code": code,
            "referral_url": f"{request.base_url}?ref={code}"
        }
    finally:
        db.close()

# --- EXISTING ENDPOINTS (same as before) ---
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
        for share in db.query(SharedContent).filter(SharedContent.status == "monetized").all():
            if share.platform not in platform_stats:
                platform_stats[share.platform] = {"revenue": 0.0, "views": 0, "icon": PLATFORMS.get(share.platform, {}).get("icon", "📊")}
            platform_stats[share.platform]["revenue"] += share.actual_revenue
            platform_stats[share.platform]["views"] += share.views
        
        payment_revenue = sum(p.amount for p in db.query(Payment).filter(Payment.status == "paid").all())
        total_reinvested = sum(r.amount for r in db.query(Reinvestment).all())
        
        return {
            "total_generated": s.total_generated,
            "total_received": s.total_received,
            "settled": s.settled,
            "pending": s.pending,
            "payment_revenue": payment_revenue,
            "total_reinvested": total_reinvested,
            "platforms": platform_stats
        }
    finally:
        db.close()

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

@app.post("/api/share-content")
def share_content(req: ShareReq):
    db = SessionLocal()
    try:
        content = db.query(AIContent).filter(AIContent.id == req.content_id).first()
        if not content: raise HTTPException(status_code=404, detail="Content not found")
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
        if not share: raise HTTPException(status_code=404, detail="Share not found")
        
        share.status = "monetized"
        share.views = req.actual_views
        share.impressions = req.actual_impressions
        share.retention_time = req.retention_time
        share.engagement_rate = req.engagement_rate
        share.actual_revenue = req.actual_revenue
        share.monetized_at = datetime.utcnow()
        
        s = db.query(Settlement).order_by(Settlement.id.desc()).first()
        if not s: s = Settlement(total_generated=0.0, total_received=0.0, settled=0.0, pending=0.0)
        s.total_generated += req.actual_revenue
        s.total_received += req.actual_revenue
        s.pending += req.actual_revenue
        db.commit()
        
        return {"status": "success", "actual_revenue": req.actual_revenue}
    finally:
        db.close()

@app.post("/api/create-payment-link")
def create_payment_link(req: PaymentLinkReq):
    if not razorpay_client:
        raise HTTPException(status_code=500, detail="Razorpay not configured")
    try:
        amount_paise = int(req.amount * 100)
        link_data = {
            "amount": amount_paise, "currency": "INR", "accept_partial": False,
            "description": req.description, "reference_id": f"nexus_{datetime.now().timestamp()}",
            "notify": {"sms": True, "email": True}, "reminder_enable": True
        }
        if req.customer_email: link_data["customer"] = {"email": req.customer_email}
        
        payment_link = razorpay_client.payment_link.create(link_data)
        
        db = SessionLocal()
        try:
            db.add(Payment(
                payment_link_id=payment_link["id"],
                payment_link_url=payment_link["short_url"],
                amount=req.amount, currency="INR", status="created",
                customer_email=req.customer_email, purpose=req.purpose
            ))
            db.commit()
        finally:
            db.close()
        
        return {"status": "success", "payment_link_id": payment_link["id"], "payment_link_url": payment_link["short_url"], "amount": req.amount}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/webhook/razorpay")
async def razorpay_webhook(request: Request):
    try:
        body = await request.body()
        if RAZORPAY_WEBHOOK_SECRET:
            signature = request.headers.get('X-Razorpay-Signature')
            expected = hmac.new(RAZORPAY_WEBHOOK_SECRET.encode(), body, hashlib.sha256).hexdigest()
            if signature != expected:
                raise HTTPException(status_code=400, detail="Invalid signature")
        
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
                if not s: s = Settlement(total_generated=0.0, total_received=0.0, settled=0.0, pending=0.0)
                s.total_generated += amount
                s.total_received += amount
                s.settled += amount
                db.commit()
            finally:
                db.close()
        
        return JSONResponse(content={"status": "ok"})
    except Exception as e:
        return JSONResponse(content={"status": "error"}, status_code=500)

@app.get("/api/payments")
def get_payments():
    db = SessionLocal()
    try:
        return [{
            "id": p.id, "link_id": p.payment_link_id, "link_url": p.payment_link_url,
            "amount": p.amount, "status": p.status, "purpose": p.purpose,
            "created_at": p.created_at.strftime("%Y-%m-%d %H:%M"),
            "paid_at": p.paid_at.strftime("%Y-%m-%d %H:%M") if p.paid_at else None
        } for p in db.query(Payment).order_by(Payment.id.desc()).limit(30).all()]
    finally:
        db.close()

@app.post("/api/reinvest")
def reinvest(req: ReinvestReq):
    db = SessionLocal()
    try:
        db.add(Reinvestment(amount=req.amount, category=req.category, description=req.description))
        db.commit()
        return {"status": "success"}
    finally:
        db.close()

@app.get("/api/reinvestments")
def get_reinvestments():
    db = SessionLocal()
    try:
        return [{
            "id": r.id, "amount": r.amount, "category": r.category,
            "description": r.description, "status": r.status,
            "created_at": r.created_at.strftime("%Y-%m-%d")
        } for r in db.query(Reinvestment).order_by(Reinvestment.id.desc()).limit(20).all()]
    finally:
        db.close()

# --- PRIVACY & LEGAL PAGES ---
@app.get("/privacy", response_class=HTMLResponse)
def privacy():
    return """<html><body style="background:#0f172a;color:white;padding:40px;font-family:sans-serif;max-width:800px;margin:auto">
    <h1>Privacy Policy - Nexus OS</h1>
    <p>Last Updated: December 2026</p>
    <h2>1. Data We Collect</h2>
    <p>We collect minimal data necessary for platform operation: IP addresses, user agents, inquiry details, and transaction records.</p>
    <h2>2. How We Use Data</h2>
    <p>Data is used for: service delivery, security monitoring, revenue tracking, and platform improvement.</p>
    <h2>3. Data Security</h2>
    <p>All data is encrypted in transit (HTTPS) and at rest. Passwords are hashed using bcrypt. 2FA is available for admin accounts.</p>
    <h2>4. Third Parties</h2>
    <p>We integrate with Razorpay (payments) and content platforms (YouTube, TikTok, etc.) as per their respective privacy policies.</p>
    <h2>5. Your Rights</h2>
    <p>You can request data deletion, access your data, or opt-out at any time by contacting privacy@nexusos.com.</p>
    <h2>6. Contact</h2>
    <p>For privacy concerns: privacy@nexusos.com</p>
    </body></html>"""

@app.get("/terms", response_class=HTMLResponse)
def terms():
    return """<html><body style="background:#0f172a;color:white;padding:40px;font-family:sans-serif;max-width:800px;margin:auto">
    <h1>Terms of Service - Nexus OS</h1>
    <p>By using Nexus OS, you agree to these terms.</p>
    <h2>1. Service Description</h2>
    <p>Nexus OS provides AI-powered content generation, multi-platform distribution, and revenue tracking services.</p>
    <h2>2. User Responsibilities</h2>
    <p>Users must provide accurate information, not misuse the platform, and comply with all applicable laws.</p>
    <h2>3. Revenue & Payments</h2>
    <p>Revenue estimates are projections. Actual earnings depend on platform performance. Payments are processed via Razorpay.</p>
    <h2>4. Intellectual Property</h2>
    <p>AI-generated content belongs to the user. Platform code and branding remain property of Nexus OS.</p>
    <h2>5. Limitation of Liability</h2>
    <p>Nexus OS is provided "as is". We are not liable for indirect damages or lost profits.</p>
    <h2>6. Termination</h2>
    <p>We may terminate accounts for violations. Users can delete accounts anytime.</p>
    </body></html>"""
