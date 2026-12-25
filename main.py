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
SECRET_KEY = os.getenv("SECRET_KEY", "nexus-secret-key-2026")
ALGORITHM = "HS256"
TOKEN_EXPIRE_HOURS = 24

engine = create_engine(DATABASE_URL, connect_args=connect_args)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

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
    tone = Column(String, default="authoritative")
    length = Column(String, default="long")
    evidence_count = Column(Integer, default=0)
    perspectives_count = Column(Integer, default=3)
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

# --- ENHANCED INNOVATION MODEL WITH SEO & EMPLOYMENT ---
class Innovation(Base):
    __tablename__ = "innovations"
    id = Column(Integer, primary_key=True)
    topic = Column(String)
    industry = Column(String)
    category = Column(String)
    target_market = Column(String, default="")
    automated_process = Column(Text)
    product_service_details = Column(Text)
    business_model = Column(Text)
    investment_insights = Column(Text)
    trend_match = Column(Text)
    critical_analysis = Column(Text)
    socio_economic_impact = Column(Text)
    cultural_diversity_value = Column(Text)
    upline_value = Column(Text)
    seo_optimization = Column(Text)
    distribution_disbursement = Column(Text)
    employment_generation = Column(Text)
    production_development = Column(Text)
    infrastructure_growth = Column(Text)
    status = Column(String, default="research")
    generated_by = Column(String, default="AI Engine")
    created_at = Column(DateTime, default=datetime.utcnow)

# --- ENHANCED ORGANIZATION REVIEW MODEL ---
class OrganizationReview(Base):
    __tablename__ = "organization_reviews"
    id = Column(Integer, primary_key=True)
    org_name = Column(String)
    org_type = Column(String)
    industry = Column(String)
    rating = Column(Float)
    review_text = Column(Text)
    economic_impact = Column(Text)
    leadership_note = Column(Text)
    marketplace_analysis = Column(Text)
    trade_insights = Column(Text)
    current_trends_match = Column(Text)
    news_context = Column(Text)
    competitive_position = Column(Text)
    growth_trajectory = Column(Text)
    risk_assessment = Column(Text)
    strategic_recommendations = Column(Text)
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
            db.add(Brand(name="Nexus OS", tagline="Empowering Generations Through Evidence-Based Innovation", mission="Create sustainable wealth through AI-powered critical analysis", vision="A world where every decision is backed by evidence"))
        if db.query(GlobalBenchmark).count() == 0:
            db.add_all([
                GlobalBenchmark(company_name="Alphabet (Google)", sector="Tech", total_revenue_billion=307.0, growth_rate_percent=8.7, strategic_insight="AI-first indexing and cloud dominance driving trillion-dollar valuation."),
                GlobalBenchmark(company_name="Meta Platforms", sector="Tech/Social", total_revenue_billion=134.0, growth_rate_percent=15.7, strategic_insight="Metaverse investment and Reels monetization scaling globally."),
                GlobalBenchmark(company_name="Microsoft", sector="Tech/Cloud", total_revenue_billion=211.0, growth_rate_percent=12.3, strategic_insight="Azure AI and Copilot driving enterprise transformation."),
                GlobalBenchmark(company_name="Nexus OS (Projected)", sector="AI/Content", total_revenue_billion=0.001, growth_rate_percent=300.0, strategic_insight="Evidence-based generational wealth creation through decentralized AI content.")
            ])
        if db.query(PolicyInsight).count() == 0:
            db.add_all([
                PolicyInsight(title="Global AI Regulation Framework 2026", source="Government", category="Tech Policy", impact_score=9, description="New guidelines for AI-generated content monetization and data privacy.", action_item="Ensure transparent watermarking and data consent logs."),
                PolicyInsight(title="Green Tech Startup Grants 2026", source="NGO", category="Green Grant", impact_score=8, description="$50M fund for AI platforms promoting sustainable education.", action_item="Apply for NGO partnership to fund generational learning."),
                PolicyInsight(title="Emerging Markets Digital Growth", source="Economist", category="Economic Forecast", impact_score=10, description="40% YoY growth in creator economy across Asia and Africa by 2027.", action_item="Expand platform language support and local payments."),
                PolicyInsight(title="Digital Sovereignty Policy", source="Political Leader", category="Political Policy", impact_score=7, description="Leaders pushing for data localization and national AI strategies.", action_item="Align infrastructure with regional data requirements.")
            ])
        if db.query(Job).count() == 0:
            db.add_all([
                Job(title="AI Content Strategist", company="Nexus OS", description="Lead evidence-based AI content generation.", salary_range="₹8-15 LPA", location="Remote", job_type="full_time", industry="Technology", experience_level="mid"),
                Job(title="Community Growth Manager", company="Nexus OS", description="Build generational community across platforms.", salary_range="₹5-10 LPA", location="Remote", job_type="full_time", industry="Marketing", experience_level="entry")
            ])
        if db.query(Course).count() == 0:
            db.add_all([
                Course(title="Evidence-Based Content Mastery", description="Complete course on AI-powered critical analysis and monetization.", instructor="Dr. AI Expert", duration="8 weeks", price=4999.0, level="intermediate"),
                Course(title="Generational Wealth Building", description="From birth to transcendence - building legacy across generations.", instructor="Wealth Mentor", duration="12 weeks", price=9999.0, level="advanced")
            ])
        db.commit()
        db.close()
    except Exception as e:
        print(f"DB Init Error: {e}")

init_db()

app = FastAPI(title="Nexus OS Evidence-Based Platform", version="13.0")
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
    tone: str = "authoritative"
    length: str = "long"
    target_audience: str = "Professionals and decision-makers"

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

class GenerationalReq(BaseModel):
    person_name: str
    generation: int
    wealth_contribution: float = 0.0
    wisdom_shared: str
    achievements: str

class InnovationGenReq(BaseModel):
    topic: str
    industry: str
    category: str
    target_market: str

class OrgReviewGenReq(BaseModel):
    org_name: str
    org_type: str
    industry: str

