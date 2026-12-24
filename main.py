import os
import random
import razorpay
import hmac
import hashlib
from datetime import datetime, timedelta
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy import create_engine, Column, Integer, String, Float, DateTime, Text, Boolean
from sqlalchemy.orm import declarative_base, sessionmaker

# --- DATABASE SETUP ---
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./nexus.db")
connect_args = {"check_same_thread": False} if "sqlite" in DATABASE_URL else {}

engine = create_engine(DATABASE_URL, connect_args=connect_args)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

# --- RAZORPAY SETUP ---
RAZORPAY_KEY_ID = os.getenv("RAZORPAY_KEY_ID", "")
RAZORPAY_KEY_SECRET = os.getenv("RAZORPAY_KEY_SECRET", "")
RAZORPAY_WEBHOOK_SECRET = os.getenv("RAZORPAY_WEBHOOK_SECRET", "")

razorpay_client = None
if RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET:
    razorpay_client = razorpay.Client(auth=(RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET))

# --- DATABASE MODELS ---
class Settlement(Base):
    __tablename__ = "settlements"
    id = Column(Integer, primary_key=True, index=True)
    total_generated = Column(Float, default=0.0)  # Total estimated + actual
    total_received = Column(Float, default=0.0)   # Actual received from platforms + payments
    settled = Column(Float, default=0.0)          # Money in bank account
    pending = Column(Float, default=0.0)          # Pending from platforms
    last_updated = Column(DateTime, default=datetime.utcnow)

class AIContent(Base):
    __tablename__ = "ai_content"
    id = Column(Integer, primary_key=True, index=True)
    title = Column(String)
    industry = Column(String)
    description = Column(Text)
    est_views = Column(Integer, default=0)
    est_revenue = Column(Float, default=0.0)
    created_at = Column(DateTime, default=datetime.utcnow)

class SharedContent(Base):
    __tablename__ = "shared_content"
    id = Column(Integer, primary_key=True, index=True)
    content_id = Column(Integer)
    title = Column(String)
    platform = Column(String)
    share_url = Column(String)
    status = Column(String, default="pending")  # pending, published, monetized
    views = Column(Integer, default=0)
    impressions = Column(Integer, default=0)
    retention_time = Column(Float, default=0.0)  # in minutes
    engagement_rate = Column(Float, default=0.0)  # percentage
    actual_revenue = Column(Float, default=0.0)   # Real revenue from platform
    published_at = Column(DateTime, nullable=True)
    monetized_at = Column(DateTime, nullable=True)

class PlatformRevenue(Base):
    __tablename__ = "platform_revenue"
    id = Column(Integer, primary_key=True, index=True)
    platform = Column(String)
    period = Column(String)  # e.g., "2024-12"
    total_views = Column(Integer, default=0)
    total_impressions = Column(Integer, default=0)
    total_revenue = Column(Float, default=0.0)
    settlement_status = Column(String, default="pending")  # pending, processing, received
    expected_date = Column(DateTime, nullable=True)
    received_date = Column(DateTime, nullable=True)
    penalty = Column(Float, default=0.0)  # Penalty for late payment
    notes = Column(Text, nullable=True)

class Payment(Base):
    __tablename__ = "payments"
    id = Column(Integer, primary_key=True, index=True)
    payment_link_id = Column(String, unique=True)
    payment_link_url = Column(String)
    amount = Column(Float)
    currency = Column(String, default="INR")
    status = Column(String, default="created")
    razorpay_payment_id = Column(String, nullable=True)
    customer_email = Column(String, nullable=True)
    customer_contact = Column(String, nullable=True)
    purpose = Column(String, default="general")  # consultation, course, product, etc.
    created_at = Column(DateTime, default=datetime.utcnow)
    paid_at = Column(DateTime, nullable=True)

class Reinvestment(Base):
    __tablename__ = "reinvestments"
    id = Column(Integer, primary_key=True, index=True)
    amount = Column(Float)
    category = Column(String)  # production, infrastructure, employment, innovation
    description = Column(Text)
    status = Column(String, default="planned")  # planned, in_progress, completed
    created_at = Column(DateTime, default=datetime.utcnow)
    completed_at = Column(DateTime, nullable=True)

# Initialize DB
try:
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    if db.query(Settlement).count() == 0:
        db.add(Settlement(total_generated=0.0, total_received=0.0, settled=0.0, pending=0.0))
        db.commit()
    db.close()
except Exception as e:
    print("DB Init:", e)

app = FastAPI(title="Nexus OS - Real Revenue Tracking")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

# --- REQUEST MODELS ---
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

class PlatformRevenueReq(BaseModel):
    platform: str
    period: str
    total_views: int
    total_impressions: int
    total_revenue: float
    expected_date: str = None

