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

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./nexus.db")
connect_args = {"check_same_thread": False} if "sqlite" in DATABASE_URL else {}
SECRET_KEY = os.getenv("SECRET_KEY", "nexus-secret-key-2026")
ALGORITHM = "HS256"
TOKEN_EXPIRE_HOURS = 24

engine = create_engine(DATABASE_URL, connect_args=connect_args)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

RAZORPAY_KEY_ID = os.getenv("RAZORPAY_KEY_ID", "")
RAZORPAY_KEY_SECRET = os.getenv("RAZORPAY_KEY_SECRET", "")
razorpay_client = razorpay.Client(auth=(RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET)) if RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET else None

# --- ALL DATABASE MODELS ---
class Admin(Base):
    __tablename__ = "admins"
    id = Column(Integer, primary_key=True)
    username = Column(String, unique=True)
    email = Column(String, unique=True)
    password_hash = Column(String)
    totp_secret = Column(String, nullable=True)
    totp_enabled = Column(Boolean, default=False)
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
    content_type = Column(String)
    industry = Column(String)
    platform = Column(String)
    content = Column(Text)
    critical_insights = Column(Text)
    format_details = Column(Text)
    est_views = Column(Integer, default=0)
    est_revenue = Column(Float, default=0.0)
    tone = Column(String, default="professional")
    length = Column(String, default="medium")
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

class Job(Base):
    __tablename__ = "jobs"
    id = Column(Integer, primary_key=True)
    title = Column(String)
    company = Column(String)
    description = Column(Text)
    salary_range = Column(String)
    location = Column(String)
    job_type = Column(String)
    industry = Column(String)
    experience_level = Column(String)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)

class Course(Base):
    __tablename__ = "courses"
    id = Column(Integer, primary_key=True)
    title = Column(String)
    description = Column(Text)
    instructor = Column(String)
    duration = Column(String)
    price = Column(Float, default=0.0)
    level = Column(String)
    is_published = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)

class CommunityPost(Base):
    __tablename__ = "community_posts"
    id = Column(Integer, primary_key=True)
    author = Column(String)
    title = Column(String)
    content = Column(Text)
    category = Column(String)
    likes = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.utcnow)

class Innovation(Base):
    __tablename__ = "innovations"
    id = Column(Integer, primary_key=True)
    title = Column(String)
    description = Column(Text)
    category = Column(String)
    investment_required = Column(Float, default=0.0)
    status = Column(String, default="idea")
    created_at = Column(DateTime, default=datetime.utcnow)

class GenerationalRecord(Base):
    __tablename__ = "generational_records"
    id = Column(Integer, primary_key=True)
    person_name = Column(String)
    generation = Column(Integer)
    wealth_contribution = Column(Float, default=0.0)
    wisdom_shared = Column(Text)
    achievements = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)

class Brand(Base):
    __tablename__ = "brands"
    id = Column(Integer, primary_key=True)
    name = Column(String)
    tagline = Column(String)
    mission = Column(Text)
    vision = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)

# NEW: EXECUTIVE GLOBAL MODULES
class GlobalBenchmark(Base):
    __tablename__ = "global_benchmarks"
    id = Column(Integer, primary_key=True)
    company_name = Column(String)
    sector = Column(String)
    total_revenue_billion = Column(Float)
    growth_rate_percent = Column(Float)
    strategic_insight = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)

class PolicyInsight(Base):
    __tablename__ = "policy_insights"
    id = Column(Integer, primary_key=True)
    title = Column(String)
    source = Column(String)
    category = Column(String)
    impact_score = Column(Integer)
    description = Column(Text)
    action_item = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)

class OrganizationReview(Base):
    __tablename__ = "organization_reviews"
    id = Column(Integer, primary_key=True)
    org_name = Column(String)
    org_type = Column(String)
    rating = Column(Float)
    review_text = Column(Text)
    economic_impact = Column(Text)
    leadership_note = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)