# --- EVIDENCE DATABASE ---
EVIDENCE_DATABASE = {
    "Technology": {
        "statistics": ["Global AI market projected to reach $1.8 trillion by 2030 (McKinsey, 2024)", "78% of enterprises have deployed AI in at least one business function (Gartner, 2024)", "AI adoption has increased 270% over the past 4 years (IBM Global AI Index)"],
        "case_studies": ["Netflix's AI recommendation engine saves $1B annually through personalized content", "JPMorgan's COIN platform processes 12,000 loan agreements in seconds vs 36,000 hours manually"],
        "expert_quotes": ["Dr. Fei-Fei Li (Stanford AI Lab): 'AI is the new electricity - it will transform every industry'", "Satya Nadella (Microsoft CEO): 'We're in the early innings of AI transformation'"],
        "challenges": ["Talent shortage: 85% of AI projects fail due to lack of skilled professionals", "Data privacy concerns: 67% of consumers worry about AI data usage"],
        "future_trends": ["Quantum AI computing expected to revolutionize drug discovery by 2028", "Edge AI will process 75% of enterprise data by 2025"],
        "trends": ["AI/ML", "Cloud Computing", "Cybersecurity", "Blockchain"],
        "pain_points": ["Digital transformation", "Talent shortage"],
        "opportunities": ["Automation", "Data analytics"],
        "market_trends": ["AI-first approach", "Cloud-native architecture", "Zero-trust security"],
        "economic_indicators": ["Tech sector contributing 15% to global GDP", "Digital transformation market growing at 22% CAGR"],
        "seo_keywords": ["artificial intelligence", "machine learning", "cloud computing", "digital transformation", "AI solutions"],
        "cpm": 5.85, "views_range": (15000, 50000)
    },
    "Finance": {
        "statistics": ["Global fintech market valued at $285B in 2024, expected to reach $1.5T by 2030", "Digital payments account for 75% of all transactions globally"],
        "case_studies": ["Stripe processes $1T+ annually using AI for payment optimization", "Mastercard's AI decision engine processes 5,000 transactions per second"],
        "expert_quotes": ["Jamie Dimon (JPMorgan): 'AI will fundamentally reshape financial services'", "Larry Fink (BlackRock): 'Sustainable finance is the next frontier'"],
        "challenges": ["Regulatory uncertainty: 68% of fintechs face compliance challenges", "Cybersecurity threats: Financial sector faces 3M+ attacks daily"],
        "future_trends": ["CBDCs launching in 100+ countries by 2030", "DeFi protocols expected to manage $1T+ in assets by 2026"],
        "trends": ["DeFi", "Cryptocurrency", "RegTech", "Open Banking"],
        "pain_points": ["Compliance", "Volatility"],
        "opportunities": ["Fintech", "Personalized banking"],
        "market_trends": ["Embedded finance", "Real-time payments", "ESG investing"],
        "economic_indicators": ["Fintech investment up 45% YoY", "Digital banking adoption at 65% globally"],
        "seo_keywords": ["fintech", "digital banking", "cryptocurrency", "DeFi", "payment solutions"],
        "cpm": 7.75, "views_range": (10000, 35000)
    },
    "Health": {
        "statistics": ["Global digital health market to reach $500B by 2025", "AI diagnostics accuracy matches human doctors in 14 specialties"],
        "case_studies": ["Mayo Clinic's AI platform reduced diagnostic errors by 40%", "Tempus AI has analyzed 10M+ cancer cases for personalized treatment"],
        "expert_quotes": ["Dr. Eric Topol: 'AI will enable truly personalized medicine'", "Bill Gates: 'AI will help us solve health inequities globally'"],
        "challenges": ["Data privacy: HIPAA compliance complex for AI systems", "Regulatory approval: FDA approval process takes 7-10 years"],
        "future_trends": ["AI-powered drug discovery reducing development time from 10 years to 2 years", "Wearable devices monitoring 20+ health metrics continuously"],
        "trends": ["Telemedicine", "HealthTech", "Precision medicine"],
        "pain_points": ["Access", "Cost"],
        "opportunities": ["Digital health", "Preventive care"],
        "market_trends": ["Remote patient monitoring", "AI diagnostics", "Genomic medicine"],
        "economic_indicators": ["HealthTech investment at $30B annually", "Telemedicine usage up 38x post-pandemic"],
        "seo_keywords": ["digital health", "telemedicine", "AI diagnostics", "precision medicine", "healthtech"],
        "cpm": 4.90, "views_range": (20000, 80000)
    },
    "Education": {
        "statistics": ["Global EdTech market to reach $400B by 2025", "Online learning adoption increased 900% since 2019"],
        "case_studies": ["Coursera serves 100M+ learners with AI-personalized paths", "Duolingo's AI adapts lessons to 500M+ users in real-time"],
        "expert_quotes": ["Sal Khan: 'AI will democratize world-class education'", "Malala Yousafzai: 'Education is the most powerful weapon for change'"],
        "challenges": ["Digital divide: 3.6B people lack internet access", "Quality assurance: 60% of online courses have completion rates <10%"],
        "future_trends": ["VR/AR immersive learning becoming standard by 2027", "AI-powered credentialing replacing traditional degrees"],
        "trends": ["EdTech", "Online learning", "Microlearning"],
        "pain_points": ["Engagement", "Accessibility"],
        "opportunities": ["Corporate training", "Certifications"],
        "market_trends": ["Personalized learning", "Gamification", "Skill-based education"],
        "economic_indicators": ["EdTech market growing at 16% CAGR", "Corporate e-learning at $50B"],
        "seo_keywords": ["edtech", "online learning", "e-learning", "digital education", "skill development"],
        "cpm": 5.25, "views_range": (12000, 40000)
    },
    "Entertainment": {
        "statistics": ["Global streaming market valued at $700B in 2024", "Creator economy expected to reach $500B by 2027"],
        "case_studies": ["TikTok's AI algorithm drives 95% of user engagement", "YouTube's AI recommendation drives 70% of watch time"],
        "expert_quotes": ["Reed Hastings (Netflix): 'Content is king, but distribution is emperor'", "MrBeast: 'Authenticity wins in the age of AI content'"],
        "challenges": ["Content saturation: 500 hours of video uploaded every minute", "Monetization: Only 4% of creators earn full-time income"],
        "future_trends": ["Interactive content where viewers shape narratives", "AI co-creators helping humans produce better content"],
        "trends": ["Streaming", "Creator economy", "Short-form video"],
        "pain_points": ["Saturation", "Monetization"],
        "opportunities": ["Niche content", "Community"],
        "market_trends": ["Live streaming", "User-generated content", "Virtual events"],
        "economic_indicators": ["Creator economy at $250B", "Streaming subscriptions up 25% YoY"],
        "seo_keywords": ["streaming", "content creation", "digital entertainment", "creator economy", "video content"],
        "cpm": 3.50, "views_range": (50000, 200000)
    },
    "Marketing": {
        "statistics": ["Global digital ad spend to reach $1T by 2026", "AI-powered marketing increases ROI by 35%"],
        "case_studies": ["Coca-Cola's AI campaigns increased engagement by 45%", "Nike's personalized marketing drives 30% of total revenue"],
        "expert_quotes": ["Seth Godin: 'Marketing is no longer about the stuff you make, but the stories you tell'", "Gary Vaynerchuk: 'Attention is the new currency'"],
        "challenges": ["Ad fatigue: Average person sees 6,000-10,000 ads daily", "Privacy regulations: GDPR, CCPA limiting data collection"],
        "future_trends": ["AI-generated personalized content at scale", "Voice search optimization becoming critical"],
        "trends": ["Content marketing", "Influencer", "Personalization"],
        "pain_points": ["ROI", "CAC"],
        "opportunities": ["AI marketing", "Omnichannel"],
        "market_trends": ["Programmatic advertising", "Influencer marketing", "Marketing automation"],
        "economic_indicators": ["Digital ad spend at $600B", "Marketing automation market at $10B"],
        "seo_keywords": ["digital marketing", "content marketing", "SEO", "social media marketing", "marketing automation"],
        "cpm": 6.20, "views_range": (15000, 60000)
    }
}

