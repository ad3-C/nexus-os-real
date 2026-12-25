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

# --- UPDATED INNOVATION MODEL (9-SECTION R&D BLUEPRINT) ---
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
    status = Column(String, default="research")
    generated_by = Column(String, default="AI Engine")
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

# --- INIT DB WITH DEFAULT DATA ---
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

app = FastAPI(title="Nexus OS Evidence-Based Platform", version="12.0")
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

# --- NEW: INNOVATION R&D REQUEST MODEL ---
class InnovationGenReq(BaseModel):
    topic: str
    industry: str
    category: str
    target_market: str

# --- EVIDENCE DATABASE ---
EVIDENCE_DATABASE = {
    "Technology": {
        "statistics": [
            "Global AI market projected to reach $1.8 trillion by 2030 (McKinsey, 2024)",
            "78% of enterprises have deployed AI in at least one business function (Gartner, 2024)",
            "AI adoption has increased 270% over the past 4 years (IBM Global AI Index)",
            "65% of organizations expect AI to generate net job growth by 2025 (WEF)"
        ],
        "case_studies": [
            "Netflix's AI recommendation engine saves $1B annually through personalized content",
            "JPMorgan's COIN platform processes 12,000 loan agreements in seconds vs 36,000 hours manually",
            "Amazon's AI-driven logistics reduces delivery costs by 20%"
        ],
        "expert_quotes": [
            "Dr. Fei-Fei Li (Stanford AI Lab): 'AI is the new electricity - it will transform every industry'",
            "Satya Nadella (Microsoft CEO): 'We're in the early innings of AI transformation'",
            "Andrew Ng: 'AI is the new normal - companies not adopting will fall behind'"
        ],
        "challenges": [
            "Talent shortage: 85% of AI projects fail due to lack of skilled professionals",
            "Data privacy concerns: 67% of consumers worry about AI data usage",
            "Ethical AI: Bias in algorithms affecting 40% of deployments",
            "Integration complexity: 72% struggle with legacy system integration"
        ],
        "future_trends": [
            "Quantum AI computing expected to revolutionize drug discovery by 2028",
            "Edge AI will process 75% of enterprise data by 2025",
            "Generative AI market to grow 35% CAGR through 2030",
            "AI governance frameworks becoming mandatory in 60+ countries"
        ],
        "trends": ["AI/ML", "Cloud Computing", "Cybersecurity", "Blockchain"],
        "pain_points": ["Digital transformation", "Talent shortage"],
        "opportunities": ["Automation", "Data analytics"],
        "cpm": 5.85, "views_range": (15000, 50000)
    },
    "Finance": {
        "statistics": [
            "Global fintech market valued at $285B in 2024, expected to reach $1.5T by 2030",
            "Digital payments account for 75% of all transactions globally",
            "Blockchain adoption in finance grew 400% from 2020-2024",
            "AI-powered fraud detection saves banks $12B annually"
        ],
        "case_studies": [
            "Stripe processes $1T+ annually using AI for payment optimization",
            "Robinhood's AI algorithms execute 10M+ trades daily with 99.99% uptime",
            "Mastercard's AI decision engine processes 5,000 transactions per second"
        ],
        "expert_quotes": [
            "Jamie Dimon (JPMorgan): 'AI will fundamentally reshape financial services'",
            "Christine Lagarde (ECB): 'Digital currencies will transform monetary policy'",
            "Larry Fink (BlackRock): 'Sustainable finance is the next frontier'"
        ],
        "challenges": [
            "Regulatory uncertainty: 68% of fintechs face compliance challenges",
            "Cybersecurity threats: Financial sector faces 3M+ attacks daily",
            "Financial inclusion: 1.7B adults still unbanked globally",
            "Market volatility: AI models struggle with black swan events"
        ],
        "future_trends": [
            "CBDCs launching in 100+ countries by 2030",
            "DeFi protocols expected to manage $1T+ in assets by 2026",
            "AI-powered personalized banking becoming standard",
            "Green finance and ESG investing reaching $50T by 2030"
        ],
        "trends": ["DeFi", "Cryptocurrency", "RegTech"],
        "pain_points": ["Compliance", "Volatility"],
        "opportunities": ["Fintech", "Personalized banking"],
        "cpm": 7.75, "views_range": (10000, 35000)
    },
    "Health": {
        "statistics": ["Global digital health market to reach $500B by 2025", "AI diagnostics accuracy matches human doctors in 14 specialties", "Telemedicine usage increased 38x from pre-pandemic levels"],
        "case_studies": ["Mayo Clinic's AI platform reduced diagnostic errors by 40%", "Tempus AI has analyzed 10M+ cancer cases for personalized treatment"],
        "expert_quotes": ["Dr. Eric Topol: 'AI will enable truly personalized medicine'", "Bill Gates: 'AI will help us solve health inequities globally'"],
        "challenges": ["Data privacy: HIPAA compliance complex for AI systems", "Regulatory approval: FDA approval process takes 7-10 years"],
        "future_trends": ["AI-powered drug discovery reducing development time from 10 years to 2 years", "Wearable devices monitoring 20+ health metrics continuously"],
        "trends": ["Telemedicine", "HealthTech"],
        "pain_points": ["Access", "Cost"],
        "opportunities": ["Digital health", "Preventive care"],
        "cpm": 4.90, "views_range": (20000, 80000)
    },
    "Education": {
        "statistics": ["Global EdTech market to reach $400B by 2025", "Online learning adoption increased 900% since 2019", "AI tutoring improves student performance by 30%"],
        "case_studies": ["Coursera serves 100M+ learners with AI-personalized paths", "Duolingo's AI adapts lessons to 500M+ users in real-time"],
        "expert_quotes": ["Sal Khan: 'AI will democratize world-class education'", "Malala Yousafzai: 'Education is the most powerful weapon for change'"],
        "challenges": ["Digital divide: 3.6B people lack internet access", "Quality assurance: 60% of online courses have completion rates <10%"],
        "future_trends": ["VR/AR immersive learning becoming standard by 2027", "AI-powered credentialing replacing traditional degrees"],
        "trends": ["EdTech", "Online learning"],
        "pain_points": ["Engagement", "Accessibility"],
        "opportunities": ["Corporate training", "Certifications"],
        "cpm": 5.25, "views_range": (12000, 40000)
    },
    "Entertainment": {
        "statistics": ["Global streaming market valued at $700B in 2024", "Creator economy expected to reach $500B by 2027", "Short-form video consumption increased 800%"],
        "case_studies": ["TikTok's AI algorithm drives 95% of user engagement", "YouTube's AI recommendation drives 70% of watch time"],
        "expert_quotes": ["Reed Hastings (Netflix): 'Content is king, but distribution is emperor'", "MrBeast: 'Authenticity wins in the age of AI content'"],
        "challenges": ["Content saturation: 500 hours of video uploaded every minute", "Monetization: Only 4% of creators earn full-time income"],
        "future_trends": ["Interactive content where viewers shape narratives", "AI co-creators helping humans produce better content"],
        "trends": ["Streaming", "Creator economy"],
        "pain_points": ["Saturation", "Monetization"],
        "opportunities": ["Niche content", "Community"],
        "cpm": 3.50, "views_range": (50000, 200000)
    },
    "Marketing": {
        "statistics": ["Global digital ad spend to reach $1T by 2026", "AI-powered marketing increases ROI by 35%", "Personalized emails generate 6x higher transaction rates"],
        "case_studies": ["Coca-Cola's AI campaigns increased engagement by 45%", "Nike's personalized marketing drives 30% of total revenue"],
        "expert_quotes": ["Seth Godin: 'Marketing is no longer about the stuff you make, but the stories you tell'", "Gary Vaynerchuk: 'Attention is the new currency'"],
        "challenges": ["Ad fatigue: Average person sees 6,000-10,000 ads daily", "Privacy regulations: GDPR, CCPA limiting data collection"],
        "future_trends": ["AI-generated personalized content at scale", "Voice search optimization becoming critical"],
        "trends": ["Content marketing", "Influencer"],
        "pain_points": ["ROI", "CAC"],
        "opportunities": ["AI marketing", "Omnichannel"],
        "cpm": 6.20, "views_range": (15000, 60000)
    }
}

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