def init_db():
    try:
        Base.metadata.create_all(bind=engine)
        db = SessionLocal()
        if db.query(Admin).count() == 0:
            pwd_hash = bcrypt.hashpw("Admin@12345".encode(), bcrypt.gensalt()).decode()
            db.add(Admin(username="admin", email="admin@nexusos.com", password_hash=pwd_hash))
        if db.query(Settlement).count() == 0:
            db.add(Settlement(total_generated=0.0, total_received=0.0, settled=0.0, pending=0.0))
        if db.query(Brand).count() == 0:
            db.add(Brand(name="Nexus OS", tagline="Empowering Generations Through Innovation", mission="Create sustainable wealth across generations", vision="A world where every individual has access to tools for generational growth"))
        if db.query(GlobalBenchmark).count() == 0:
            db.add_all([
                GlobalBenchmark(company_name="Alphabet (Google)", sector="Tech", total_revenue_billion=307.0, growth_rate_percent=8.7, strategic_insight="AI-first indexing and cloud dominance driving trillion-dollar valuation."),
                GlobalBenchmark(company_name="Meta Platforms", sector="Tech/Social", total_revenue_billion=134.0, growth_rate_percent=15.7, strategic_insight="Metaverse investment and Reels monetization scaling globally."),
                GlobalBenchmark(company_name="Microsoft", sector="Tech/Cloud", total_revenue_billion=211.0, growth_rate_percent=12.3, strategic_insight="Azure AI and Copilot driving enterprise transformation."),
                GlobalBenchmark(company_name="Nexus OS (Projected)", sector="AI/Content", total_revenue_billion=0.001, growth_rate_percent=300.0, strategic_insight="Generational wealth creation through decentralized AI content and upline networks.")
            ])
        if db.query(PolicyInsight).count() == 0:
            db.add_all([
                PolicyInsight(title="Global AI Regulation Framework 2026", source="Government", category="Tech Policy", impact_score=9, description="New guidelines for AI-generated content monetization and data privacy across major economies.", action_item="Ensure transparent watermarking and data consent logs for all AI content."),
                PolicyInsight(title="Green Tech Startup Grants 2026", source="NGO", category="Green Grant", impact_score=8, description="$50M fund available for AI platforms promoting sustainable education and economic growth.", action_item="Apply for NGO partnership to fund generational learning modules."),
                PolicyInsight(title="Emerging Markets Digital Growth Forecast", source="Economist", category="Economic Forecast", impact_score=10, description="Top economists predict 40% YoY growth in creator economy across Asia and Africa by 2027.", action_item="Expand platform language support and local payment gateways."),
                PolicyInsight(title="Digital Sovereignty Policy Update", source="Political Leader", category="Political Policy", impact_score=7, description="Leaders pushing for data localization and national AI strategies.", action_item="Align platform infrastructure with regional data sovereignty requirements.")
            ])
        if db.query(Job).count() == 0:
            db.add_all([
                Job(title="AI Content Strategist", company="Nexus OS", description="Lead AI content generation and multi-platform distribution strategy.", salary_range="₹8-15 LPA", location="Remote", job_type="full_time", industry="Technology", experience_level="mid"),
                Job(title="Community Growth Manager", company="Nexus OS", description="Build and engage generational community across platforms.", salary_range="₹5-10 LPA", location="Remote", job_type="full_time", industry="Marketing", experience_level="entry")
            ])
        if db.query(Course).count() == 0:
            db.add_all([
                Course(title="AI Content Mastery", description="Complete course on AI-powered content generation and monetization.", instructor="Dr. AI Expert", duration="8 weeks", price=4999.0, level="intermediate"),
                Course(title="Generational Wealth Building", description="From birth to transcendence - building legacy across generations.", instructor="Wealth Mentor", duration="12 weeks", price=9999.0, level="advanced")
            ])
        db.commit()
        db.close()
    except Exception as e:
        print(f"DB Init Error: {e}")

init_db()