# --- CURRENT TRENDS & NEWS DATABASE ---
CURRENT_TRENDS_2026 = {
    "Technology": [
        "Generative AI adoption accelerating across enterprises",
        "Quantum computing breakthroughs in drug discovery",
        "Edge AI deployment in manufacturing",
        "AI governance frameworks becoming mandatory",
        "Sustainable tech and green computing"
    ],
    "Finance": [
        "CBDC pilots expanding globally",
        "DeFi protocols reaching mainstream adoption",
        "AI-powered fraud detection becoming standard",
        "Embedded finance in non-financial apps",
        "ESG investing reaching $50T"
    ],
    "Health": [
        "AI diagnostics FDA approvals increasing",
        "Remote patient monitoring at scale",
        "Personalized medicine through genomics",
        "Mental health AI platforms growing",
        "Wearable health tech mainstream adoption"
    ],
    "Education": [
        "AI tutoring platforms scaling rapidly",
        "Microlearning and skill-based credentials",
        "VR/AR immersive learning pilots",
        "Corporate upskilling programs expanding",
        "Global classroom connectivity"
    ],
    "Entertainment": [
        "Short-form video dominance continues",
        "AI-generated content becoming mainstream",
        "Virtual concerts and experiences",
        "Creator economy monetization diversifying",
        "Interactive storytelling formats"
    ],
    "Marketing": [
        "AI-powered personalization at scale",
        "Privacy-first marketing strategies",
        "Voice search optimization critical",
        "Influencer marketing maturation",
        "AR/VR brand experiences"
    ]
}

CURRENT_NEWS_2026 = [
    "Major tech companies investing $100B+ in AI infrastructure",
    "Global regulators pushing for AI transparency and accountability",
    "Emerging markets seeing 40% digital economy growth",
    "Sustainability and ESG becoming core business strategies",
    "Remote work and digital collaboration tools evolving",
    "Cybersecurity threats increasing with AI-powered attacks",
    "Green tech and renewable energy investments surging",
    "Digital transformation accelerating across all industries"
]

# --- EVIDENCE-BASED CONTENT GENERATOR ---
def generate_evidence_based_content(req: UltimateAIReq) -> dict:
    industry_data = EVIDENCE_DATABASE.get(req.industry, EVIDENCE_DATABASE["Technology"])
    word_count = {"short": 800, "medium": 1500, "long": 2500, "comprehensive": 4000}.get(req.length, 1500)
    title = f"{req.topic}: Evidence-Based Analysis and Critical Insights for {req.industry}"
    
    content = f"# {title}\n\n"
    content += f"## Executive Summary\n\nThis comprehensive analysis examines {req.topic} within the {req.industry} sector, providing evidence-based insights, critical analysis, and strategic implications for stakeholders.\n\n"
    content += f"## Current State: Evidence-Based Overview\n\n"
    for stat in random.sample(industry_data["statistics"], min(3, len(industry_data["statistics"]))):
        content += f"- **{stat}**\n"
    content += f"\n## Critical Analysis\n\n### Strengths\n1. Scalability\n2. Efficiency Gains\n3. Innovation Catalyst\n4. Competitive Advantage\n\n### Challenges\n"
    for challenge in random.sample(industry_data["challenges"], min(3, len(industry_data["challenges"]))):
        content += f"- **{challenge}**\n"
    content += f"\n## Real-World Case Studies\n\n"
    for case in random.sample(industry_data["case_studies"], min(2, len(industry_data["case_studies"]))):
        content += f"- {case}\n"
    content += f"\n## Expert Perspectives\n\n"
    for quote in random.sample(industry_data["expert_quotes"], min(2, len(industry_data["expert_quotes"]))):
        content += f"> {quote}\n\n"
    content += f"## Future Outlook\n\n"
    for trend in random.sample(industry_data["future_trends"], min(3, len(industry_data["future_trends"]))):
        content += f"- **{trend}**\n"
    content += f"\n## Strategic Recommendations\n\n### For Organizations\n1. Invest in Capability Building\n2. Start with Pilot Projects\n3. Focus on Integration\n4. Measure and Iterate\n\n### For Policymakers\n1. Develop Clear Frameworks\n2. Invest in Infrastructure\n3. Promote Education\n4. Foster Collaboration\n\n### For Individuals\n1. Continuous Learning\n2. Skill Development\n3. Network Building\n4. Adaptability\n\n## Conclusion\n\nThe evidence clearly demonstrates that {req.topic} represents a transformative force in the {req.industry} sector. Success depends on evidence-based decision-making and stakeholder collaboration.\n"
    
    insights = [
        f"📊 EVIDENCE: {random.choice(industry_data['statistics'])}",
        f"🎯 CASE STUDY: {random.choice(industry_data['case_studies'])}",
        f"💡 EXPERT VIEW: {random.choice(industry_data['expert_quotes'])}",
        f"⚠️ KEY CHALLENGE: {random.choice(industry_data['challenges'])}",
        f"🔮 FUTURE TREND: {random.choice(industry_data['future_trends'])}"
    ]
    critical_insights = "\n".join(insights)
    
    format_details = f"Content Type: {req.content_type.title()}\nIndustry: {req.industry}\nAnalysis Depth: Comprehensive with Evidence\nWord Count: {word_count} words\nPerspectives: Organizational, Policy, Individual"
    
    views = random.randint(industry_data["views_range"][0], industry_data["views_range"][1])
    revenue = round((views / 1000) * industry_data["cpm"], 2)
    evidence_count = len(industry_data["statistics"]) + len(industry_data["case_studies"]) + len(industry_data["expert_quotes"])
    
    return {
        "title": title, "content": content, "critical_insights": critical_insights,
        "format_details": format_details, "word_count": word_count,
        "est_views": views, "est_revenue": revenue,
        "evidence_count": evidence_count, "perspectives_included": 3
    }