class ReinvestReq(BaseModel):
    amount: float
    category: str
    description: str

PLATFORMS = {
    "YouTube": {"cpm": 5.25, "url": "https://studio.youtube.com", "icon": "📺", "settlement_days": 30},
    "TikTok": {"cpm": 3.50, "url": "https://www.tiktok.com/upload", "icon": "🎵", "settlement_days": 30},
    "Instagram": {"cpm": 4.10, "url": "https://www.instagram.com/", "icon": "📸", "settlement_days": 30},
    "X (Twitter)": {"cpm": 2.80, "url": "https://twitter.com/compose/tweet", "icon": "🐦", "settlement_days": 30},
    "LinkedIn": {"cpm": 6.50, "url": "https://www.linkedin.com/feed/?shareActive=true", "icon": "💼", "settlement_days": 30},
    "Facebook": {"cpm": 3.20, "url": "https://www.facebook.com/", "icon": "👥", "settlement_days": 30},
    "Medium": {"cpm": 5.80, "url": "https://medium.com/new-story", "icon": "📝", "settlement_days": 30},
    "Reddit": {"cpm": 2.50, "url": "https://www.reddit.com/submit", "icon": "🔴", "settlement_days": 30}
}

INDUSTRIES = {
    "Technology": {"cpm": 5.85, "views": (15000, 50000)},
    "Finance": {"cpm": 7.75, "views": (10000, 35000)},
    "Health": {"cpm": 4.90, "views": (20000, 80000)},
    "Education": {"cpm": 5.25, "views": (12000, 40000)},
    "Entertainment": {"cpm": 3.50, "views": (50000, 200000)}
}

# --- BASIC ROUTES ---
@app.get("/", response_class=HTMLResponse)
def home():
    try:
        with open("index.html", "r", encoding="utf-8") as f:
            return f.read()
    except Exception as e:
        return HTMLResponse(f"<h1 style='background:#0f172a;color:white;padding:40px;'>Backend Live! Error: {str(e)}</h1>")

# --- EXPANDED DASHBOARD ---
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
        
        # Platform-wise breakdown
        platform_stats = {}
        monetized_shares = db.query(SharedContent).filter(SharedContent.status == "monetized").all()
        for share in monetized_shares:
            if share.platform not in platform_stats:
                platform_stats[share.platform] = {
                    "revenue": 0.0, 
                    "views": 0, 
                    "impressions": 0,
                    "icon": PLATFORMS.get(share.platform, {}).get("icon", "📊")
                }
            platform_stats[share.platform]["revenue"] += share.actual_revenue
            platform_stats[share.platform]["views"] += share.views
            platform_stats[share.platform]["impressions"] += share.impressions
        
        # Payment revenue
        payment_revenue = db.query(Payment).filter(Payment.status == "paid").all()
        total_payment_revenue = sum(p.amount for p in payment_revenue)
        
        # Platform revenue pending
        platform_pending = db.query(PlatformRevenue).filter(PlatformRevenue.settlement_status == "pending").all()
        total_platform_pending = sum(p.total_revenue for p in platform_pending)
        
        # Reinvestment tracking
        reinvestments = db.query(Reinvestment).all()
        total_reinvested = sum(r.amount for r in reinvestments if r.status == "completed")
        
        return {
            "total_generated": s.total_generated,
            "total_received": s.total_received,
            "settled": s.settled,
            "pending": s.pending,
            "platform_pending": total_platform_pending,
            "payment_revenue": total_payment_revenue,
            "total_reinvested": total_reinvested,
            "platforms": platform_stats,
            "last_updated": s.last_updated.strftime("%Y-%m-%d %H:%M") if s.last_updated else None
        }
    finally:
        db.close()

# --- AI CONTENT GENERATION ---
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

# --- SHARE TO PLATFORMS ---
@app.post("/api/share-content")
def share_content(req: ShareReq):
    db = SessionLocal()
    try:
        content = db.query(AIContent).filter(AIContent.id == req.content_id).first()
        if not content: raise HTTPException(status_code=404, detail="Content not found")
        p = PLATFORMS.get(req.platform, {"cpm": 3.0, "url": "#"})
        views = int(content.est_views * 0.6)
        est_revenue = round((views / 1000) * p["cpm"], 2)
        
        db.add(SharedContent(
            content_id=content.id, 
            title=content.title, 
            platform=req.platform, 
            share_url=p["url"], 
            status="pending",
            views=views,
            actual_revenue=0.0  # Actual revenue will be updated when monetized
        ))
        db.commit()
        return {"status": "success", "share_url": p["url"], "estimated_revenue": est_revenue}
    finally:
        db.close()