app = FastAPI(title="Nexus OS Complete Professional Platform", version="10.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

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

def create_token(data: dict):
    expire = datetime.utcnow() + timedelta(hours=TOKEN_EXPIRE_HOURS)
    to_encode = data.copy()
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)

def verify_token(auth_header: Optional[str]):
    if not auth_header: return None
    try:
        token = auth_header.replace("Bearer ", "")
        return jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    except:
        return None

def get_client_info(request: Request):
    return (request.client.host if request.client else "unknown", request.headers.get("user-agent", "unknown")[:200])

# --- REQUEST MODELS ---
class LoginReq(BaseModel):
    username: str
    password: str
    totp_code: Optional[str] = None

class UltimateAIReq(BaseModel):
    topic: str
    content_type: str = "article"
    industry: str = "Technology"
    platform: str = "general"
    tone: str = "professional"
    length: str = "medium"
    target_audience: str = "general"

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

class CommunityPostReq(BaseModel):
    author: str
    title: str
    content: str
    category: str

class InnovationReq(BaseModel):
    title: str
    description: str
    category: str
    investment_required: float = 0.0

class GenerationalReq(BaseModel):
    person_name: str
    generation: int
    wealth_contribution: float = 0.0
    wisdom_shared: str
    achievements: str

# --- CONTENT ENGINE ---
CONTENT_TEMPLATES = {
    "article": {"structure": ["Introduction", "Background", "Key Points", "Analysis", "Conclusion"], "word_count": {"short": 500, "medium": 1000, "long": 2000, "comprehensive": 3000}},
    "social_post": {"structure": ["Hook", "Main Message", "Call to Action", "Hashtags"], "word_count": {"short": 50, "medium": 150, "long": 300}},
    "video_script": {"structure": ["Hook", "Introduction", "Main Content", "Call to Action", "Outro"], "word_count": {"short": 300, "medium": 800, "long": 1500}},
    "email": {"structure": ["Subject", "Greeting", "Hook", "Content", "CTA", "Signature"], "word_count": {"short": 150, "medium": 300, "long": 500}},
    "blog": {"structure": ["Title", "Introduction", "H2 Sections", "Conclusion", "FAQ"], "word_count": {"short": 800, "medium": 1500, "long": 2500, "comprehensive": 4000}},
}

INDUSTRY_INSIGHTS = {
    "Technology": {"trends": ["AI/ML", "Cloud", "Cybersecurity"], "pain_points": ["Digital transformation", "Talent shortage"], "opportunities": ["Automation", "Data analytics"], "cpm": 5.85, "views_range": (15000, 50000)},
    "Finance": {"trends": ["DeFi", "Crypto", "RegTech"], "pain_points": ["Compliance", "Volatility"], "opportunities": ["Fintech", "Personalized banking"], "cpm": 7.75, "views_range": (10000, 35000)},
    "Health": {"trends": ["Telemedicine", "HealthTech"], "pain_points": ["Access", "Cost"], "opportunities": ["Digital health", "Preventive care"], "cpm": 4.90, "views_range": (20000, 80000)},
    "Education": {"trends": ["EdTech", "Online learning"], "pain_points": ["Engagement", "Accessibility"], "opportunities": ["Corporate training", "Certifications"], "cpm": 5.25, "views_range": (12000, 40000)},
    "Entertainment": {"trends": ["Streaming", "Creator economy"], "pain_points": ["Saturation", "Monetization"], "opportunities": ["Niche content", "Community"], "cpm": 3.50, "views_range": (50000, 200000)},
    "Marketing": {"trends": ["Content marketing", "Influencer"], "pain_points": ["ROI", "CAC"], "opportunities": ["AI marketing", "Omnichannel"], "cpm": 6.20, "views_range": (15000, 60000)},
}

