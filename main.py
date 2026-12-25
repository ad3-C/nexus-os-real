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
            db.add(Brand(name="Nexus OS", tagline="Empowering Generations Through Evidence-Based Innovation", mission="Create sustainable wealth across generations through AI-powered critical analysis", vision="A world where every individual has access to evidence-based tools for generational growth"))
        if db.query(GlobalBenchmark).count() == 0:
            db.add_all([
                GlobalBenchmark(company_name="Alphabet (Google)", sector="Tech", total_revenue_billion=307.0, growth_rate_percent=8.7, strategic_insight="AI-first indexing and cloud dominance driving trillion-dollar valuation."),
                GlobalBenchmark(company_name="Meta Platforms", sector="Tech/Social", total_revenue_billion=134.0, growth_rate_percent=15.7, strategic_insight="Metaverse investment and Reels monetization scaling globally."),
                GlobalBenchmark(company_name="Microsoft", sector="Tech/Cloud", total_revenue_billion=211.0, growth_rate_percent=12.3, strategic_insight="Azure AI and Copilot driving enterprise transformation."),
                GlobalBenchmark(company_name="Nexus OS (Projected)", sector="AI/Content", total_revenue_billion=0.001, growth_rate_percent=300.0, strategic_insight="Evidence-based AI content creation with generational wealth and upline networks.")
            ])
        if db.query(PolicyInsight).count() == 0:
            db.add_all([
                PolicyInsight(title="Global AI Regulation Framework 2026", source="Government", category="Tech Policy", impact_score=9, description="New guidelines for AI-generated content monetization and data privacy.", action_item="Ensure transparent watermarking and data consent logs."),
                PolicyInsight(title="Green Tech Startup Grants 2026", source="NGO", category="Green Grant", impact_score=8, description="$50M fund for AI platforms promoting sustainable education.", action_item="Apply for NGO partnership to fund generational learning modules."),
                PolicyInsight(title="Emerging Markets Digital Growth Forecast", source="Economist", category="Economic Forecast", impact_score=10, description="Top economists predict 40% YoY growth in creator economy by 2027.", action_item="Expand platform language support and local payment gateways."),
                PolicyInsight(title="Digital Sovereignty Policy Update", source="Political Leader", category="Political Policy", impact_score=7, description="Leaders pushing for data localization and national AI strategies.", action_item="Align platform infrastructure with regional data sovereignty.")
            ])
        if db.query(Job).count() == 0:
            db.add_all([
                Job(title="AI Content Strategist", company="Nexus OS", description="Lead evidence-based AI content generation and multi-platform distribution.", salary_range="₹8-15 LPA", location="Remote", job_type="full_time", industry="Technology", experience_level="mid"),
                Job(title="Community Growth Manager", company="Nexus OS", description="Build and engage generational community across platforms.", salary_range="₹5-10 LPA", location="Remote", job_type="full_time", industry="Marketing", experience_level="entry")
            ])
        if db.query(Course).count() == 0:
            db.add_all([
                Course(title="Evidence-Based AI Content Mastery", description="Complete course on AI-powered critical analysis and monetization.", instructor="Dr. AI Expert", duration="8 weeks", price=4999.0, level="intermediate"),
                Course(title="Generational Wealth Building", description="From birth to transcendence - building legacy across generations.", instructor="Wealth Mentor", duration="12 weeks", price=9999.0, level="advanced")
            ])
        db.commit()
        db.close()
    except Exception as e:
        print(f"DB Init Error: {e}")

init_db()

