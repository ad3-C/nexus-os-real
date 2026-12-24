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
from typing import Optional, List
from fastapi import FastAPI, HTTPException, Request, Header
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy import create_engine, Column, Integer, String, Float, DateTime, Text, Boolean, ForeignKey
from sqlalchemy.orm import declarative_base, sessionmaker, relationship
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

# NEW: Employment & Jobs
class Job(Base):
    __tablename__ = "jobs"
    id = Column(Integer, primary_key=True)
    title = Column(String)
    company = Column(String)
    description = Column(Text)
    requirements = Column(Text)
    salary_range = Column(String)
    location = Column(String)
    job_type = Column(String)  # full_time, part_time, contract, remote
    industry = Column(String)
    experience_level = Column(String)  # entry, mid, senior, executive
    skills_required = Column(Text)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    application_deadline = Column(DateTime, nullable=True)

class JobApplication(Base):
    __tablename__ = "job_applications"
    id = Column(Integer, primary_key=True)
    job_id = Column(Integer)
    applicant_name = Column(String)
    applicant_email = Column(String)
    resume_url = Column(String, nullable=True)
    cover_letter = Column(Text)
    status = Column(String, default="applied")  # applied, reviewed, shortlisted, rejected, hired
    applied_at = Column(DateTime, default=datetime.utcnow)

# NEW: Skills & Learning
class Skill(Base):
    __tablename__ = "skills"
    id = Column(Integer, primary_key=True)
    name = Column(String)
    category = Column(String)  # technical, soft, creative, business
    description = Column(Text)
    level = Column(String)  # beginner, intermediate, advanced, expert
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
    skills_covered = Column(Text)
    is_published = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)

# NEW: Brand Management
class Brand(Base):
    __tablename__ = "brands"
    id = Column(Integer, primary_key=True)
    name = Column(String)
    tagline = Column(String)
    mission = Column(Text)
    vision = Column(Text)
    values = Column(Text)
    brand_colors = Column(String)
    brand_fonts = Column(String)
    logo_url = Column(String, nullable=True)
    brand_guidelines = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)

# NEW: Generational Wealth
class GenerationalRecord(Base):
    __tablename__ = "generational_records"
    id = Column(Integer, primary_key=True)
    person_name = Column(String)
    generation = Column(Integer)  # 1, 2, 3...
    parent_id = Column(Integer, nullable=True)
    wealth_contribution = Column(Float, default=0.0)
    wisdom_shared = Column(Text)
    achievements = Column(Text)
    birth_year = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

# NEW: Mentorship
class Mentorship(Base):
    __tablename__ = "mentorships"
    id = Column(Integer, primary_key=True)
    mentor_name = Column(String)
    mentee_name = Column(String)
    area = Column(String)
    duration_months = Column(Integer)
    status = Column(String, default="active")
    goals = Column(Text)
    progress = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)

# NEW: Community
class CommunityPost(Base):
    __tablename__ = "community_posts"
    id = Column(Integer, primary_key=True)
    author = Column(String)
    title = Column(String)
    content = Column(Text)
    category = Column(String)  # discussion, question, success_story, resource
    likes = Column(Integer, default=0)
    comments_count = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.utcnow)

# NEW: Innovation & R&D
class Innovation(Base):
    __tablename__ = "innovations"
    id = Column(Integer, primary_key=True)
    title = Column(String)
    description = Column(Text)
    category = Column(String)  # product, process, service, business_model
    status = Column(String, default="idea")  # idea, research, development, launched
    investment_required = Column(Float, default=0.0)
    potential_impact = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)

# NEW: Manufacturing & Production
class Production(Base):
    __tablename__ = "productions"
    id = Column(Integer, primary_key=True)
    product_name = Column(String)
    description = Column(Text)
    quantity = Column(Integer, default=0)
    unit_cost = Column(Float, default=0.0)
    total_cost = Column(Float, default=0.0)
    status = Column(String, default="planned")  # planned, in_progress, completed
    created_at = Column(DateTime, default=datetime.utcnow)

# NEW: Notifications
class Notification(Base):
    __tablename__ = "notifications"
    id = Column(Integer, primary_key=True)
    user_email = Column(String)
    title = Column(String)
    message = Column(Text)
    type = Column(String)  # job, payment, content, system
    is_read = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)