@app.get("/api/shared-content")
def shared_content():
    db = SessionLocal()
    try:
        return [{
            "id": s.id, 
            "title": s.title, 
            "platform": s.platform, 
            "share_url": s.share_url, 
            "status": s.status,
            "views": s.views,
            "impressions": s.impressions,
            "retention_time": s.retention_time,
            "engagement_rate": s.engagement_rate,
            "actual_revenue": s.actual_revenue
        } for s in db.query(SharedContent).order_by(SharedContent.id.desc()).limit(20).all()]
    finally:
        db.close()

# --- MONETIZE CONTENT (Real Revenue from Platforms) ---
@app.post("/api/monetize-content")
def monetize_content(req: MonetizeReq):
    """Jab platform se actual revenue aaye, tab ye call karein"""
    db = SessionLocal()
    try:
        share = db.query(SharedContent).filter(SharedContent.id == req.share_id).first()
        if not share:
            raise HTTPException(status_code=404, detail="Share not found")
        
        share.status = "monetized"
        share.views = req.actual_views
        share.impressions = req.actual_impressions
        share.retention_time = req.retention_time
        share.engagement_rate = req.engagement_rate
        share.actual_revenue = req.actual_revenue
        share.monetized_at = datetime.utcnow()
        
        # Update settlement
        s = db.query(Settlement).order_by(Settlement.id.desc()).first()
        if not s:
            s = Settlement(total_generated=0.0, total_received=0.0, settled=0.0, pending=0.0)
        
        s.total_generated += req.actual_revenue
        s.total_received += req.actual_revenue
        s.pending += req.actual_revenue  # Platform se paisa aane wala hai
        
        db.commit()
        
        return {
            "status": "success", 
            "message": f"Content monetized! ₹{req.actual_revenue} will be received from {share.platform}",
            "actual_revenue": req.actual_revenue
        }
    finally:
        db.close()

# --- PLATFORM REVENUE TRACKING ---
@app.post("/api/platform-revenue")
def add_platform_revenue(req: PlatformRevenueReq):
    """Platform se expected revenue record karein"""
    db = SessionLocal()
    try:
        expected_date = datetime.strptime(req.expected_date, "%Y-%m-%d") if req.expected_date else datetime.utcnow() + timedelta(days=30)
        
        db.add(PlatformRevenue(
            platform=req.platform,
            period=req.period,
            total_views=req.total_views,
            total_impressions=req.total_impressions,
            total_revenue=req.total_revenue,
            expected_date=expected_date,
            settlement_status="pending"
        ))
        db.commit()
        
        return {"status": "success", "message": f"Platform revenue recorded: ₹{req.total_revenue} from {req.platform}"}
    finally:
        db.close()

@app.get("/api/platform-revenue")
def get_platform_revenue():
    db = SessionLocal()
    try:
        revenues = db.query(PlatformRevenue).order_by(PlatformRevenue.id.desc()).limit(30).all()
        return [{
            "id": r.id,
            "platform": r.platform,
            "period": r.period,
            "total_views": r.total_views,
            "total_revenue": r.total_revenue,
            "status": r.settlement_status,
            "expected_date": r.expected_date.strftime("%Y-%m-%d") if r.expected_date else None,
            "received_date": r.received_date.strftime("%Y-%m-%d") if r.received_date else None,
            "penalty": r.penalty
        } for r in revenues]
    finally:
        db.close()