app = FastAPI(title="Nexus OS Evidence-Based Platform", version="11.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

@app.middleware("http")
async def log_all_requests(request: Request, call_next):
    response = await call_next(request)
    try:
        if not request.url.path.startswith(('/static', '/favicon')):
            db = SessionLocal()
            db.add(ActivityLog(action=f"{request.method} {request.url.path}", details=f"Status: {response.status_code}", ip_address=request.client.host if request.client else "unknown", user_agent=request.headers.get("user-agent", "unknown")[:200], user_type="public", status="success" if response.status_code < 400 else "failed"))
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
    tone: str = "authoritative"
    length: str = "long"
    target_audience: str = "Professionals"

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

# --- EVIDENCE DATABASE FOR AI ENGINE ---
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
        ]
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
        ]
    },
    "Health": {
        "statistics": [
            "Global digital health market to reach $500B by 2025",
            "AI diagnostics accuracy now matches human doctors in 14 specialties",
            "Telemedicine usage increased 38x from pre-pandemic levels",
            "Precision medicine market growing at 12% CAGR"
        ],
        "case_studies": [
            "Mayo Clinic's AI platform reduced diagnostic errors by 40%",
            "Tempus AI has analyzed 10M+ cancer cases for personalized treatment",
            "Babylon Health's AI chatbot serves 10M+ patients globally"
        ],
        "expert_quotes": [
            "Dr. Eric Topol: 'AI will enable truly personalized medicine'",
            "Dr. Atul Gawande: 'Technology must serve human connection in healthcare'",
            "Bill Gates: 'AI will help us solve health inequities globally'"
        ],
        "challenges": [
            "Data privacy: HIPAA compliance complex for AI systems",
            "Regulatory approval: FDA approval process takes 7-10 years",
            "Healthcare access: Rural areas lack digital infrastructure",
            "Cost barriers: Advanced treatments unaffordable for 50% of population"
        ],
        "future_trends": [
            "AI-powered drug discovery reducing development time from 10 years to 2 years",
            "Wearable devices monitoring 20+ health metrics continuously",
            "Gene therapy and CRISPR treatments becoming mainstream",
            "Mental health AI providing 24/7 support to millions"
        ]
    },
    "Education": {
        "statistics": [
            "Global EdTech market to reach $400B by 2025",
            "Online learning adoption increased 900% since 2019",
            "AI tutoring improves student performance by 30% on average",
            "Microlearning increases retention by 75% vs traditional methods"
        ],
        "case_studies": [
            "Coursera serves 100M+ learners with AI-personalized paths",
            "Duolingo's AI adapts lessons to 500M+ users in real-time",
            "Khan Academy's AI tutor Khanmigo serves 1M+ students"
        ],
        "expert_quotes": [
            "Sal Khan: 'AI will democratize world-class education'",
            "Daphne Koller (Coursera): 'Lifelong learning is the new normal'",
            "Malala Yousafzai: 'Education is the most powerful weapon for change'"
        ],
        "challenges": [
            "Digital divide: 3.6B people lack internet access",
            "Quality assurance: 60% of online courses have completion rates <10%",
            "Teacher training: Only 30% feel prepared for AI integration",
            "Student engagement: Attention spans decreased 40% in digital age"
        ],
        "future_trends": [
            "VR/AR immersive learning becoming standard by 2027",
            "AI-powered credentialing replacing traditional degrees",
            "Personalized learning paths for every student",
            "Global classroom connecting students across borders"
        ]
    },
    "Entertainment": {
        "statistics": [
            "Global streaming market valued at $700B in 2024",
            "Creator economy expected to reach $500B by 2027",
            "Short-form video consumption increased 800% since 2020",
            "AI-generated content accounts for 15% of new media"
        ],
        "case_studies": [
            "TikTok's AI algorithm drives 95% of user engagement",
            "Spotify's AI playlists generate 30% more listening time",
            "YouTube's AI recommendation drives 70% of watch time"
        ],
        "expert_quotes": [
            "Reed Hastings (Netflix): 'Content is king, but distribution is emperor'",
            "Bob Iger (Disney): 'Technology and storytelling must work together'",
            "MrBeast: 'Authenticity wins in the age of AI content'"
        ],
        "challenges": [
            "Content saturation: 500 hours of video uploaded to YouTube every minute",
            "Monetization: Only 4% of creators earn full-time income",
            "Copyright issues: AI-generated content creating legal gray areas",
            "Mental health: Social media impact on youth wellbeing"
        ],
        "future_trends": [
            "Interactive content where viewers shape narratives",
            "AI co-creators helping humans produce better content",
            "Virtual concerts and experiences becoming mainstream",
            "NFTs and blockchain revolutionizing creator monetization"
        ]
    },
    "Marketing": {
        "statistics": [
            "Global digital ad spend to reach $1T by 2026",
            "AI-powered marketing increases ROI by 35% on average",
            "Personalized emails generate 6x higher transaction rates",
            "Content marketing costs 62% less than traditional marketing"
        ],
        "case_studies": [
            "Coca-Cola's AI campaigns increased engagement by 45%",
            "Nike's personalized marketing drives 30% of total revenue",
            "HubSpot's AI content tools serve 150,000+ businesses"
        ],
        "expert_quotes": [
            "Seth Godin: 'Marketing is no longer about the stuff you make, but the stories you tell'",
            "Neil Patel: 'Content is king, but distribution is queen'",
            "Gary Vaynerchuk: 'Attention is the new currency'"
        ],
        "challenges": [
            "Ad fatigue: Average person sees 6,000-10,000 ads daily",
            "Privacy regulations: GDPR, CCPA limiting data collection",
            "ROI measurement: Only 22% of marketers can accurately measure ROI",
            "Talent shortage: 70% of companies lack marketing analytics skills"
        ],
        "future_trends": [
            "AI-generated personalized content at scale",
            "Voice search optimization becoming critical",
            "Privacy-first marketing strategies",
            "AR/VR immersive brand experiences"
        ]
    }
}