def generate_ultimate_content(req: UltimateAIReq) -> dict:
    industry_data = INDUSTRY_INSIGHTS.get(req.industry, INDUSTRY_INSIGHTS["Technology"])
    template = CONTENT_TEMPLATES.get(req.content_type, CONTENT_TEMPLATES["article"])
    word_count = template["word_count"].get(req.length, 1000)
    title = f"The Complete Guide to {req.topic} in {req.industry}"
    insights = [
        f"📊 TREND: {random.choice(industry_data['trends'])} is reshaping {req.industry}.",
        f"⚠️ CHALLENGE: {random.choice(industry_data['pain_points'])} remains critical.",
        f"💡 OPPORTUNITY: {random.choice(industry_data['opportunities'])} presents growth potential.",
        f"🎯 AUDIENCE: {req.target_audience} responds to {req.tone} messaging."
    ]
    critical_insights = "\n".join(insights)
    content = f"# {title}\n\n"
    for section in template["structure"]:
        content += f"## {section}\n\nThis section covers {section.lower()} for {req.topic} in {req.industry}. Key insights for {req.target_audience}.\n\n"
    format_details = f"Type: {req.content_type} | Industry: {req.industry} | Platform: {req.platform} | Tone: {req.tone} | Length: {word_count} words"
    views = random.randint(industry_data["views_range"][0], industry_data["views_range"][1])
    revenue = round((views / 1000) * industry_data["cpm"], 2)
    return {"title": title, "content": content, "critical_insights": critical_insights, "format_details": format_details, "word_count": word_count, "est_views": views, "est_revenue": revenue}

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
    return {"status": "ok", "message": "Complete Platform working"}

# --- AUTH ---
@app.post("/api/auth/login")
def login(req: LoginReq, request: Request):
    ip, ua = get_client_info(request)
    db = SessionLocal()
    try:
        admin = db.query(Admin).filter(Admin.username == req.username).first()
        if not admin or not bcrypt.checkpw(req.password.encode(), admin.password_hash.encode()):
            log_activity("LOGIN_FAILED", f"User: {req.username}", ip, ua, "system", "failed")
            raise HTTPException(status_code=401, detail="Invalid credentials")
        if admin.totp_enabled:
            if not req.totp_code:
                return {"status": "2fa_required", "message": "Enter 2FA code"}
            totp = pyotp.TOTP(admin.totp_secret)
            if not totp.verify(req.totp_code, valid_window=1):
                raise HTTPException(status_code=401, detail="Invalid 2FA code")
        admin.last_login = datetime.utcnow()
        db.commit()
        token = create_token({"sub": admin.username, "id": admin.id})
        log_activity("LOGIN_SUCCESS", f"User: {req.username}", ip, ua, "admin", "success")
        return {"status": "success", "token": token, "username": admin.username}
    finally:
        db.close()

@app.post("/api/auth/change-password")
def change_password(req: PasswordChangeReq, authorization: str = Header(None)):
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
        return {"status": "success", "message": "Password changed"}
    finally:
        db.close()