# --- RECEIVE PLATFORM PAYMENT ---
@app.post("/api/receive-platform-payment")
def receive_platform_payment(revenue_id: int):
    """Jab platform se paisa actually aa jaye"""
    db = SessionLocal()
    try:
        revenue = db.query(PlatformRevenue).filter(PlatformRevenue.id == revenue_id).first()
        if not revenue:
            raise HTTPException(status_code=404, detail="Revenue record not found")
        
        revenue.settlement_status = "received"
        revenue.received_date = datetime.utcnow()
        
        # Check for penalty (late payment)
        if revenue.expected_date and datetime.utcnow() > revenue.expected_date:
            days_late = (datetime.utcnow() - revenue.expected_date).days
            revenue.penalty = revenue.total_revenue * 0.02 * days_late  # 2% per day penalty
        
        # Update settlement
        s = db.query(Settlement).order_by(Settlement.id.desc()).first()
        if not s:
            s = Settlement(total_generated=0.0, total_received=0.0, settled=0.0, pending=0.0)
        
        s.settled += revenue.total_revenue - revenue.penalty
        s.pending = max(0, s.pending - revenue.total_revenue)
        
        db.commit()
        
        return {
            "status": "success", 
            "message": f"Payment received from {revenue.platform}: ₹{revenue.total_revenue}",
            "penalty": revenue.penalty,
            "net_received": revenue.total_revenue - revenue.penalty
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
        
        link_data = {
            "amount": amount_paise,
            "currency": "INR",
            "accept_partial": False,
            "description": req.description,
            "reference_id": f"nexus_{datetime.now().timestamp()}",
            "notify": {"sms": True, "email": True},
            "reminder_enable": True,
            "notes": {"source": "Nexus OS", "purpose": req.purpose}
        }
        
        if req.customer_email:
            link_data["customer"] = {"email": req.customer_email}
        if req.customer_contact:
            if "customer" not in link_data:
                link_data["customer"] = {}
            link_data["customer"]["contact"] = req.customer_contact
        
        payment_link = razorpay_client.payment_link.create(link_data)
        
        db = SessionLocal()
        try:
            payment = Payment(
                payment_link_id=payment_link["id"],
                payment_link_url=payment_link["short_url"],
                amount=req.amount,
                currency="INR",
                status="created",
                customer_email=req.customer_email,
                customer_contact=req.customer_contact,
                purpose=req.purpose
            )
            db.add(payment)
            db.commit()
        finally:
            db.close()
        
        return {
            "status": "success",
            "payment_link_id": payment_link["id"],
            "payment_link_url": payment_link["short_url"],
            "amount": req.amount
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# --- WEBHOOK ---
@app.post("/api/webhook/razorpay")
async def razorpay_webhook(request: Request):
    try:
        webhook_secret = RAZORPAY_WEBHOOK_SECRET
        if webhook_secret:
            signature = request.headers.get('X-Razorpay-Signature')
            body = await request.body()
            
            expected_signature = hmac.new(
                webhook_secret.encode(),
                body,
                hashlib.sha256
            ).hexdigest()
            
            if signature != expected_signature:
                raise HTTPException(status_code=400, detail="Invalid signature")
        
        payload = await request.json()
        event = payload.get("event")
        
        if event == "payment_link.paid":
            payment_link_data = payload["payload"]["payment_link"]["entity"]
            payment_link_id = payment_link_data["id"]
            amount = payment_link_data["amount"] / 100
            
            db = SessionLocal()
            try:
                payment = db.query(Payment).filter(Payment.payment_link_id == payment_link_id).first()
                if payment:
                    payment.status = "paid"
                    payment.paid_at = datetime.utcnow()
                    if "payments" in payment_link_data and payment_link_data["payments"]:
                        payment.razorpay_payment_id = payment_link_data["payments"][0].get("razorpay_payment_id")
                
                # Update settlement - Payment link se aaya paisa = Generated + Received + Settled
                s = db.query(Settlement).order_by(Settlement.id.desc()).first()
                if not s:
                    s = Settlement(total_generated=0.0, total_received=0.0, settled=0.0, pending=0.0)
                
                s.total_generated += amount
                s.total_received += amount
                s.settled += amount  # Direct bank account mein aayega
                
                db.commit()
                print(f"✅ PAYMENT RECEIVED: ₹{amount} added to Generated + Received + Settled")
                
            finally:
                db.close()
        
        return JSONResponse(content={"status": "ok"})
    except Exception as e:
        print(f"Webhook error: {e}")
        return JSONResponse(content={"status": "error"}, status_code=500)

@app.get("/api/payments")
def get_payments():
    db = SessionLocal()
    try:
        payments = db.query(Payment).order_by(Payment.id.desc()).limit(30).all()
        return [{
            "id": p.id,
            "link_id": p.payment_link_id,
            "link_url": p.payment_link_url,
            "amount": p.amount,
            "status": p.status,
            "purpose": p.purpose,
            "customer_email": p.customer_email,
            "created_at": p.created_at.strftime("%Y-%m-%d %H:%M"),
            "paid_at": p.paid_at.strftime("%Y-%m-%d %H:%M") if p.paid_at else None
        } for p in payments]
    finally:
        db.close()

# --- REINVESTMENT TRACKING ---
@app.post("/api/reinvest")
def reinvest(req: ReinvestReq):
    db = SessionLocal()
    try:
        db.add(Reinvestment(
            amount=req.amount,
            category=req.category,
            description=req.description,
            status="planned"
        ))
        db.commit()
        return {"status": "success", "message": f"Reinvestment planned: ₹{req.amount} for {req.category}"}
    finally:
        db.close()

@app.get("/api/reinvestments")
def get_reinvestments():
    db = SessionLocal()
    try:
        reinvestments = db.query(Reinvestment).order_by(Reinvestment.id.desc()).limit(20).all()
        return [{
            "id": r.id,
            "amount": r.amount,
            "category": r.category,
            "description": r.description,
            "status": r.status,
            "created_at": r.created_at.strftime("%Y-%m-%d")
        } for r in reinvestments]
    finally:
        db.close()