# NEW: Documents
class Document(Base):
    __tablename__ = "documents"
    id = Column(Integer, primary_key=True)
    title = Column(String)
    description = Column(Text)
    category = Column(String)  # legal, financial, technical, marketing
    file_url = Column(String)
    uploaded_by = Column(String)
    created_at = Column(DateTime, default=datetime.utcnow)

# NEW: Events & Calendar
class Event(Base):
    __tablename__ = "events"
    id = Column(Integer, primary_key=True)
    title = Column(String)
    description = Column(Text)
    event_date = Column(DateTime)
    event_type = Column(String)  # webinar, workshop, meetup, conference
    location = Column(String)
    is_virtual = Column(Boolean, default=False)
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
        if db.query(Brand).count() == 0:
            db.add(Brand(
                name="Nexus OS",
                tagline="Empowering Generations Through Innovation",
                mission="To create sustainable wealth and wisdom across generations through AI-powered content and opportunities",
                vision="A world where every individual has access to tools for generational growth",
                values="Innovation, Transparency, Fairness, Sustainability, Community",
                brand_colors="#38bdf8, #8b5cf6, #10b981",
                brand_fonts="Inter, Sans-serif",
                brand_guidelines="Professional, clean, modern, accessible"
            ))
        db.commit()
        db.close()
    except Exception as e:
        print(f"DB Init Error: {e}")

init_db()

app = FastAPI(title="Nexus OS Complete Professional Platform", version="9.0")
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

class UltimateAIReq(BaseModel):
    topic: str
    content_type: str = "article"
    industry: str = "Technology"
    platform: str = "general"
    tone: str = "professional"
    length: str = "medium"
    target_audience: str = "general"
    key_points: Optional[str] = None
    call_to_action: Optional[str] = None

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

class JobReq(BaseModel):
    title: str
    company: str
    description: str
    requirements: str
    salary_range: str
    location: str
    job_type: str
    industry: str
    experience_level: str
    skills_required: str

class JobApplicationReq(BaseModel):
    job_id: int
    applicant_name: str
    applicant_email: str
    cover_letter: str

class CourseReq(BaseModel):
    title: str
    description: str
    instructor: str
    duration: str
    price: float
    level: str
    skills_covered: str

class BrandReq(BaseModel):
    name: str
    tagline: str
    mission: str
    vision: str
    values: str
    brand_colors: str
    brand_fonts: str
    brand_guidelines: str

class GenerationalReq(BaseModel):
    person_name: str
    generation: int
    parent_id: Optional[int] = None
    wealth_contribution: float
    wisdom_shared: str
    achievements: str
    birth_year: Optional[int] = None

class MentorshipReq(BaseModel):
    mentor_name: str
    mentee_name: str
    area: str
    duration_months: int
    goals: str

class CommunityPostReq(BaseModel):
    author: str
    title: str
    content: str
    category: str

class InnovationReq(BaseModel):
    title: str
    description: str
    category: str
    investment_required: float
    potential_impact: str

class ProductionReq(BaseModel):
    product_name: str
    description: str
    quantity: int
    unit_cost: float

class NotificationReq(BaseModel):
    user_email: str
    title: str
    message: str
    type: str

class DocumentReq(BaseModel):
    title: str
    description: str
    category: str
    file_url: str
    uploaded_by: str

class EventReq(BaseModel):
    title: str
    description: str
    event_date: str
    event_type: str
    location: str
    is_virtual: bool

# --- CONTENT TEMPLATES ---
CONTENT_TEMPLATES = {
    "article": {"structure": ["Introduction", "Background", "Key Points", "Analysis", "Conclusion"], "word_count": {"short": 500, "medium": 1000, "long": 2000, "comprehensive": 3000}},
    "social_post": {"structure": ["Hook", "Main Message", "Call to Action", "Hashtags"], "word_count": {"short": 50, "medium": 150, "long": 300}},
    "video_script": {"structure": ["Hook", "Introduction", "Main Content", "Call to Action", "Outro"], "word_count": {"short": 300, "medium": 800, "long": 1500}},
    "email": {"structure": ["Subject Line", "Greeting", "Opening Hook", "Main Content", "Call to Action", "Signature"], "word_count": {"short": 150, "medium": 300, "long": 500}},
    "blog": {"structure": ["Catchy Title", "Introduction", "H2 Sections", "Conclusion", "FAQ"], "word_count": {"short": 800, "medium": 1500, "long": 2500, "comprehensive": 4000}},
}