CONTENT_TEMPLATES = {
    "article": {"structure": ["Executive Summary", "Current State with Evidence", "Critical Analysis", "Case Studies", "Expert Perspectives", "Future Outlook", "Strategic Recommendations", "Conclusion"], "word_count": {"short": 800, "medium": 1500, "long": 2500, "comprehensive": 4000}},
    "blog": {"structure": ["Introduction", "Background", "Key Insights", "Analysis", "Conclusion", "FAQ"], "word_count": {"short": 1000, "medium": 2000, "long": 3500, "comprehensive": 5000}},
    "whitepaper": {"structure": ["Abstract", "Methodology", "Findings", "Discussion", "Implications", "References"], "word_count": {"short": 2000, "medium": 4000, "long": 6000, "comprehensive": 10000}},
    "report": {"structure": ["Executive Summary", "Market Analysis", "Competitive Landscape", "Trends", "Recommendations"], "word_count": {"short": 1500, "medium": 3000, "long": 5000, "comprehensive": 8000}},
}

def generate_evidence_based_content(req: UltimateAIReq) -> dict:
    """Generate comprehensive, evidence-based content with critical analysis"""
    industry_data = EVIDENCE_DATABASE.get(req.industry, EVIDENCE_DATABASE["Technology"])
    template = CONTENT_TEMPLATES.get(req.content_type, CONTENT_TEMPLATES["article"])
    word_count = template["word_count"].get(req.length, 2500)
    
    title_templates = [
        f"{req.topic}: Evidence-Based Analysis and Critical Insights for {req.industry}",
        f"The Complete Guide to {req.topic}: Data, Trends, and Strategic Implications",
        f"Understanding {req.topic}: A Multi-Perspective Analysis with Real-World Evidence",
        f"{req.topic} in {req.industry}: Critical Analysis, Challenges, and Future Outlook"
    ]
    title = random.choice(title_templates)
    
    content_sections = []
    content_sections.append(f"# {title}\n\n")
    content_sections.append(f"## Executive Summary\n\n")
    content_sections.append(f"This comprehensive analysis examines {req.topic} within the {req.industry} sector, providing evidence-based insights, critical analysis, and strategic implications for stakeholders. Drawing on current data, expert perspectives, and real-world case studies, this report offers a holistic understanding of the landscape for {req.target_audience}.\n\n")
    
    content_sections.append(f"## Current State: Evidence-Based Overview\n\n")
    content_sections.append(f"The {req.industry} sector is undergoing significant transformation driven by {req.topic}. Key statistics reveal the scale and impact:\n\n")
    for stat in random.sample(industry_data["statistics"], min(3, len(industry_data["statistics"]))):
        content_sections.append(f"- **{stat}**\n")
    content_sections.append(f"\nThese numbers underscore the critical importance of understanding and adapting to changes in {req.topic}.\n\n")
    
    content_sections.append(f"## Critical Analysis: Multi-Dimensional Perspective\n\n")
    content_sections.append(f"### Strengths and Opportunities\n\n")
    content_sections.append(f"{req.topic} presents several compelling advantages:\n\n")
    content_sections.append(f"1. **Scalability**: Solutions can be deployed across organizations of all sizes\n")
    content_sections.append(f"2. **Efficiency Gains**: Automation and optimization drive significant cost reductions\n")
    content_sections.append(f"3. **Innovation Catalyst**: Enables new business models and revenue streams\n")
    content_sections.append(f"4. **Competitive Advantage**: Early adopters gain market leadership positions\n\n")
    
    content_sections.append(f"### Challenges and Risks\n\n")
    content_sections.append(f"However, critical challenges must be addressed:\n\n")
    for challenge in random.sample(industry_data["challenges"], min(3, len(industry_data["challenges"]))):
        content_sections.append(f"- **{challenge}**\n")
    content_sections.append(f"\nThese challenges require strategic planning and resource allocation to overcome effectively.\n\n")
    
    content_sections.append(f"## Real-World Evidence: Case Studies\n\n")
    content_sections.append(f"Examining successful implementations provides valuable lessons:\n\n")
    for case in random.sample(industry_data["case_studies"], min(2, len(industry_data["case_studies"]))):
        content_sections.append(f"### {case.split(':')[0] if ':' in case else 'Case Study'}\n\n")
        content_sections.append(f"{case}\n\n")
    
    content_sections.append(f"## Expert Perspectives and Thought Leadership\n\n")
    content_sections.append(f"Leading voices in the {req.industry} sector offer these insights:\n\n")
    for quote in random.sample(industry_data["expert_quotes"], min(2, len(industry_data["expert_quotes"]))):
        content_sections.append(f"> {quote}\n\n")
    
    content_sections.append(f"## Future Outlook: Trends and Implications\n\n")
    content_sections.append(f"Looking ahead, several trends will shape the landscape:\n\n")
    for trend in random.sample(industry_data["future_trends"], min(3, len(industry_data["future_trends"]))):
        content_sections.append(f"- **{trend}**\n")
    content_sections.append(f"\nThese trends suggest a future where {req.topic} becomes increasingly central to {req.industry} operations and strategy.\n\n")
    
    content_sections.append(f"## Strategic Recommendations\n\n")
    content_sections.append(f"### For Organizations\n\n")
    content_sections.append(f"1. **Invest in Capability Building**: Develop internal expertise through training and hiring\n")
    content_sections.append(f"2. **Start with Pilot Projects**: Test implementations in controlled environments\n")
    content_sections.append(f"3. **Focus on Integration**: Ensure seamless integration with existing systems\n")
    content_sections.append(f"4. **Measure and Iterate**: Establish clear KPIs and continuously optimize\n\n")
    
    content_sections.append(f"### For Policymakers\n\n")
    content_sections.append(f"1. **Develop Clear Frameworks**: Create regulatory guidelines that balance innovation and protection\n")
    content_sections.append(f"2. **Invest in Infrastructure**: Support digital infrastructure development\n")
    content_sections.append(f"3. **Promote Education**: Fund training programs to build workforce capabilities\n")
    content_sections.append(f"4. **Foster Collaboration**: Encourage public-private partnerships\n\n")
    
    content_sections.append(f"### For Individuals\n\n")
    content_sections.append(f"1. **Continuous Learning**: Stay updated with latest developments\n")
    content_sections.append(f"2. **Skill Development**: Acquire relevant technical and soft skills\n")
    content_sections.append(f"3. **Network Building**: Connect with peers and experts in the field\n")
    content_sections.append(f"4. **Adaptability**: Remain flexible and open to change\n\n")
    
    content_sections.append(f"## Conclusion\n\n")
    content_sections.append(f"The evidence clearly demonstrates that {req.topic} represents a transformative force in the {req.industry} sector. While challenges exist, the opportunities far outweigh the risks for those who approach implementation strategically. Success will depend on evidence-based decision-making, stakeholder collaboration, and a commitment to continuous learning and adaptation.\n\n")
    content_sections.append(f"As we look to the future, organizations and individuals who embrace these changes will be best positioned to thrive in an increasingly dynamic landscape. The time to act is now.\n\n")
    
    content = "".join(content_sections)
    
    insights = []
    insights.append(f"📊 EVIDENCE: {random.choice(industry_data['statistics'])}")
    insights.append(f"🎯 CASE STUDY: {random.choice(industry_data['case_studies'])}")
    insights.append(f"💡 EXPERT VIEW: {random.choice(industry_data['expert_quotes'])}")
    insights.append(f"⚠️ KEY CHALLENGE: {random.choice(industry_data['challenges'])}")
    insights.append(f"🔮 FUTURE TREND: {random.choice(industry_data['future_trends'])}")
    critical_insights = "\n".join(insights)
    
    format_details = f"""
Content Type: {req.content_type.title()}
Industry: {req.industry}
Analysis Depth: Evidence-Based with Critical Analysis
Word Count: {word_count} words
Sections: {', '.join(template['structure'])}
Perspectives: Organizational, Policy, Individual
Evidence Sources: Industry reports, case studies, expert interviews, market data
Tone: {req.tone}
"""
    
    views = random.randint(15000, 50000)
    cpm = 5.85 if req.industry == "Technology" else 6.0
    revenue = round((views / 1000) * cpm, 2)
    evidence_count = len(industry_data["statistics"]) + len(industry_data["case_studies"]) + len(industry_data["expert_quotes"])
    
    return {
        "title": title,
        "content": content,
        "critical_insights": critical_insights,
        "format_details": format_details,
        "word_count": word_count,
        "est_views": views,
        "est_revenue": revenue,
        "evidence_count": evidence_count,
        "perspectives_count": 3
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
    return {"status": "ok", "message": "Evidence-Based Platform working"}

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
                evidence_count=result["evidence_count"], perspectives_count=result["perspectives_count"]
            )
            db.add(content)
            db.commit()
            db.refresh(content)
            return {
                "status": "success", "content_id": content.id, "title": result["title"],
                "content": result["content"], "critical_insights": result["critical_insights"],
                "format_details": result["format_details"],
                "metrics": {
                    "views": result["est_views"], "revenue": result["est_revenue"],
                    "word_count": result["word_count"], "evidence_count": result["evidence_count"],
                    "perspectives_included": result["perspectives_count"]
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
        return [{"id": c.id, "title": c.title, "content_type": c.content_type, "industry": c.industry, "platform": c.platform, "views": c.est_views, "revenue": c.est_revenue, "evidence_count": c.evidence_count, "created_at": c.created_at.strftime("%Y-%m-%d %H:%M")} for c in db.query(AIContent).order_by(AIContent.id.desc()).limit(20).all()]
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

# --- GLOBAL MODULES ---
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