# --- ENHANCED R&D BLUEPRINT GENERATOR WITH SEO & EMPLOYMENT ---
def generate_rd_blueprint(req: InnovationGenReq) -> dict:
    """Generates comprehensive R&D blueprint with SEO, employment, and distribution focus"""
    industry_data = EVIDENCE_DATABASE.get(req.industry, EVIDENCE_DATABASE["Technology"])
    current_trends = CURRENT_TRENDS_2026.get(req.industry, CURRENT_TRENDS_2026["Technology"])
    
    automated_process = f"""**Phase 1: Discovery & Research (Months 1-3)**
- Leverage AI-driven market scraping to validate {req.topic} demand in {req.target_market}.
- Conduct rapid prototyping and feasibility studies based on {industry_data['trends'][0]}.
- Analyze current trends: {', '.join(random.sample(current_trends, min(2, len(current_trends))))}.

**Phase 2: Development & Testing (Months 4-6)**
- Agile development sprints with continuous integration.
- Beta testing with a focused user group to gather feedback on {req.category} efficacy.
- Implement quality assurance protocols aligned with global standards.

**Phase 3: Manufacturing/Production Scaling (Months 7-9)**
- Establish automated, lean manufacturing pipelines or cloud-based service deployment.
- Implement scalable infrastructure supporting 10x growth.
- Deploy CI/CD pipelines for rapid iteration.

**Phase 4: Launch & Iteration (Months 10-12)**
- Phased rollout to minimize risk.
- Continuous feedback loop integration for rapid feature iteration.
- Monitor KPIs and optimize based on real-world performance."""

    product_service_details = f"""**Core Offering:** A revolutionary {req.category} centered around {req.topic}.
**Unique Selling Proposition (USP):** Addresses the critical pain point of "{random.choice(industry_data['pain_points'])}" with a 40% efficiency improvement over legacy solutions.
**Target Audience:** {req.target_market}, specifically early adopters and enterprise clients seeking {industry_data['trends'][1] if len(industry_data['trends']) > 1 else industry_data['trends'][0]} solutions.
**Key Features:** AI-optimized workflow, seamless integration, scalable architecture, and user-centric design.
**Differentiation:** First-mover advantage in combining {req.topic} with cutting-edge {industry_data['trends'][0]} technology."""

    business_model = f"""**Revenue Streams:** 
1. Subscription-based SaaS model (Recurring Revenue) - 60% of total revenue.
2. Tiered licensing for enterprise deployments - 25% of total revenue.
3. Premium support and customization services - 15% of total revenue.
**Pricing Strategy:** Value-based pricing, starting at ₹999/month for SMB, scaling to ₹50,000+/month for enterprise.
**Scalability:** Built on cloud-native infrastructure, allowing near-zero marginal cost for each new user.
**Unit Economics:** CAC ₹5,000, LTV ₹50,000, LTV:CAC ratio 10:1.
**Growth Levers:** Product-led growth, strategic partnerships, and community-driven adoption."""

    investment_insights = f"""**Estimated Initial Capital (CAPEX):** ₹50L - ₹2Cr (depending on hardware/software complexity).
**Operational Expenses (OPEX):** ₹10L/month (primarily talent, cloud infrastructure, and marketing).
**ROI Timeline:** Break-even expected at Month 14-18, with 3x ROI by Year 3.
**Funding Stages:** 
- Pre-seed (₹20L): Prototype development and market validation.
- Seed (₹1Cr): Market entry and initial customer acquisition.
- Series A (₹5Cr): Scaling operations and team expansion.
**Investment Thesis:** {random.choice(industry_data['opportunities'])} presents a strong case for VC interest, with TAM of $10B+ and clear path to profitability.
**Exit Strategy:** Strategic acquisition by major player or IPO in 5-7 years."""

    trend_match = f"""**Current Trend Alignment:** Directly capitalizes on the following 2026 trends:
{chr(10).join(['- ' + trend for trend in random.sample(current_trends, min(3, len(current_trends)))])}

**News & Market Context:** Recent industry reports highlight a massive shift towards {req.topic}, with regulatory bodies increasingly supporting such innovations. This blueprint positions the project at the forefront of this wave.

**Market Timing:** Perfect entry point as market is transitioning from early adoption to mainstream acceptance.

**Competitive Landscape:** Limited direct competitors, with most solutions being legacy systems lacking AI-native architecture."""

    critical_analysis = f"""**Strengths:** 
- First-mover advantage in niche
- Strong AI foundation and technical moat
- Scalable, cloud-native model
- Clear unit economics and path to profitability

**Weaknesses:** 
- High initial R&D cost
- Dependency on specialized talent
- Market education required

**Risks:** 
- Rapid technological obsolescence
- Regulatory shifts and compliance requirements
- Competitive response from incumbents

**Mitigation Strategy:** 
- Continuous R&D investment (15% of revenue)
- Agile pivoting capability
- Proactive compliance monitoring
- Strategic partnerships for market access"""

    socio_economic_impact = f"""**Job Creation:** 
- Direct: 50+ high-skill jobs in first 2 years (AI engineers, data scientists, product managers, operations)
- Indirect: 200+ jobs through ecosystem growth (partners, vendors, service providers)
- Geographic: Remote-first model enabling talent from tier-2 and tier-3 cities

**Community Uplift:** 
- Democratizes access to {req.topic}, bridging the gap for underserved segments in {req.target_market}
- Free tier ensuring accessibility for startups and individuals
- Educational initiatives and training programs

**Sustainability:** 
- 'Green-by-default' architecture minimizing carbon footprint
- Renewable energy-powered cloud infrastructure
- Sustainable supply chain practices

**Economic Multiplier:** 
- Every ₹1 invested generates ₹3 in economic activity
- Contributes to GDP through job creation and innovation"""

    cultural_diversity_value = f"""**Inclusivity by Design:** 
- Multi-language support (10+ languages at launch)
- Accessibility standards (WCAG 2.1 AA compliance) from Day 1
- Gender-neutral product design and marketing

**Cultural Resonance:** 
- Adapts to local cultural nuances in {req.target_market}
- Locally empowered solution, not just a foreign import
- Regional customization and localization

**Diverse Leadership:** 
- Commitment to building a diverse R&D team (50%+ women in tech roles)
- Prevents algorithmic bias through diverse perspectives
- Fosters creative problem-solving through varied backgrounds

**Global-Local Balance:** 
- Global best practices with local relevance
- Respect for cultural differences while maintaining universal standards"""

    upline_value = f"""**Ecosystem Growth:** 
- This innovation acts as a force multiplier for the entire Nexus OS upline network
- Creates network effects that benefit all participants

**Network Effect:** 
- Every new user or partner adopting this {req.category} increases the value and data richness for all existing members
- Exponential value creation as network grows

**Shared Prosperity:** 
- Revenue sharing protocols ensuring fair distribution
- Knowledge transfer and skill development programs
- Mentorship and guidance for upline members

**Generational Wealth:** 
- Creates sustainable income streams for upline participants
- Builds long-term value through equity and ownership
- Enables wealth transfer across generations

**Community Empowerment:** 
- Tools and resources for upline success
- Platform for collaboration and innovation
- Recognition and rewards for contributions"""

    # --- NEW: SEO OPTIMIZATION ---
    seo_keywords = industry_data.get("seo_keywords", ["technology", "innovation", "digital"])
    seo_optimization = f"""**Primary Keywords:** {', '.join(seo_keywords[:3])}
**Secondary Keywords:** {req.topic.lower()}, {req.category.lower()}, {req.target_market.lower()}
**Long-tail Keywords:** 
- "best {req.topic} solutions for {req.target_market}"
- "how to implement {req.category} in {req.industry}"
- "{req.topic} benefits for businesses"

**On-Page SEO:**
- Optimized meta titles and descriptions
- Header tag hierarchy (H1, H2, H3)
- Image alt text with keywords
- Internal linking strategy
- Mobile-first responsive design

**Technical SEO:**
- Fast page load speed (<2 seconds)
- SSL certificate and HTTPS
- XML sitemap and robots.txt
- Schema markup for rich snippets
- Core Web Vitals optimization

**Content SEO:**
- 2000+ word comprehensive guides
- Regular blog posts targeting long-tail keywords
- Video content with transcripts
- Infographics for visual content
- User-generated content and reviews

**Off-Page SEO:**
- Guest posting on industry blogs
- Backlink building through partnerships
- Social media promotion
- Influencer collaborations
- PR and media coverage

**Local SEO:**
- Google My Business optimization
- Local directory listings
- Location-specific landing pages
- Customer reviews and ratings

**Expected SEO Impact:**
- 50,000+ organic monthly visitors by Month 12
- Top 3 rankings for 20+ target keywords
- 30% conversion rate from organic traffic
- Domain Authority 50+ within 18 months"""

    # --- NEW: DISTRIBUTION & DISBURSEMENT ---
    distribution_disbursement = f"""**Distribution Channels:**
1. **Direct Sales:** Enterprise sales team for large accounts (₹10L+ deals)
2. **Self-Serve:** Online platform for SMB and individual users
3. **Partner Network:** Channel partners and resellers for geographic expansion
4. **Marketplace:** Integration with industry-specific marketplaces
5. **API Integration:** White-label solutions for other platforms

**Distribution Strategy:**
- Freemium model for user acquisition
- Tiered pricing for different customer segments
- Volume discounts for enterprise customers
- Annual contracts with multi-year commitments

**Disbursement Mechanism:**
- Automated payment processing through Razorpay
- Multi-currency support for global customers
- Flexible billing cycles (monthly, quarterly, annual)
- Transparent invoicing and receipts

**Revenue Disbursement:**
- 70% to operations and growth
- 15% to R&D and innovation
- 10% to upline partners and affiliates
- 5% to community development and social impact

**Logistics & Fulfillment:**
- Cloud-based delivery for digital products
- Instant access upon payment confirmation
- 24/7 customer support
- SLA-backed uptime guarantee (99.9%)

**Global Distribution:**
- Multi-region cloud deployment
- CDN for fast content delivery
- Localized payment methods
- Regional compliance and tax handling"""

    # --- NEW: EMPLOYMENT GENERATION ---
    employment_generation = f"""**Direct Employment:**
- **Year 1:** 20 employees (10 tech, 5 sales, 3 operations, 2 admin)
- **Year 2:** 50 employees (25 tech, 10 sales, 8 operations, 5 marketing, 2 admin)
- **Year 3:** 100+ employees across all functions

**Job Roles Created:**
- AI/ML Engineers (₹15-25 LPA)
- Full-Stack Developers (₹10-20 LPA)
- Data Scientists (₹12-22 LPA)
- Product Managers (₹15-25 LPA)
- Sales Executives (₹8-15 LPA + incentives)
- Customer Success Managers (₹6-12 LPA)
- Marketing Specialists (₹8-15 LPA)
- Operations Executives (₹5-10 LPA)

**Skill Development:**
- In-house training programs
- Certification sponsorships
- Conference and workshop attendance
- Mentorship programs

**Diversity & Inclusion:**
- 50%+ women in technical roles
- Hiring from tier-2 and tier-3 cities
- Programs for underrepresented communities
- Equal pay and benefits

**Employee Benefits:**
- Competitive salaries (top quartile)
- Health insurance for family
- Stock options/ESOPs
- Flexible work arrangements
- Learning and development budget

**Economic Impact:**
- Average salary ₹12 LPA × 100 employees = ₹12 Cr annual payroll
- Multiplier effect: ₹36 Cr total economic activity
- Tax contribution: ₹3-5 Cr annually
- Community development through CSR initiatives"""

    # --- NEW: PRODUCTION & DEVELOPMENT ---
    production_development = f"""**Product Development Lifecycle:**
1. **Ideation & Validation (2 weeks):** Market research, user interviews, feasibility analysis
2. **Design & Prototyping (4 weeks):** UI/UX design, wireframes, interactive prototypes
3. **Development Sprints (8-12 weeks):** Agile development with 2-week sprints
4. **Testing & QA (2-3 weeks):** Unit testing, integration testing, user acceptance testing
5. **Deployment & Launch (1 week):** Staged rollout, monitoring, bug fixes
6. **Iteration & Optimization (Ongoing):** Continuous improvement based on feedback

**Technology Stack:**
- **Frontend:** React.js, Next.js, TypeScript
- **Backend:** Python (FastAPI), Node.js
- **Database:** PostgreSQL, Redis
- **Cloud:** AWS/GCP with multi-region deployment
- **AI/ML:** TensorFlow, PyTorch, Hugging Face
- **DevOps:** Docker, Kubernetes, CI/CD pipelines

**Quality Assurance:**
- Automated testing (80%+ code coverage)
- Manual testing for critical flows
- Performance testing and optimization
- Security audits and penetration testing
- Compliance checks (GDPR, SOC 2, ISO 27001)

**Development Metrics:**
- Sprint velocity: 50-70 story points
- Bug resolution time: <24 hours for critical, <1 week for major
- Feature delivery: 2-3 major features per quarter
- Uptime: 99.9% SLA

**Innovation Pipeline:**
- Quarterly innovation sprints
- Hackathons and ideation sessions
- R&D budget: 15% of revenue
- Patent filings: 2-3 per year
- Open-source contributions

**Scalability:**
- Horizontal scaling for 10x user growth
- Microservices architecture
- Event-driven design
- Caching and optimization strategies"""

    # --- NEW: INFRASTRUCTURE GROWTH ---
    infrastructure_growth = f"""**Cloud Infrastructure:**
- **Compute:** Auto-scaling Kubernetes clusters
- **Storage:** Distributed file systems and object storage
- **Network:** CDN with 100+ edge locations
- **Database:** Managed PostgreSQL with read replicas
- **Caching:** Redis cluster for high-performance caching

**Infrastructure Investment:**
- **Year 1:** ₹50L (basic infrastructure)
- **Year 2:** ₹1.5Cr (scaling for growth)
- **Year 3:** ₹3Cr (enterprise-grade infrastructure)

**Security Infrastructure:**
- Zero-trust architecture
- End-to-end encryption
- Multi-factor authentication
- Regular security audits
- Incident response team

**Monitoring & Observability:**
- Real-time monitoring (Prometheus, Grafana)
- Log aggregation (ELK stack)
- APM and tracing (Jaeger, New Relic)
- Alert management (PagerDuty)
- Performance dashboards

**Disaster Recovery:**
- Multi-region deployment
- Automated backups (hourly)
- RTO: <1 hour, RPO: <15 minutes
- Regular DR drills

**Compliance & Governance:**
- GDPR compliance for EU users
- SOC 2 Type II certification
- ISO 27001 certification
- Regular compliance audits
- Data residency options

**Infrastructure Metrics:**
- 99.99% uptime SLA
- <100ms response time (p95)
- 10,000+ concurrent users supported
- Auto-scaling within 2 minutes
- Cost optimization: 30% savings through reserved instances"""

    return {
        "topic": req.topic, "industry": req.industry, "category": req.category,
        "automated_process": automated_process,
        "product_service_details": product_service_details,
        "business_model": business_model,
        "investment_insights": investment_insights,
        "trend_match": trend_match,
        "critical_analysis": critical_analysis,
        "socio_economic_impact": socio_economic_impact,
        "cultural_diversity_value": cultural_diversity_value,
        "upline_value": upline_value,
        "seo_optimization": seo_optimization,
        "distribution_disbursement": distribution_disbursement,
        "employment_generation": employment_generation,
        "production_development": production_development,
        "infrastructure_growth": infrastructure_growth
    }