INDUSTRY_INSIGHTS = {
    "Technology": {"trends": ["AI/ML", "Cloud Computing", "Cybersecurity", "Blockchain"], "pain_points": ["Digital transformation", "Talent shortage"], "opportunities": ["Automation", "Data analytics"], "cpm": 5.85, "views_range": (15000, 50000)},
    "Finance": {"trends": ["DeFi", "Cryptocurrency", "RegTech"], "pain_points": ["Regulatory compliance", "Market volatility"], "opportunities": ["Fintech innovation", "Personalized banking"], "cpm": 7.75, "views_range": (10000, 35000)},
    "Health": {"trends": ["Telemedicine", "HealthTech", "Personalized medicine"], "pain_points": ["Healthcare access", "Cost management"], "opportunities": ["Digital health platforms", "Preventive care"], "cpm": 4.90, "views_range": (20000, 80000)},
    "Education": {"trends": ["EdTech", "Online learning", "Microlearning"], "pain_points": ["Student engagement", "Accessibility"], "opportunities": ["Corporate training", "Certification programs"], "cpm": 5.25, "views_range": (12000, 40000)},
    "Entertainment": {"trends": ["Streaming", "Interactive content", "Creator economy"], "pain_points": ["Content saturation", "Monetization"], "opportunities": ["Niche content", "Community building"], "cpm": 3.50, "views_range": (50000, 200000)},
    "Marketing": {"trends": ["Content marketing", "Influencer marketing", "Personalization"], "pain_points": ["ROI measurement", "Customer acquisition cost"], "opportunities": ["AI-powered marketing", "Omnichannel strategies"], "cpm": 6.20, "views_range": (15000, 60000)},
}

def generate_ultimate_content(req: UltimateAIReq) -> dict:
    industry_data = INDUSTRY_INSIGHTS.get(req.industry, INDUSTRY_INSIGHTS["Technology"])
    template = CONTENT_TEMPLATES.get(req.content_type, CONTENT_TEMPLATES["article"])
    word_count = template["word_count"].get(req.length, 1000)
    
    title = f"The Complete Guide to {req.topic} in {req.industry}"
    
    insights = []
    insights.append(f"📊 TREND: {random.choice(industry_data['trends'])} is reshaping {req.industry}.")
    insights.append(f"⚠️ CHALLENGE: {random.choice(industry_data['pain_points'])} remains critical.")
    insights.append(f"💡 OPPORTUNITY: {random.choice(industry_data['opportunities'])} presents growth potential.")
    insights.append(f"🎯 AUDIENCE: {req.target_audience} responds to {req.tone} messaging.")
    critical_insights = "\n".join(insights)
    
    content = f"# {title}\n\n"
    for section in template["structure"]:
        content += f"## {section}\n\n"
        content += f"This section covers {section.lower()} for {req.topic} in {req.industry}. "
        content += f"Key insights and actionable strategies are provided for {req.target_audience}.\n\n"
    
    format_details = f"Type: {req.content_type} | Industry: {req.industry} | Platform: {req.platform} | Tone: {req.tone} | Length: {word_count} words"
    
    views = random.randint(industry_data["views_range"][0], industry_data["views_range"][1])
    revenue = round((views / 1000) * industry_data["cpm"], 2)
    
    return {
        "title": title,
        "content": content,
        "critical_insights": critical_insights,
        "format_details": format_details,
        "word_count": word_count,
        "est_views": views,
        "est_revenue": revenue
    }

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
    return {"status": "ok", "message": "Complete Professional Platform working"}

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
            "total_generated": s.total_generated,
            "total_received": s.total_received,
            "settled": s.settled,
            "pending": s.pending,
            "total_inquiries": db.query(Inquiry).count(),
            "total_logs": db.query(ActivityLog).count(),
            "total_jobs": db.query(Job).filter(Job.is_active == True).count(),
            "total_courses": db.query(Course).filter(Course.is_published == True).count(),
            "total_innovations": db.query(Innovation).count(),
            "total_community_posts": db.query(CommunityPost).count()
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
            "status": l.status, "timestamp": l.created_at.strftime("%Y-%m-%d %H:%M:%S")
        } for l in logs]
    finally:
        db.close()