@app.get("/api/admin/dashboard")
def admin_dashboard(authorization: str = Header(None)):
    payload = verify_token(authorization)
    if not payload:
        raise HTTPException(status_code=401, detail="Unauthorized")
    db = SessionLocal()
    try:
        s = db.query(Settlement).order_by(Settlement.id.desc()).first() or Settlement()
        return {
            "total_generated": s.total_generated, "total_received": s.total_received,
            "settled": s.settled, "pending": s.pending,
            "total_inquiries": db.query(Inquiry).count(),
            "total_logs": db.query(ActivityLog).count(),
            "total_jobs": db.query(Job).filter(Job.is_active == True).count(),
            "total_courses": db.query(Course).filter(Course.is_published == True).count()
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
        return [{"id": l.id, "action": l.action, "details": l.details, "ip_address": l.ip_address, "user_agent": l.user_agent[:80], "status": l.status, "timestamp": l.created_at.strftime("%Y-%m-%d %H:%M:%S")} for l in logs]
    finally:
        db.close()

# --- ULTIMATE AI ---
@app.post("/api/generate-ultimate-content")
def generate_ultimate_content_endpoint(req: UltimateAIReq):
    try:
        result = generate_ultimate_content(req)
        db = SessionLocal()
        try:
            content = AIContent(title=result["title"], content_type=req.content_type, industry=req.industry, platform=req.platform, content=result["content"], critical_insights=result["critical_insights"], format_details=result["format_details"], est_views=result["est_views"], est_revenue=result["est_revenue"], tone=req.tone, length=req.length)
            db.add(content)
            db.commit()
            db.refresh(content)
            return {"status": "success", "content_id": content.id, "title": result["title"], "content": result["content"], "critical_insights": result["critical_insights"], "format_details": result["format_details"], "metrics": {"views": result["est_views"], "revenue": result["est_revenue"], "word_count": result["word_count"]}}
        finally:
            db.close()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/ai-content")
def ai_content():
    db = SessionLocal()
    try:
        return [{"id": c.id, "title": c.title, "content_type": c.content_type, "industry": c.industry, "platform": c.platform, "views": c.est_views, "revenue": c.est_revenue, "created_at": c.created_at.strftime("%Y-%m-%d %H:%M")} for c in db.query(AIContent).order_by(AIContent.id.desc()).limit(20).all()]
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
        views = int(content.est_views * 0.6)
        db.add(SharedContent(content_id=content.id, title=content.title, platform=req.platform, share_url="#", status="pending", views=views))
        db.commit()
        return {"status": "success", "share_url": "#", "estimated_revenue": round((views / 1000) * 5.0, 2)}
    finally:
        db.close()

@app.get("/api/shared-content")
def shared_content():
    db = SessionLocal()
    try:
        return [{"id": s.id, "title": s.title, "platform": s.platform, "status": s.status, "views": s.views, "actual_revenue": s.actual_revenue} for s in db.query(SharedContent).order_by(SharedContent.id.desc()).limit(20).all()]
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
        if not s: s = Settlement(total_generated=0.0, total_received=0.0, settled=0.0, pending=0.0)
        s.total_generated += req.actual_revenue
        s.total_received += req.actual_revenue
        s.pending += req.actual_revenue
        db.commit()
        return {"status": "success", "actual_revenue": req.actual_revenue}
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
                platform_stats[share.platform] = {"revenue": 0.0, "views": 0, "icon": "📊"}
            platform_stats[share.platform]["revenue"] += share.actual_revenue
            platform_stats[share.platform]["views"] += share.views
        return {"total_generated": s.total_generated, "total_received": s.total_received, "settled": s.settled, "pending": s.pending, "platforms": platform_stats}
    finally:
        db.close()

# --- PAYMENT ---
@app.post("/api/create-payment-link")
def create_payment_link(req: PaymentLinkReq):
    if not razorpay_client:
        raise HTTPException(status_code=500, detail="Razorpay not configured")
    try:
        amount_paise = int(req.amount * 100)
        link = razorpay_client.payment_link.create({"amount": amount_paise, "currency": "INR", "description": req.purpose, "notify": {"email": True}})
        db = SessionLocal()
        try:
            db.add(Payment(payment_link_id=link["id"], payment_link_url=link["short_url"], amount=req.amount, status="created", purpose=req.purpose, customer_email=req.customer_email))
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
        return [{"id": p.id, "amount": p.amount, "status": p.status, "purpose": p.purpose, "link_url": p.payment_link_url, "created_at": p.created_at.strftime("%Y-%m-%d %H:%M")} for p in db.query(Payment).order_by(Payment.id.desc()).limit(30).all()]
    finally:
        db.close()

# --- INQUIRY ---
@app.post("/api/inquiry")
def create_inquiry(req: InquiryReq, request: Request):
    ip, ua = get_client_info(request)
    db = SessionLocal()
    try:
        start = datetime.utcnow()
        inquiry = Inquiry(name=req.name, email=req.email, subject=req.subject, message=req.message, category=req.category, ip_address=ip, user_agent=ua)
        db.add(inquiry)
        db.commit()
        db.refresh(inquiry)
        ai_response = f"Thank you for your inquiry (Ref: #{inquiry.id}). Our team will respond within 24 hours. IP logged for security."
        inquiry.ai_response = ai_response
        inquiry.response_time = (datetime.utcnow() - start).total_seconds()
        db.commit()
        return {"status": "success", "inquiry_id": inquiry.id, "ai_response": ai_response}
    finally:
        db.close()

# --- REFERRAL ---
@app.post("/api/referral/generate")
def generate_referral(req: ReferralReq, request: Request):
    db = SessionLocal()
    try:
        code = f"NXS{random.randint(100000, 999999)}"
        ref = Referral(referral_code=code, email=req.email, referred_by=req.referred_by)
        db.add(ref)
        db.commit()
        return {"status": "success", "referral_code": code, "referral_url": f"{request.base_url}?ref={code}"}
    finally:
        db.close()

# --- JOBS ---
@app.get("/api/jobs")
def get_jobs(industry: Optional[str] = None):
    db = SessionLocal()
    try:
        query = db.query(Job).filter(Job.is_active == True)
        if industry: query = query.filter(Job.industry == industry)
        return [{"id": j.id, "title": j.title, "company": j.company, "description": j.description[:200], "salary_range": j.salary_range, "location": j.location, "job_type": j.job_type, "industry": j.industry, "experience_level": j.experience_level} for j in query.order_by(Job.id.desc()).limit(50).all()]
    finally:
        db.close()

# --- COURSES ---
@app.get("/api/courses")
def get_courses():
    db = SessionLocal()
    try:
        return [{"id": c.id, "title": c.title, "description": c.description[:200], "instructor": c.instructor, "duration": c.duration, "price": c.price, "level": c.level} for c in db.query(Course).filter(Course.is_published == True).order_by(Course.id.desc()).limit(30).all()]
    finally:
        db.close()

# --- BRAND ---
@app.get("/api/brand")
def get_brand():
    db = SessionLocal()
    try:
        brand = db.query(Brand).order_by(Brand.id.desc()).first()
        if not brand: return {"status": "not_found"}
        return {"name": brand.name, "tagline": brand.tagline, "mission": brand.mission, "vision": brand.vision}
    finally:
        db.close()

# --- COMMUNITY ---
@app.post("/api/community")
def create_community_post(req: CommunityPostReq):
    db = SessionLocal()
    try:
        post = CommunityPost(author=req.author, title=req.title, content=req.content, category=req.category)
        db.add(post)
        db.commit()
        return {"status": "success", "post_id": post.id}
    finally:
        db.close()

@app.get("/api/community")
def get_community_posts():
    db = SessionLocal()
    try:
        return [{"id": p.id, "author": p.author, "title": p.title, "content": p.content[:300], "category": p.category, "likes": p.likes, "created_at": p.created_at.strftime("%Y-%m-%d %H:%M")} for p in db.query(CommunityPost).order_by(CommunityPost.id.desc()).limit(30).all()]
    finally:
        db.close()

# --- INNOVATION ---
@app.post("/api/innovation")
def create_innovation(req: InnovationReq):
    db = SessionLocal()
    try:
        innov = Innovation(title=req.title, description=req.description, category=req.category, investment_required=req.investment_required)
        db.add(innov)
        db.commit()
        return {"status": "success", "innovation_id": innov.id}
    finally:
        db.close()

@app.get("/api/innovation")
def get_innovations():
    db = SessionLocal()
    try:
        return [{"id": i.id, "title": i.title, "description": i.description[:200], "category": i.category, "status": i.status, "investment_required": i.investment_required} for i in db.query(Innovation).order_by(Innovation.id.desc()).limit(20).all()]
    finally:
        db.close()

# --- GENERATIONAL ---
@app.post("/api/generational")
def create_generational(req: GenerationalReq):
    db = SessionLocal()
    try:
        record = GenerationalRecord(person_name=req.person_name, generation=req.generation, wealth_contribution=req.wealth_contribution, wisdom_shared=req.wisdom_shared, achievements=req.achievements)
        db.add(record)
        db.commit()
        return {"status": "success", "record_id": record.id}
    finally:
        db.close()

@app.get("/api/generational")
def get_generational():
    db = SessionLocal()
    try:
        records = db.query(GenerationalRecord).order_by(GenerationalRecord.generation.asc()).all()
        total_wealth = sum(r.wealth_contribution for r in records)
        return {"records": [{"id": r.id, "person_name": r.person_name, "generation": r.generation, "wealth_contribution": r.wealth_contribution, "wisdom_shared": r.wisdom_shared, "achievements": r.achievements} for r in records], "total_wealth": total_wealth, "total_generations": len(set(r.generation for r in records))}
    finally:
        db.close()

# --- EXECUTIVE GLOBAL MODULES ---
@app.get("/api/global-benchmark")
def get_global_benchmark():
    db = SessionLocal()
    try:
        return [{"id": b.id, "company_name": b.company_name, "sector": b.sector, "total_revenue_billion": b.total_revenue_billion, "growth_rate_percent": b.growth_rate_percent, "strategic_insight": b.strategic_insight} for b in db.query(GlobalBenchmark).order_by(GlobalBenchmark.total_revenue_billion.desc()).all()]
    finally:
        db.close()

@app.get("/api/policy-insights")
def get_policy_insights(source: Optional[str] = None):
    db = SessionLocal()
    try:
        query = db.query(PolicyInsight)
        if source: query = query.filter(PolicyInsight.source == source)
        return [{"id": p.id, "title": p.title, "source": p.source, "category": p.category, "impact_score": p.impact_score, "description": p.description, "action_item": p.action_item, "created_at": p.created_at.strftime("%Y-%m-%d")} for p in query.order_by(PolicyInsight.impact_score.desc()).limit(20).all()]
    finally:
        db.close()

@app.post("/api/organization-review")
def create_org_review(org_name: str, org_type: str, rating: float, review_text: str, economic_impact: str = "", leadership_note: str = ""):
    db = SessionLocal()
    try:
        review = OrganizationReview(org_name=org_name, org_type=org_type, rating=rating, review_text=review_text, economic_impact=economic_impact, leadership_note=leadership_note)
        db.add(review)
        db.commit()
        return {"status": "success", "review_id": review.id}
    finally:
        db.close()

@app.get("/api/organization-reviews")
def get_org_reviews(org_type: Optional[str] = None):
    db = SessionLocal()
    try:
        query = db.query(OrganizationReview)
        if org_type: query = query.filter(OrganizationReview.org_type == org_type)
        return [{"id": r.id, "org_name": r.org_name, "org_type": r.org_type, "rating": r.rating, "review_text": r.review_text, "economic_impact": r.economic_impact, "leadership_note": r.leadership_note, "created_at": r.created_at.strftime("%Y-%m-%d")} for r in query.order_by(OrganizationReview.id.desc()).limit(30).all()]
    finally:
        db.close()

# --- LEGAL ---
@app.get("/privacy", response_class=HTMLResponse)
def privacy():
    return """<!DOCTYPE html><html><head><meta charset="UTF-8"><title>Privacy Policy</title><style>body{background:#0f172a;color:#e2e8f0;padding:40px;font-family:sans-serif;max-width:800px;margin:auto;line-height:1.6}h1,h2{color:#38bdf8}</style></head><body><h1>🔒 Privacy Policy</h1><p>We collect minimal data for service delivery and security. All data is encrypted. Contact: privacy@nexusos.com</p></body></html>"""

@app.get("/terms", response_class=HTMLResponse)
def terms():
    return """<!DOCTYPE html><html><head><meta charset="UTF-8"><title>Terms</title><style>body{background:#0f172a;color:#e2e8f0;padding:40px;font-family:sans-serif;max-width:800px;margin:auto;line-height:1.6}h1,h2{color:#38bdf8}</style></head><body><h1>📜 Terms of Service</h1><p>By using Nexus OS, you agree to these terms. Service provided "as is". Contact: legal@nexusos.com</p></body></html>"""
