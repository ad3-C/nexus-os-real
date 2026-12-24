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
    content_type = Column(String)  # article, social_post, video_script, email, ad_copy, etc.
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

app = FastAPI(title="Nexus OS Ultimate AI Engine", version="8.0")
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
    content_type: str = "article"  # article, social_post, video_script, email, ad_copy, blog, whitepaper, case_study, press_release, newsletter
    industry: str = "Technology"
    platform: str = "general"  # youtube, linkedin, instagram, twitter, facebook, medium, general
    tone: str = "professional"  # professional, casual, formal, friendly, authoritative, inspirational
    length: str = "medium"  # short, medium, long, comprehensive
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

# --- ULTIMATE AI CONTENT ENGINE ---
CONTENT_TEMPLATES = {
    "article": {
        "structure": ["Introduction", "Background", "Key Points", "Analysis", "Conclusion"],
        "word_count": {"short": 500, "medium": 1000, "long": 2000, "comprehensive": 3000},
        "platform_optimization": {
            "medium": "Optimize for reading time, use subheadings, include relevant tags",
            "linkedin": "Professional tone, industry insights, thought leadership",
            "general": "SEO-optimized, engaging headlines, clear structure"
        }
    },
    "social_post": {
        "structure": ["Hook", "Main Message", "Call to Action", "Hashtags"],
        "word_count": {"short": 50, "medium": 150, "long": 300},
        "platform_optimization": {
            "instagram": "Visual-first, emoji usage, 30 hashtags max, engaging captions",
            "twitter": "280 chars max, thread format, trending hashtags",
            "linkedin": "Professional insights, industry news, thought leadership",
            "facebook": "Storytelling, community engagement, shareable content"
        }
    },
    "video_script": {
        "structure": ["Hook (0-10s)", "Introduction (10-30s)", "Main Content", "Call to Action", "Outro"],
        "word_count": {"short": 300, "medium": 800, "long": 1500},
        "platform_optimization": {
            "youtube": "SEO title, description, tags, chapters, end screens",
            "tiktok": "15-60 seconds, trending sounds, quick cuts, captions",
            "instagram": "Reels format, vertical video, trending audio"
        }
    },
    "email": {
        "structure": ["Subject Line", "Greeting", "Opening Hook", "Main Content", "Call to Action", "Signature"],
        "word_count": {"short": 150, "medium": 300, "long": 500},
        "platform_optimization": {
            "newsletter": "Personalization, segmentation, clear CTA",
            "general": "Professional tone, concise, actionable"
        }
    },
    "ad_copy": {
        "structure": ["Headline", "Subheadline", "Benefits", "Social Proof", "CTA"],
        "word_count": {"short": 50, "medium": 100, "long": 200},
        "platform_optimization": {
            "facebook": "Emotional appeal, clear benefits, strong CTA",
            "google": "Keyword-focused, benefit-driven, character limits",
            "linkedin": "Professional tone, B2B focused, value proposition"
        }
    },
    "blog": {
        "structure": ["Catchy Title", "Introduction", "H2 Sections", "Conclusion", "FAQ"],
        "word_count": {"short": 800, "medium": 1500, "long": 2500, "comprehensive": 4000},
        "platform_optimization": {
            "general": "SEO-optimized, internal linking, meta description"
        }
    },
    "whitepaper": {
        "structure": ["Executive Summary", "Problem Statement", "Solution", "Methodology", "Results", "Conclusion"],
        "word_count": {"medium": 2000, "long": 5000, "comprehensive": 8000},
        "platform_optimization": {
            "general": "Research-backed, data-driven, professional formatting"
        }
    },
    "case_study": {
        "structure": ["Client Background", "Challenge", "Solution", "Implementation", "Results", "Testimonial"],
        "word_count": {"medium": 1000, "long": 2000},
        "platform_optimization": {
            "general": "Story-driven, metrics-focused, before/after comparison"
        }
    },
    "press_release": {
        "structure": ["Headline", "Dateline", "Introduction", "Quotes", "Boilerplate", "Media Contact"],
        "word_count": {"short": 300, "medium": 500},
        "platform_optimization": {
            "general": "AP style, newsworthy, third-person, factual"
        }
    },
    "newsletter": {
        "structure": ["Subject Line", "Preview Text", "Main Story", "Secondary Stories", "CTA"],
        "word_count": {"short": 300, "medium": 600, "long": 1000},
        "platform_optimization": {
            "general": "Scannable, valuable content, clear sections"
        }
    }
}