# --- ULTIMATE AI ---
@app.post("/api/generate-ultimate-content")
def generate_ultimate_content_endpoint(req: UltimateAIReq):
    try:
        result = generate_ultimate_content(req)
        db = SessionLocal()
        try:
            content = AIContent(
                title=result["title"], content_type=req.content_type, industry=req.industry,
                platform=req.platform, content=result["content"], critical_insights=result["critical_insights"],
                format_details=result["format_details"], est_views=result["est_views"],
                est_revenue=result["est_revenue"], tone=req.tone, length=req.length
            )
            db.add(content)
            db.commit()
            db.refresh(content)
            return {
                "status": "success", "content_id": content.id, "title": result["title"],
                "content": result["content"], "critical_insights": result["critical_insights"],
                "format_details": result["format_details"],
                "metrics": {"views": result["est_views"], "revenue": result["est_revenue"], "word_count": result["word_count"]}
            }
        finally:
            db.close()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/ai-content")
def ai_content():
    db = SessionLocal()
    try:
        return [{
            "id": c.id, "title": c.title, "content_type": c.content_type, "industry": c.industry,
            "platform": c.platform, "views": c.est_views, "revenue": c.est_revenue,
            "created_at": c.created_at.strftime("%Y-%m-%d %H:%M")
        } for c in db.query(AIContent).order_by(AIContent.id.desc()).limit(20).all()]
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
        if not s:
            s = Settlement(total_generated=0.0, total_received=0.0, settled=0.0, pending=0.0)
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
        return {
            "total_generated": s.total_generated, "total_received": s.total_received,
            "settled": s.settled, "pending": s.pending, "platforms": platform_stats
        }
    finally:
        db.close()

# --- PAYMENT ---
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
            "link_url": p.payment_link_url, "created_at": p.created_at.strftime("%Y-%m-%d %H:%M")
        } for p in db.query(Payment).order_by(Payment.id.desc()).limit(30).all()]
    finally:
        db.close()

# --- INQUIRY ---
@app.post("/api/inquiry")
def create_inquiry(req: InquiryReq, request: Request):
    ip, ua = get_client_info(request)
    db = SessionLocal()
    try:
        start = datetime.utcnow()
        inquiry = Inquiry(
            name=req.name, email=req.email, subject=req.subject,
            message=req.message, category=req.category, ip_address=ip, user_agent=ua
        )
        db.add(inquiry)
        db.commit()
        db.refresh(inquiry)
        ai_response = f"Thank you for your inquiry (Ref: #{inquiry.id}). Our team will respond within 24 hours."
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
@app.post("/api/jobs")
def create_job(req: JobReq):
    db = SessionLocal()
    try:
        job = Job(
            title=req.title, company=req.company, description=req.description,
            requirements=req.requirements, salary_range=req.salary_range,
            location=req.location, job_type=req.job_type, industry=req.industry,
            experience_level=req.experience_level, skills_required=req.skills_required
        )
        db.add(job)
        db.commit()
        return {"status": "success", "job_id": job.id}
    finally:
        db.close()

@app.get("/api/jobs")
def get_jobs(industry: Optional[str] = None, job_type: Optional[str] = None):
    db = SessionLocal()
    try:
        query = db.query(Job).filter(Job.is_active == True)
        if industry:
            query = query.filter(Job.industry == industry)
        if job_type:
            query = query.filter(Job.job_type == job_type)
        jobs = query.order_by(Job.id.desc()).limit(50).all()
        return [{
            "id": j.id, "title": j.title, "company": j.company, "description": j.description[:200],
            "salary_range": j.salary_range, "location": j.location, "job_type": j.job_type,
            "industry": j.industry, "experience_level": j.experience_level,
            "created_at": j.created_at.strftime("%Y-%m-%d")
        } for j in jobs]
    finally:
        db.close()