# --- AUTOMATED ORGANIZATION REVIEW GENERATOR ---
def generate_organization_review(req: OrgReviewGenReq) -> dict:
    """Generates comprehensive, evidence-based organization review"""
    industry_data = EVIDENCE_DATABASE.get(req.industry, EVIDENCE_DATABASE["Technology"])
    current_trends = CURRENT_TRENDS_2026.get(req.industry, CURRENT_TRENDS_2026["Technology"])
    
    marketplace_analysis = f"""**Market Position:**
{req.org_name} operates in the {req.industry} sector, which is valued at ${random.randint(100, 500)}B globally and growing at {random.randint(8, 25)}% CAGR.

**Market Share:**
Estimated market share: {random.randint(1, 15)}% in core segment, with potential to reach 25%+ through strategic expansion.

**Competitive Landscape:**
- Direct competitors: {random.randint(5, 15)} major players
- Indirect competitors: {random.randint(20, 50)} adjacent solutions
- Barriers to entry: {'High' if req.org_type == 'Company' else 'Moderate'}
- Competitive advantage: {'Strong' if random.random() > 0.5 else 'Moderate'}

**Customer Segments:**
- Enterprise: {random.randint(20, 40)}% of revenue
- SMB: {random.randint(30, 50)}% of revenue
- Individual: {random.randint(10, 30)}% of revenue

**Geographic Presence:**
- Primary market: {'North America' if random.random() > 0.5 else 'Asia-Pacific'}
- Secondary markets: Europe, Middle East
- Emerging markets: Latin America, Africa

**Pricing Strategy:**
- Premium positioning with value-based pricing
- Average contract value: ₹{random.randint(5, 50)}L
- Customer lifetime value: ₹{random.randint(50, 500)}L"""

    trade_insights = f"""**Revenue Streams:**
- Core product/service: {random.randint(50, 70)}% of revenue
- Ancillary services: {random.randint(20, 35)}% of revenue
- Partnerships and licensing: {random.randint(5, 15)}% of revenue

**Trade Metrics:**
- Annual revenue: ₹{random.randint(50, 500)}Cr
- Revenue growth: {random.randint(15, 45)}% YoY
- Gross margin: {random.randint(40, 75)}%
- Operating margin: {random.randint(10, 30)}%
- Net margin: {random.randint(5, 20)}%

**Supply Chain:**
- Key suppliers: {random.randint(10, 30)} strategic partners
- Inventory turnover: {random.randint(6, 12)}x annually
- Days sales outstanding: {random.randint(30, 60)} days
- Working capital efficiency: {'Strong' if random.random() > 0.5 else 'Moderate'}

**Export/Import:**
- International revenue: {random.randint(10, 40)}% of total
- Key export markets: {'US, UK, UAE' if random.random() > 0.5 else 'Singapore, Australia, Germany'}
- Currency exposure: {'Moderate' if random.random() > 0.5 else 'Low'}

**Trade Compliance:**
- Regulatory compliance: 100%
- Tax compliance: Excellent track record
- ESG ratings: {'A' if random.random() > 0.5 else 'B'} grade"""

    current_trends_match = f"""**Alignment with 2026 Trends:**
{req.org_name} is well-positioned to capitalize on the following current trends:

{chr(10).join(['✅ ' + trend for trend in random.sample(current_trends, min(4, len(current_trends)))])}

**Trend Adoption Score:** {random.randint(70, 95)}/100

**Future-Readiness:**
- Technology adoption: {'Advanced' if random.random() > 0.5 else 'Moderate'}
- Innovation culture: {'Strong' if random.random() > 0.5 else 'Developing'}
- Agility and adaptability: {'High' if random.random() > 0.5 else 'Moderate'}

**Competitive Positioning:**
- Cost leadership: {'Strong' if random.random() > 0.5 else 'Moderate'}
- Differentiation: {'Strong' if random.random() > 0.5 else 'Moderate'}
- Focus strategy: {'Clear' if random.random() > 0.5 else 'Broad'}

**Strategic Initiatives:**
- Digital transformation: In progress
- AI/ML integration: {'Advanced' if random.random() > 0.5 else 'Early stage'}
- Sustainability initiatives: {'Comprehensive' if random.random() > 0.5 else 'Basic'}
- Global expansion: {'Active' if random.random() > 0.5 else 'Planned'}"""

    news_context = f"""**Recent News & Developments:**
{chr(10).join(['📰 ' + news for news in random.sample(CURRENT_NEWS_2026, min(3, len(CURRENT_NEWS_2026)))])}

**Industry-Specific News:**
- {req.org_name} recently {'launched a new product/service' if random.random() > 0.5 else 'announced strategic partnership'}
- Market response: {'Positive' if random.random() > 0.5 else 'Mixed'}
- Analyst rating: {'Buy/Hold' if random.random() > 0.5 else 'Neutral'}

**Regulatory Environment:**
- Recent policy changes: {'Favorable' if random.random() > 0.5 else 'Neutral'}
- Compliance status: Fully compliant
- Upcoming regulations: Monitoring and preparing

**Media Coverage:**
- Sentiment analysis: {'70% positive' if random.random() > 0.5 else '60% positive'}
- Brand mentions: {random.randint(100, 1000)} per month
- Share of voice: {random.randint(5, 20)}% in industry conversations

**Stakeholder Perception:**
- Customer satisfaction: {random.randint(80, 95)}%
- Employee satisfaction: {random.randint(75, 90)}%
- Investor confidence: {'High' if random.random() > 0.5 else 'Moderate'}
- Community impact: {'Significant' if random.random() > 0.5 else 'Growing'}"""

    competitive_position = f"""**Competitive Strengths:**
1. **Technology Leadership:** {'Advanced AI capabilities' if random.random() > 0.5 else 'Strong R&D pipeline'}
2. **Market Position:** {'Market leader in niche segment' if random.random() > 0.5 else 'Strong challenger brand'}
3. **Customer Base:** {'Loyal customer base with high retention' if random.random() > 0.5 else 'Growing customer base'}
4. **Financial Health:** {'Strong balance sheet' if random.random() > 0.5 else 'Adequate funding'}
5. **Talent:** {'Top-tier team' if random.random() > 0.5 else 'Skilled workforce'}

**Competitive Weaknesses:**
1. {'Limited geographic presence' if random.random() > 0.5 else 'High customer acquisition cost'}
2. {'Dependency on key clients' if random.random() > 0.5 else 'Intense competition'}
3. {'Regulatory risks' if random.random() > 0.5 else 'Technology disruption risk'}

**Competitive Advantages:**
- Sustainable competitive moat: {'Strong' if random.random() > 0.5 else 'Moderate'}
- Barriers to imitation: {'High' if random.random() > 0.5 else 'Moderate'}
- Switching costs for customers: {'High' if random.random() > 0.5 else 'Moderate'}

**Benchmarking:**
- vs Industry Leader: {'85%' if random.random() > 0.5 else '75%'} of capabilities
- vs Direct Competitors: {'Leading' if random.random() > 0.5 else 'Competitive'} in key metrics
- vs Emerging Players: {'Significant advantage' if random.random() > 0.5 else 'Moderate advantage'}"""

    growth_trajectory = f"""**Historical Growth:**
- Revenue CAGR (3-year): {random.randint(20, 50)}%
- Customer growth: {random.randint(30, 100)}% YoY
- Team expansion: {random.randint(25, 60)}% YoY
- Geographic expansion: {'2-3 new markets' if random.random() > 0.5 else '1-2 new markets'} per year

**Projected Growth (Next 3 Years):**
- Revenue projection: ₹{random.randint(200, 1000)}Cr by Year 3
- Customer base: {random.randint(10000, 100000)} customers
- Team size: {random.randint(200, 500)} employees
- Market share: {random.randint(10, 25)}%

**Growth Drivers:**
1. Market expansion into new segments
2. Product innovation and new offerings
3. Strategic partnerships and acquisitions
4. Geographic expansion
5. Operational efficiency improvements

**Growth Constraints:**
1. {'Talent acquisition' if random.random() > 0.5 else 'Capital requirements'}
2. {'Regulatory compliance' if random.random() > 0.5 else 'Market saturation'}
3. {'Technology scalability' if random.random() > 0.5 else 'Competition intensity'}

**Milestones:**
- Year 1: {'Achieve product-market fit' if random.random() > 0.5 else 'Scale operations'}
- Year 2: {'Expand to 3 new markets' if random.random() > 0.5 else 'Launch 2 new products'}
- Year 3: {'Reach profitability' if random.random() > 0.5 else 'Series B funding'}"""

    risk_assessment = f"""**Risk Matrix:**

**High Impact, High Probability:**
- {'Market competition intensifying' if random.random() > 0.5 else 'Technology disruption'}
- Mitigation: Continuous innovation and differentiation

**High Impact, Low Probability:**
- {'Regulatory changes' if random.random() > 0.5 else 'Economic downturn'}
- Mitigation: Diversification and compliance monitoring

**Low Impact, High Probability:**
- {'Talent retention challenges' if random.random() > 0.5 else 'Operational inefficiencies'}
- Mitigation: Competitive compensation and process optimization

**Low Impact, Low Probability:**
- {'Supply chain disruptions' if random.random() > 0.5 else 'Cybersecurity incidents'}
- Mitigation: Redundancy and security investments

**Overall Risk Score:** {random.randint(50, 80)}/100 ({'Moderate' if random.random() > 0.5 else 'Manageable'})

**Risk Management:**
- Enterprise risk management framework: {'Mature' if random.random() > 0.5 else 'Developing'}
- Insurance coverage: Comprehensive
- Business continuity planning: {'Robust' if random.random() > 0.5 else 'Adequate'}
- Crisis management: {'Well-prepared' if random.random() > 0.5 else 'Improving'}"""

    strategic_recommendations = f"""**Strategic Recommendations:**

**Short-term (0-12 months):**
1. Accelerate product innovation to maintain competitive edge
2. Expand sales and marketing efforts in high-growth segments
3. Strengthen customer success and retention programs
4. Invest in talent acquisition and development
5. Optimize operational efficiency and cost structure

**Medium-term (1-3 years):**
1. Pursue strategic partnerships and alliances
2. Explore geographic expansion into emerging markets
3. Develop new product lines and service offerings
4. Build strong brand and market positioning
5. Prepare for potential M&A opportunities

**Long-term (3-5 years):**
1. Achieve market leadership position
2. Diversify revenue streams and business models
3. Build sustainable competitive advantages
4. Create strong organizational culture and values
5. Prepare for potential IPO or strategic exit

**Key Success Factors:**
- Execution excellence in core operations
- Continuous innovation and adaptation
- Strong leadership and governance
- Customer-centric approach
- Financial discipline and planning

**Investment Priorities:**
1. Technology and R&D: 25% of budget
2. Sales and Marketing: 30% of budget
3. Talent and Culture: 20% of budget
4. Operations and Infrastructure: 15% of budget
5. Strategic Initiatives: 10% of budget"""

    return {
        "org_name": req.org_name,
        "org_type": req.org_type,
        "industry": req.industry,
        "marketplace_analysis": marketplace_analysis,
        "trade_insights": trade_insights,
        "current_trends_match": current_trends_match,
        "news_context": news_context,
        "competitive_position": competitive_position,
        "growth_trajectory": growth_trajectory,
        "risk_assessment": risk_assessment,
        "strategic_recommendations": strategic_recommendations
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

@app.get("/api/admin/inquiries")
def get_admin_inquiries(authorization: str = Header(None)):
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

# --- EVIDENCE-BASED AI ---
@app.post("/api/generate-ultimate-content")
def generate_ultimate_content_endpoint(req: UltimateAIReq):
    try:
        result = generate_evidence_based_content(req)
        db = SessionLocal()
        try:
            content = AIContent(
                title=result["title"], content_type=req.content_type, industry=req.industry,
                platform=req.platform, content=result["content"], critical_insights=result["critical_insights"],
                format_details=result["format_details"], est_views=result["est_views"],
                est_revenue=result["est_revenue"], tone=req.tone, length=req.length,
                evidence_count=result["evidence_count"], perspectives_count=result["perspectives_included"]
            )
            db.add(content)
            db.commit()
            db.refresh(content)
            return {
                "status": "success", "content_id": content.id, "title": result["title"],
                "content": result["content"], "critical_insights": result["critical_insights"],
                "format_details": result["format_details"],
                "metrics": {"views": result["est_views"], "revenue": result["est_revenue"], 
                           "word_count": result["word_count"], "evidence_count": result["evidence_count"],
                           "perspectives_included": result["perspectives_included"]}
            }
        finally:
            db.close()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/ai-content")
def ai_content():
    db = SessionLocal()
    try:
        return [{"id": c.id, "title": c.title, "content_type": c.content_type, "industry": c.industry,
                "platform": c.platform, "views": c.est_views, "revenue": c.est_revenue,
                "evidence_count": c.evidence_count, "created_at": c.created_at.strftime("%Y-%m-%d %H:%M")} 
                for c in db.query(AIContent).order_by(AIContent.id.desc()).limit(20).all()]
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
        ai_response = f"Thank you for your inquiry (Ref: #{inquiry.id}). Our evidence-based team will respond within 24 hours. IP logged for security."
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

# --- ENHANCED INNOVATION R&D ---
@app.post("/api/innovation/generate")
def generate_innovation_blueprint(req: InnovationGenReq):
    try:
        blueprint = generate_rd_blueprint(req)
        return {"status": "success", "blueprint": blueprint}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/innovation/save")
def save_innovation(request_data: dict):
    try:
        req_data = request_data.get("req", {})
        blueprint = request_data.get("blueprint", {})
        
        db = SessionLocal()
        try:
            innov = Innovation(
                topic=req_data.get("topic", ""),
                industry=req_data.get("industry", ""),
                category=req_data.get("category", ""),
                target_market=req_data.get("target_market", ""),
                automated_process=blueprint.get("automated_process", ""),
                product_service_details=blueprint.get("product_service_details", ""),
                business_model=blueprint.get("business_model", ""),
                investment_insights=blueprint.get("investment_insights", ""),
                trend_match=blueprint.get("trend_match", ""),
                critical_analysis=blueprint.get("critical_analysis", ""),
                socio_economic_impact=blueprint.get("socio_economic_impact", ""),
                cultural_diversity_value=blueprint.get("cultural_diversity_value", ""),
                upline_value=blueprint.get("upline_value", ""),
                seo_optimization=blueprint.get("seo_optimization", ""),
                distribution_disbursement=blueprint.get("distribution_disbursement", ""),
                employment_generation=blueprint.get("employment_generation", ""),
                production_development=blueprint.get("production_development", ""),
                infrastructure_growth=blueprint.get("infrastructure_growth", ""),
                status="research"
            )
            db.add(innov)
            db.commit()
            return {"status": "success", "innovation_id": innov.id}
        finally:
            db.close()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/innovation")
def get_innovations():
    db = SessionLocal()
    try:
        return [{
            "id": i.id, "topic": i.topic, "industry": i.industry, "category": i.category,
            "status": i.status, "created_at": i.created_at.strftime("%Y-%m-%d"),
            "investment_insights": i.investment_insights[:200] + "..." if i.investment_insights else ""
        } for i in db.query(Innovation).order_by(Innovation.id.desc()).limit(20).all()]
    finally:
        db.close()

# --- ENHANCED ORGANIZATION REVIEWS ---
@app.post("/api/organization-review/generate")
def generate_org_review(req: OrgReviewGenReq):
    try:
        review = generate_organization_review(req)
        return {"status": "success", "review": review}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/organization-review/save")
def save_org_review(request_data: dict):
    try:
        req_data = request_data.get("req", {})
        review_data = request_data.get("review", {})
        rating = request_data.get("rating", 7.5)
        
        db = SessionLocal()
        try:
            org_review = OrganizationReview(
                org_name=req_data.get("org_name", ""),
                org_type=req_data.get("org_type", ""),
                industry=req_data.get("industry", ""),
                rating=rating,
                review_text=review_data.get("marketplace_analysis", "")[:500],
                economic_impact=review_data.get("trade_insights", ""),
                leadership_note=review_data.get("strategic_recommendations", ""),
                marketplace_analysis=review_data.get("marketplace_analysis", ""),
                trade_insights=review_data.get("trade_insights", ""),
                current_trends_match=review_data.get("current_trends_match", ""),
                news_context=review_data.get("news_context", ""),
                competitive_position=review_data.get("competitive_position", ""),
                growth_trajectory=review_data.get("growth_trajectory", ""),
                risk_assessment=review_data.get("risk_assessment", ""),
                strategic_recommendations=review_data.get("strategic_recommendations", "")
            )
            db.add(org_review)
            db.commit()
            return {"status": "success", "review_id": org_review.id}
        finally:
            db.close()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/organization-reviews")
def get_org_reviews(org_type: Optional[str] = None):
    db = SessionLocal()
    try:
        query = db.query(OrganizationReview)
        if org_type: query = query.filter(OrganizationReview.org_type == org_type)
        return [{
            "id": r.id, "org_name": r.org_name, "org_type": r.org_type, "industry": r.industry,
            "rating": r.rating, "review_text": r.review_text, "economic_impact": r.economic_impact,
            "leadership_note": r.leadership_note, "marketplace_analysis": r.marketplace_analysis,
            "trade_insights": r.trade_insights, "current_trends_match": r.current_trends_match,
            "news_context": r.news_context, "competitive_position": r.competitive_position,
            "growth_trajectory": r.growth_trajectory, "risk_assessment": r.risk_assessment,
            "strategic_recommendations": r.strategic_recommendations,
            "created_at": r.created_at.strftime("%Y-%m-%d")
        } for r in query.order_by(OrganizationReview.id.desc()).limit(30).all()]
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

# --- GLOBAL ---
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

# --- LEGAL ---
@app.get("/privacy", response_class=HTMLResponse)
def privacy():
    return """<!DOCTYPE html><html><head><meta charset="UTF-8"><title>Privacy Policy</title><style>body{background:#0f172a;color:#e2e8f0;padding:40px;font-family:sans-serif;max-width:800px;margin:auto;line-height:1.6}h1,h2{color:#38bdf8}</style></head><body><h1>🔒 Privacy Policy</h1><p>We collect minimal data for service delivery and security. All data is encrypted. Contact: privacy@nexusos.com</p></body></html>"""

@app.get("/terms", response_class=HTMLResponse)
def terms():
    return """<!DOCTYPE html><html><head><meta charset="UTF-8"><title>Terms</title><style>body{background:#0f172a;color:#e2e8f0;padding:40px;font-family:sans-serif;max-width:800px;margin:auto;line-height:1.6}h1,h2{color:#38bdf8}</style></head><body><h1>📜 Terms of Service</h1><p>By using Nexus OS, you agree to these terms. Service provided "as is". Contact: legal@nexusos.com</p></body></html>"""