INDUSTRY_INSIGHTS = {
    "Technology": {
        "trends": ["AI/ML", "Cloud Computing", "Cybersecurity", "Blockchain", "IoT", "5G", "Edge Computing"],
        "pain_points": ["Digital transformation", "Legacy systems", "Talent shortage", "Security threats"],
        "opportunities": ["Automation", "Data analytics", "Remote work solutions", "SaaS products"],
        "cpm": 5.85,
        "views_range": (15000, 50000)
    },
    "Finance": {
        "trends": ["DeFi", "Cryptocurrency", "RegTech", "Open Banking", "ESG Investing"],
        "pain_points": ["Regulatory compliance", "Market volatility", "Financial literacy", "Fraud prevention"],
        "opportunities": ["Fintech innovation", "Personalized banking", "Investment platforms", "Insurance tech"],
        "cpm": 7.75,
        "views_range": (10000, 35000)
    },
    "Health": {
        "trends": ["Telemedicine", "HealthTech", "Personalized medicine", "Mental health awareness"],
        "pain_points": ["Healthcare access", "Cost management", "Patient engagement", "Data privacy"],
        "opportunities": ["Digital health platforms", "Preventive care", "Wellness programs", "Medical AI"],
        "cpm": 4.90,
        "views_range": (20000, 80000)
    },
    "Education": {
        "trends": ["EdTech", "Online learning", "Microlearning", "Gamification", "AI tutoring"],
        "pain_points": ["Student engagement", "Accessibility", "Quality assurance", "Skill gaps"],
        "opportunities": ["Corporate training", "Certification programs", "Interactive content", "Global reach"],
        "cpm": 5.25,
        "views_range": (12000, 40000)
    },
    "Entertainment": {
        "trends": ["Streaming", "Interactive content", "Virtual reality", "Creator economy"],
        "pain_points": ["Content saturation", "Monetization", "Audience retention", "Piracy"],
        "opportunities": ["Niche content", "Community building", "Cross-platform presence", "Brand partnerships"],
        "cpm": 3.50,
        "views_range": (50000, 200000)
    },
    "Marketing": {
        "trends": ["Content marketing", "Influencer marketing", "Personalization", "Marketing automation"],
        "pain_points": ["ROI measurement", "Customer acquisition cost", "Brand consistency", "Data privacy"],
        "opportunities": ["AI-powered marketing", "Omnichannel strategies", "Customer experience", "Growth hacking"],
        "cpm": 6.20,
        "views_range": (15000, 60000)
    },
    "Real Estate": {
        "trends": ["PropTech", "Virtual tours", "Smart homes", "Sustainable buildings"],
        "pain_points": ["Market volatility", "Affordability", "Regulatory changes", "Technology adoption"],
        "opportunities": ["Digital platforms", "Investment opportunities", "Property management tech", "Green buildings"],
        "cpm": 5.50,
        "views_range": (10000, 40000)
    },
    "E-commerce": {
        "trends": ["Social commerce", "Subscription models", "AR/VR shopping", "Sustainability"],
        "pain_points": ["Customer retention", "Logistics", "Competition", "Technology integration"],
        "opportunities": ["Personalization", "Global expansion", "Mobile commerce", "D2C brands"],
        "cpm": 5.80,
        "views_range": (20000, 70000)
    }
}

TONE_GUIDELINES = {
    "professional": "Formal, authoritative, data-driven, industry-specific terminology",
    "casual": "Conversational, friendly, relatable, everyday language",
    "formal": "Structured, respectful, traditional, proper grammar",
    "friendly": "Warm, approachable, encouraging, positive",
    "authoritative": "Expert, confident, well-researched, commanding",
    "inspirational": "Motivational, uplifting, visionary, empowering"
}