@app.post("/api/jobs/apply")
def apply_job(req: JobApplicationReq):
    db = SessionLocal()
    try:
        app = JobApplication(
            job_id=req.job_id, applicant_name=req.applicant_name,
            applicant_email=req.applicant_email, cover_letter=req.cover_letter
        )
        db.add(app)
        db.commit()
        return {"status": "success", "application_id": app.id}
    finally:
        db.close()

# --- COURSES ---
@app.post("/api/courses")
def create_course(req: CourseReq):
    db = SessionLocal()
    try:
        course = Course(
            title=req.title, description=req.description, instructor=req.instructor,
            duration=req.duration, price=req.price, level=req.level, skills_covered=req.skills_covered
        )
        db.add(course)
        db.commit()
        return {"status": "success", "course_id": course.id}
    finally:
        db.close()

@app.get("/api/courses")
def get_courses():
    db = SessionLocal()
    try:
        return [{
            "id": c.id, "title": c.title, "description": c.description[:200],
            "instructor": c.instructor, "duration": c.duration, "price": c.price,
            "level": c.level, "created_at": c.created_at.strftime("%Y-%m-%d")
        } for c in db.query(Course).filter(Course.is_published == True).order_by(Course.id.desc()).limit(30).all()]
    finally:
        db.close()

# --- BRAND ---
@app.get("/api/brand")
def get_brand():
    db = SessionLocal()
    try:
        brand = db.query(Brand).order_by(Brand.id.desc()).first()
        if not brand:
            return {"status": "not_found"}
        return {
            "name": brand.name, "tagline": brand.tagline, "mission": brand.mission,
            "vision": brand.vision, "values": brand.values, "brand_colors": brand.brand_colors,
            "brand_fonts": brand.brand_fonts, "brand_guidelines": brand.brand_guidelines
        }
    finally:
        db.close()

# --- GENERATIONAL ---
@app.post("/api/generational")
def create_generational(req: GenerationalReq):
    db = SessionLocal()
    try:
        record = GenerationalRecord(
            person_name=req.person_name, generation=req.generation, parent_id=req.parent_id,
            wealth_contribution=req.wealth_contribution, wisdom_shared=req.wisdom_shared,
            achievements=req.achievements, birth_year=req.birth_year
        )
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
        return {
            "records": [{
                "id": r.id, "person_name": r.person_name, "generation": r.generation,
                "wealth_contribution": r.wealth_contribution, "wisdom_shared": r.wisdom_shared,
                "achievements": r.achievements
            } for r in records],
            "total_wealth": total_wealth,
            "total_generations": len(set(r.generation for r in records))
        }
    finally:
        db.close()

# --- MENTORSHIP ---
@app.post("/api/mentorship")
def create_mentorship(req: MentorshipReq):
    db = SessionLocal()
    try:
        m = Mentorship(
            mentor_name=req.mentor_name, mentee_name=req.mentee_name,
            area=req.area, duration_months=req.duration_months, goals=req.goals
        )
        db.add(m)
        db.commit()
        return {"status": "success", "mentorship_id": m.id}
    finally:
        db.close()

@app.get("/api/mentorship")
def get_mentorships():
    db = SessionLocal()
    try:
        return [{
            "id": m.id, "mentor_name": m.mentor_name, "mentee_name": m.mentee_name,
            "area": m.area, "duration_months": m.duration_months, "status": m.status,
            "goals": m.goals
        } for m in db.query(Mentorship).order_by(Mentorship.id.desc()).limit(20).all()]
    finally:
        db.close()

# --- COMMUNITY ---
@app.post("/api/community")
def create_community_post(req: CommunityPostReq):
    db = SessionLocal()
    try:
        post = CommunityPost(
            author=req.author, title=req.title, content=req.content, category=req.category
        )
        db.add(post)
        db.commit()
        return {"status": "success", "post_id": post.id}
    finally:
        db.close()

@app.get("/api/community")
def get_community_posts():
    db = SessionLocal()
    try:
        return [{
            "id": p.id, "author": p.author, "title": p.title, "content": p.content[:300],
            "category": p.category, "likes": p.likes, "comments_count": p.comments_count,
            "created_at": p.created_at.strftime("%Y-%m-%d %H:%M")
        } for p in db.query(CommunityPost).order_by(CommunityPost.id.desc()).limit(30).all()]
    finally:
        db.close()