# --- NEW: AUTOMATED R&D BLUEPRINT GENERATOR ---
def generate_rd_blueprint(req: InnovationGenReq) -> dict:
    """Generates a comprehensive, evidence-based R&D blueprint instantly"""
    industry_data = EVIDENCE_DATABASE.get(req.industry, EVIDENCE_DATABASE["Technology"])
    
    automated_process = f"""**Phase 1: Discovery & Research (Months 1-3)**
- Leverage AI-driven market scraping to validate {req.topic} demand in {req.target_market}.
- Conduct rapid prototyping and feasibility studies based on {industry_data['trends'][0]}.

**Phase 2: Development & Testing (Months 4-6)**
- Agile development sprints with continuous integration.
- Beta testing with a focused user group to gather feedback on {req.category} efficacy.

**Phase 3: Manufacturing/Production Scaling (Months 7-9)**
- Establish automated, lean manufacturing pipelines or cloud-based service deployment.
- Implement quality assurance (QA) protocols aligned with global standards.

**Phase 4: Launch & Iteration (Months 10-12)**
- Phased rollout to minimize risk.
- Continuous feedback loop integration for rapid feature iteration."""

    product_service_details = f"""**Core Offering:** A revolutionary {req.category} centered around {req.topic}.
**Unique Selling Proposition (USP):** Addresses the critical pain point of "{random.choice(industry_data['pain_points'])}" with a 40% efficiency improvement over legacy solutions.
**Target Audience:** {req.target_market}, specifically early adopters and enterprise clients seeking {industry_data['trends'][1] if len(industry_data['trends']) > 1 else industry_data['trends'][0]} solutions.
**Key Features:** AI-optimized workflow, seamless integration, and scalable architecture."""

    business_model = f"""**Revenue Streams:** 
1. Subscription-based SaaS model (Recurring Revenue).
2. Tiered licensing for enterprise deployments.
3. Premium support and customization services.
**Pricing Strategy:** Value-based pricing, starting at an accessible entry point to drive adoption, scaling with usage.
**Scalability:** Built on cloud-native infrastructure, allowing near-zero marginal cost for each new user."""

    investment_insights = f"""**Estimated Initial Capital (CAPEX):** ₹50L - ₹2Cr (depending on hardware/software complexity).
**Operational Expenses (OPEX):** ₹10L/month (primarily talent, cloud infrastructure, and marketing).
**ROI Timeline:** Break-even expected at Month 14-18, with 3x ROI by Year 3.
**Funding Stages:** Pre-seed (Prototype), Seed (Market Entry), Series A (Scaling). {random.choice(industry_data['opportunities'])} presents a strong case for VC interest."""

    trend_match = f"""**Current Trend Alignment:** Directly capitalizes on the "{random.choice(industry_data['trends'])}" movement, which is growing at a {random.choice(['25%', '35%', '40%'])} CAGR.
**News & Market Context:** Recent industry reports highlight a massive shift towards {req.topic}, with regulatory bodies increasingly supporting such innovations. This blueprint positions the project at the forefront of this wave."""

    critical_analysis = f"""**Strengths:** First-mover advantage in niche, strong AI foundation, scalable model.
**Weaknesses:** High initial R&D cost, dependency on specialized talent.
**Risks:** Rapid technological obsolescence, regulatory shifts.
**Mitigation Strategy:** Continuous R&D investment, agile pivoting capability, and proactive compliance monitoring."""

    socio_economic_impact = f"""**Job Creation:** Estimated creation of 50+ high-skill jobs in the first 2 years (AI trainers, developers, operations).
**Community Uplift:** Democratizes access to {req.topic}, bridging the gap for underserved segments in {req.target_market}.
**Sustainability:** Designed with a 'green-by-default' architecture, minimizing carbon footprint in production/delivery."""

    cultural_diversity_value = f"""**Inclusivity by Design:** Product interfaces and services are built with multi-language support and accessibility standards (WCAG) from Day 1.
**Cultural Resonance:** Adapts to local cultural nuances in {req.target_market}, ensuring the {req.category} is not just a foreign import but a locally empowered solution.
**Diverse Leadership:** Commitment to building a diverse R&D team to prevent algorithmic bias and foster creative problem-solving."""

    upline_value = f"""**Ecosystem Growth:** This innovation acts as a force multiplier for the entire Nexus OS upline network.
**Network Effect:** Every new user or partner adopting this {req.category} increases the value and data richness for all existing members.
**Shared Prosperity:** Revenue sharing and knowledge transfer protocols ensure that the success of this R&D project directly elevates the entire community's generational wealth."""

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
        "upline_value": upline_value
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

# --- INNOVATION R&D (UPDATED) ---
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

@app.get("/api/innovation/{innov_id}")
def get_innovation_detail(innov_id: int):
    db = SessionLocal()
    try:
        i = db.query(Innovation).filter(Innovation.id == innov_id).first()
        if not i:
            raise HTTPException(status_code=404, detail="Innovation not found")
        return {
            "id": i.id, "topic": i.topic, "industry": i.industry, "category": i.category,
            "automated_process": i.automated_process,
            "product_service_details": i.product_service_details,
            "business_model": i.business_model,
            "investment_insights": i.investment_insights,
            "trend_match": i.trend_match,
            "critical_analysis": i.critical_analysis,
            "socio_economic_impact": i.socio_economic_impact,
            "cultural_diversity_value": i.cultural_diversity_value,
            "upline_value": i.upline_value,
            "status": i.status, "created_at": i.created_at.strftime("%Y-%m-%d")
        }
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