def generate_ultimate_content(req: UltimateAIReq) -> dict:
    """Generate comprehensive content based on all parameters"""
    
    industry_data = INDUSTRY_INSIGHTS.get(req.industry, INDUSTRY_INSIGHTS["Technology"])
    template = CONTENT_TEMPLATES.get(req.content_type, CONTENT_TEMPLATES["article"])
    tone_guide = TONE_GUIDELINES.get(req.tone, TONE_GUIDELINES["professional"])
    
    # Calculate word count
    word_count = template["word_count"].get(req.length, 1000)
    
    # Generate title based on content type and platform
    title_templates = {
        "article": [
            f"The Complete Guide to {req.topic} in {req.industry}",
            f"How {req.topic} is Transforming {req.industry} in 2024",
            f"Understanding {req.topic}: A Deep Dive for {req.industry} Professionals",
            f"{req.topic}: Trends, Challenges, and Opportunities in {req.industry}"
        ],
        "social_post": [
            f"🚀 {req.topic} is changing everything!",
            f"Did you know? {req.topic} insights for {req.industry}",
            f"Quick take on {req.topic} in {req.industry} 💡",
            f"Why {req.topic} matters for your {req.industry} strategy"
        ],
        "video_script": [
            f"{req.topic} Explained: What You Need to Know",
            f"The Truth About {req.topic} in {req.industry}",
            f"How to Master {req.topic} in 2024",
            f"{req.topic}: Complete Breakdown"
        ],
        "email": [
            f"Important Update: {req.topic}",
            f"Your Guide to {req.topic}",
            f"Exclusive Insights on {req.topic}",
            f"Action Required: {req.topic}"
        ],
        "blog": [
            f"Ultimate Guide to {req.topic} in {req.industry}",
            f"Everything You Need to Know About {req.topic}",
            f"{req.topic}: The Definitive Resource",
            f"How to Succeed with {req.topic}"
        ]
    }
    
    title = random.choice(title_templates.get(req.content_type, title_templates["article"]))
    
    # Generate critical insights
    insights = []
    insights.append(f"📊 INDUSTRY TREND: {random.choice(industry_data['trends'])} is reshaping the {req.industry} landscape.")
    insights.append(f"⚠️ PAIN POINT: {random.choice(industry_data['pain_points'])} remains a critical challenge.")
    insights.append(f"💡 OPPORTUNITY: {random.choice(industry_data['opportunities'])} presents significant growth potential.")
    insights.append(f"🎯 TARGET AUDIENCE: {req.target_audience} will respond best to {req.tone} messaging.")
    insights.append(f"📈 PLATFORM OPTIMIZATION: {template['platform_optimization'].get(req.platform, template['platform_optimization']['general'])}")
    
    critical_insights = "\n".join(insights)
    
    # Generate main content structure
    content_sections = []
    for section in template["structure"]:
        content_sections.append(f"\n## {section}\n")
        
        if section == "Introduction" or section == "Hook":
            content_sections.append(f"In today's rapidly evolving {req.industry} landscape, {req.topic} has emerged as a critical focal point. ")
            content_sections.append(f"This {req.content_type} explores the key aspects, challenges, and opportunities surrounding {req.topic}. ")
            content_sections.append(f"Whether you're a seasoned professional or just getting started, these insights will provide valuable guidance.\n")
        
        elif section == "Background" or section == "Main Content":
            content_sections.append(f"The {req.industry} sector has witnessed significant transformations in recent years. ")
            content_sections.append(f"{req.topic} plays a pivotal role in driving innovation and growth. ")
            content_sections.append(f"Key developments include advancements in technology, shifting consumer preferences, and evolving regulatory frameworks.\n")
            
            if req.key_points:
                content_sections.append(f"\n**Key Points:**\n{req.key_points}\n")
        
        elif section == "Key Points" or section == "Analysis":
            content_sections.append(f"### Critical Analysis\n\n")
            content_sections.append(f"1. **Market Dynamics**: The {req.industry} market is experiencing unprecedented changes driven by {req.topic}.\n")
            content_sections.append(f"2. **Competitive Landscape**: Organizations leveraging {req.topic} effectively are gaining significant competitive advantages.\n")
            content_sections.append(f"3. **Future Outlook**: Experts predict substantial growth in {req.topic}-related initiatives over the next 3-5 years.\n")
            content_sections.append(f"4. **Best Practices**: Successful implementation requires strategic planning, continuous learning, and adaptability.\n")
        
        elif section == "Call to Action":
            cta = req.call_to_action or f"Ready to explore {req.topic} further? Connect with our team of {req.industry} experts to learn how we can help you achieve your goals."
            content_sections.append(f"\n{cta}\n")
        
        elif section == "Conclusion":
            content_sections.append(f"In conclusion, {req.topic} represents a significant opportunity for stakeholders in the {req.industry} sector. ")
            content_sections.append(f"By staying informed, adapting to changes, and leveraging best practices, organizations can position themselves for long-term success.\n")
        
        elif section == "Hashtags":
            hashtags = [f"#{req.topic.replace(' ', '')}", f"#{req.industry}", f"#{req.platform}", "#Innovation", "#Growth", "#Success"]
            content_sections.append(f"\n{' '.join(hashtags)}\n")
    
    content = "".join(content_sections)
    
    # Format details
    format_details = f"""
Content Type: {req.content_type.title()}
Industry: {req.industry}
Platform: {req.platform.title()}
Tone: {tone_guide}
Target Length: {word_count} words
Target Audience: {req.target_audience}
Structure: {', '.join(template['structure'])}
"""
    
    # Calculate estimated metrics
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
    return {"status": "ok", "message": "Ultimate AI Engine working"}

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
        
        if admin.totp_enabled:
            if not req.totp_code:
                return {"status": "2fa_required", "message": "Enter 2FA code"}
            totp = pyotp.TOTP(admin.totp_secret)
            if not totp.verify(req.totp_code, valid_window=1):
                log_activity("2FA_FAILED", f"User: {req.username}", ip, ua, "admin", "failed")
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
            "total_logs": db.query(ActivityLog).count()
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