# --- INNOVATION ---
@app.post("/api/innovation")
def create_innovation(req: InnovationReq):
    db = SessionLocal()
    try:
        innov = Innovation(
            title=req.title, description=req.description, category=req.category,
            investment_required=req.investment_required, potential_impact=req.potential_impact
        )
        db.add(innov)
        db.commit()
        return {"status": "success", "innovation_id": innov.id}
    finally:
        db.close()

@app.get("/api/innovation")
def get_innovations():
    db = SessionLocal()
    try:
        return [{
            "id": i.id, "title": i.title, "description": i.description[:200],
            "category": i.category, "status": i.status, "investment_required": i.investment_required,
            "potential_impact": i.potential_impact
        } for i in db.query(Innovation).order_by(Innovation.id.desc()).limit(20).all()]
    finally:
        db.close()

# --- PRODUCTION ---
@app.post("/api/production")
def create_production(req: ProductionReq):
    db = SessionLocal()
    try:
        prod = Production(
            product_name=req.product_name, description=req.description,
            quantity=req.quantity, unit_cost=req.unit_cost, total_cost=req.quantity * req.unit_cost
        )
        db.add(prod)
        db.commit()
        return {"status": "success", "production_id": prod.id}
    finally:
        db.close()

@app.get("/api/production")
def get_productions():
    db = SessionLocal()
    try:
        return [{
            "id": p.id, "product_name": p.product_name, "description": p.description[:200],
            "quantity": p.quantity, "unit_cost": p.unit_cost, "total_cost": p.total_cost,
            "status": p.status
        } for p in db.query(Production).order_by(Production.id.desc()).limit(20).all()]
    finally:
        db.close()

# --- NOTIFICATIONS ---
@app.get("/api/notifications/{email}")
def get_notifications(email: str):
    db = SessionLocal()
    try:
        return [{
            "id": n.id, "title": n.title, "message": n.message, "type": n.type,
            "is_read": n.is_read, "created_at": n.created_at.strftime("%Y-%m-%d %H:%M")
        } for n in db.query(Notification).filter(Notification.user_email == email).order_by(Notification.id.desc()).limit(20).all()]
    finally:
        db.close()

# --- EVENTS ---
@app.post("/api/events")
def create_event(req: EventReq):
    db = SessionLocal()
    try:
        event_date = datetime.strptime(req.event_date, "%Y-%m-%d %H:%M")
        event = Event(
            title=req.title, description=req.description, event_date=event_date,
            event_type=req.event_type, location=req.location, is_virtual=req.is_virtual
        )
        db.add(event)
        db.commit()
        return {"status": "success", "event_id": event.id}
    finally:
        db.close()

@app.get("/api/events")
def get_events():
    db = SessionLocal()
    try:
        return [{
            "id": e.id, "title": e.title, "description": e.description[:200],
            "event_date": e.event_date.strftime("%Y-%m-%d %H:%M"), "event_type": e.event_type,
            "location": e.location, "is_virtual": e.is_virtual
        } for e in db.query(Event).filter(Event.event_date >= datetime.utcnow()).order_by(Event.event_date.asc()).limit(20).all()]
    finally:
        db.close()

# --- LEGAL ---
@app.get("/privacy", response_class=HTMLResponse)
def privacy():
    return """<!DOCTYPE html><html><head><meta charset="UTF-8"><title>Privacy Policy</title>
<style>body{background:#0f172a;color:#e2e8f0;padding:40px;font-family:sans-serif;max-width:800px;margin:auto;line-height:1.6}h1,h2{color:#38bdf8}</style></head>
<body><h1>🔒 Privacy Policy</h1><p>We collect minimal data for service delivery and security. All data is encrypted. Contact: privacy@nexusos.com</p></body></html>"""

@app.get("/terms", response_class=HTMLResponse)
def terms():
    return """<!DOCTYPE html><html><head><meta charset="UTF-8"><title>Terms</title>
<style>body{background:#0f172a;color:#e2e8f0;padding:40px;font-family:sans-serif;max-width:800px;margin:auto;line-height:1.6}h1,h2{color:#38bdf8}</style></head>
<body><h1>📜 Terms of Service</h1><p>By using Nexus OS, you agree to these terms. Service provided "as is". Contact: legal@nexusos.com</p></body></html>"""