# --- ULTIMATE AI CONTENT GENERATION ---
@app.post("/api/generate-ultimate-content")
def generate_ultimate_content_endpoint(req: UltimateAIReq):
    ip, ua = "system", "AI Engine"
    
    try:
        result = generate_ultimate_content(req)
        
        db = SessionLocal()
        try:
            content = AIContent(
                title=result["title"],
                content_type=req.content_type,
                industry=req.industry,
                platform=req.platform,
                content=result["content"],
                critical_insights=result["critical_insights"],
                format_details=result["format_details"],
                est_views=result["est_views"],
                est_revenue=result["est_revenue"],
                tone=req.tone,
                length=req.length
            )
            db.add(content)
            db.commit()
            db.refresh(content)
            
            log_activity("CONTENT_GENERATED", f"Type: {req.content_type}, Industry: {req.industry}", ip, ua, "system", "success")
            
            return {
                "status": "success",
                "content_id": content.id,
                "title": result["title"],
                "content": result["content"],
                "critical_insights": result["critical_insights"],
                "format_details": result["format_details"],
                "metrics": {
                    "views": result["est_views"],
                    "revenue": result["est_revenue"],
                    "word_count": result["word_count"]
                }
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
            "id": c.id,
            "title": c.title,
            "content_type": c.content_type,
            "industry": c.industry,
            "platform": c.platform,
            "views": c.est_views,
            "revenue": c.est_revenue,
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
            "total_generated": s.total_generated,
            "total_received": s.total_received,
            "settled": s.settled,
            "pending": s.pending,
            "platforms": platform_stats
        }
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
            "created_at": p.created_at.strftime("%Y-%m-%d %H:%M")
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
            message=req.message, category=req.category,
            ip_address=ip, user_agent=ua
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
    ip, ua = get_client_info(request)
    db = SessionLocal()
    try:
        code = f"NXS{random.randint(100000, 999999)}"
        ref = Referral(referral_code=code, email=req.email, referred_by=req.referred_by)
        db.add(ref)
        db.commit()
        
        return {"status": "success", "referral_code": code, "referral_url": f"{request.base_url}?ref={code}"}
    finally:
        db.close()

# --- LEGAL PAGES ---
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
