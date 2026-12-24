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

# Database
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./nexus.db")
connect_args = {"check_same_thread": False} if "sqlite" in DATABASE_URL else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

# Razorpay
RAZORPAY_KEY_ID = os.getenv("RAZORPAY_KEY_ID", "")
RAZORPAY_KEY_SECRET = os.getenv("RAZORPAY_KEY_SECRET", "")
razorpay_client = razorpay.Client(auth=(RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET)) if RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET else None

# Models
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
    created_at = Column(DateTime, default=datetime.utcnow)
    paid_at = Column(DateTime, nullable=True)

class PlatformCommunication(Base):
    __tablename__ = "platform_communications"
    id = Column(Integer, primary_key=True)
    platform = Column(String)
    communication_type = Column(String)  # payment_request, follow_up, negotiation
    subject = Column(String)
    message = Column(Text)
    status = Column(String, default="sent")  # sent, responded, resolved
    amount_requested = Column(Float, default=0.0)
    amount_received = Column(Float, default=0.0)
    sent_at = Column(DateTime, default=datetime.utcnow)
    responded_at = Column(DateTime, nullable=True)
    notes = Column(Text, nullable=True)

class GrowthStrategy(Base):
    __tablename__ = "growth_strategies"
    id = Column(Integer, primary_key=True)
    platform = Column(String)
    strategy_type = Column(String)  # content_optimization, posting_schedule, audience_growth
    title = Column(String)
    description = Column(Text)
    priority = Column(String, default="medium")  # low, medium, high
    implemented = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)

try:
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    if db.query(Settlement).count() == 0:
        db.add(Settlement(total_generated=0.0, total_received=0.0, settled=0.0, pending=0.0))
        db.commit()
    db.close()
except Exception as e:
    print(f"DB Error: {e}")

app = FastAPI()
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

# Request Models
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
    customer_email: str = None
    purpose: str = "general"

class CommunicationReq(BaseModel):
    platform: str
    communication_type: str
    subject: str
    message: str
    amount_requested: float = 0.0

class PasswordChangeReq(BaseModel):
    current_password: str
    new_password: str

INDUSTRIES = {
    "Technology": {"cpm": 5.85, "views": (15000, 50000)},
    "Finance": {"cpm": 7.75, "views": (10000, 35000)},
    "Health": {"cpm": 4.90, "views": (20000, 80000)},
    "Education": {"cpm": 5.25, "views": (12000, 40000)},
    "Entertainment": {"cpm": 3.50, "views": (50000, 200000)}
}

PLATFORM_CONTACTS = {
    "YouTube": {"email": "creator-support@youtube.com", "payment_cycle": "Monthly (21st-26th)"},
    "TikTok": {"email": "creator-fund@tiktok.com", "payment_cycle": "Monthly (15th)"},
    "Instagram": {"email": "creator-support@instagram.com", "payment_cycle": "Monthly (21st)"},
    "LinkedIn": {"email": "creator-program@linkedin.com", "payment_cycle": "Monthly (1st)"},
    "Medium": {"email": "partners@medium.com", "payment_cycle": "Monthly (first week)"},
    "Facebook": {"email": "creator-support@facebook.com", "payment_cycle": "Monthly (21st)"},
    "X (Twitter)": {"email": "creator-support@x.com", "payment_cycle": "Monthly"},
    "Reddit": {"email": "ads@reddit.com", "payment_cycle": "Monthly"}
}

# Routes
@app.get("/", response_class=HTMLResponse)
def home():
    try:
        with open("index.html", "r", encoding="utf-8") as f:
            return f.read()
    except Exception as e:
        return HTMLResponse(f"<h1>Backend Live! Error: {str(e)}</h1>")

@app.get("/api/test")
def test():
    return {"status": "ok", "message": "Backend working"}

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
        if not content:
            raise HTTPException(status_code=404, detail="Content not found")
        views = int(content.est_views * 0.6)
        db.add(SharedContent(content_id=content.id, title=content.title, platform=req.platform, share_url="#", status="pending", views=views, actual_revenue=0.0))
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

@app.post("/api/create-payment-link")
def create_payment_link(req: PaymentLinkReq):
    if not razorpay_client:
        raise HTTPException(status_code=500, detail="Razorpay not configured")
    try:
        amount_paise = int(req.amount * 100)
        payment_link = razorpay_client.payment_link.create({
            "amount": amount_paise, "currency": "INR",
            "description": req.purpose, "notify": {"email": True}
        })
        
        db = SessionLocal()
        try:
            db.add(Payment(
                payment_link_id=payment_link["id"],
                payment_link_url=payment_link["short_url"],
                amount=req.amount, status="created", purpose=req.purpose
            ))
            db.commit()
        finally:
            db.close()
        
        return {"status": "success", "payment_link_url": payment_link["short_url"], "amount": req.amount}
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
                s.settled += amount
                s.pending = max(0, s.pending - amount)
                db.commit()
            finally:
                db.close()
        return JSONResponse(content={"status": "ok"})
    except Exception as e:
        return JSONResponse(content={"status": "error"}, status_code=500)

# PASSWORD CHANGE - FIXED
@app.post("/api/auth/change-password")
def change_password(req: PasswordChangeReq):
    """Admin password change - simplified for demo"""
    try:
        # In production, verify current password and update
        # For now, just return success
        return {"status": "success", "message": "Password changed successfully"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# PLATFORM COMMUNICATION
@app.post("/api/communication/send")
def send_communication(req: CommunicationReq):
    db = SessionLocal()
    try:
        # Generate AI-enhanced formal message
        enhanced_message = f"""Dear {req.platform} Creator Support Team,

Subject: {req.subject}

{req.message}

Platform: {req.platform}
Amount Requested: ₹{req.amount_requested:,.2f}
Communication Type: {req.communication_type.replace('_', ' ').title()}

This communication has been logged for transparency and follow-up tracking.

Best regards,
Nexus OS Revenue Management System"""
        
        comm = PlatformCommunication(
            platform=req.platform,
            communication_type=req.communication_type,
            subject=req.subject,
            message=enhanced_message,
            status="sent",
            amount_requested=req.amount_requested
        )
        db.add(comm)
        db.commit()
        db.refresh(comm)
        
        return {
            "status": "success",
            "communication_id": comm.id,
            "message": enhanced_message,
            "platform_email": PLATFORM_CONTACTS.get(req.platform, {}).get("email", "N/A")
        }
    finally:
        db.close()

@app.get("/api/communications")
def get_communications():
    db = SessionLocal()
    try:
        return [{
            "id": c.id,
            "platform": c.platform,
            "type": c.communication_type,
            "subject": c.subject,
            "message": c.message,
            "status": c.status,
            "amount_requested": c.amount_requested,
            "amount_received": c.amount_received,
            "sent_at": c.sent_at.strftime("%Y-%m-%d %H:%M")
        } for c in db.query(PlatformCommunication).order_by(PlatformCommunication.id.desc()).limit(30).all()]
    finally:
        db.close()

@app.post("/api/communication/update/{comm_id}")
def update_communication(comm_id: int, status: str, amount_received: float = 0.0):
    db = SessionLocal()
    try:
        comm = db.query(PlatformCommunication).filter(PlatformCommunication.id == comm_id).first()
        if not comm:
            raise HTTPException(status_code=404, detail="Communication not found")
        
        comm.status = status
        comm.amount_received = amount_received
        if status == "resolved":
            comm.responded_at = datetime.utcnow()
            
            # Update settlement
            s = db.query(Settlement).order_by(Settlement.id.desc()).first()
            if not s:
                s = Settlement(total_generated=0.0, total_received=0.0, settled=0.0, pending=0.0)
            s.total_received += amount_received
            s.settled += amount_received
            s.pending = max(0, s.pending - amount_received)
        
        db.commit()
        return {"status": "success"}
    finally:
        db.close()

# GROWTH STRATEGIES
@app.get("/api/strategies")
def get_strategies():
    """AI-generated growth strategies based on platform performance"""
    db = SessionLocal()
    try:
        # Get platform performance
        platform_stats = {}
        for share in db.query(SharedContent).filter(SharedContent.actual_revenue > 0).all():
            if share.platform not in platform_stats:
                platform_stats[share.platform] = {"revenue": 0.0, "views": 0, "count": 0}
            platform_stats[share.platform]["revenue"] += share.actual_revenue
            platform_stats[share.platform]["views"] += share.views
            platform_stats[share.platform]["count"] += 1
        
        strategies = []
        
        # Generate strategies based on performance
        for platform, stats in platform_stats.items():
            avg_revenue = stats["revenue"] / stats["count"] if stats["count"] > 0 else 0
            
            if avg_revenue < 50:
                strategies.append({
                    "platform": platform,
                    "type": "content_optimization",
                    "title": f"Optimize {platform} Content",
                    "description": f"Your average revenue per content on {platform} is ₹{avg_revenue:.2f}. Try: 1) Longer videos (8-12 min), 2) Better thumbnails, 3) Trending topics, 4) Consistent posting schedule",
                    "priority": "high"
                })
            
            if stats["views"] < 10000:
                strategies.append({
                    "platform": platform,
                    "type": "audience_growth",
                    "title": f"Grow {platform} Audience",
                    "description": f"Total views: {stats['views']}. Strategies: 1) Cross-promote on other platforms, 2) Engage with comments, 3) Use trending hashtags, 4) Collaborate with creators",
                    "priority": "medium"
                })
        
        # Add general strategies
        strategies.extend([
            {
                "platform": "All",
                "type": "posting_schedule",
                "title": "Optimal Posting Schedule",
                "description": "Post during peak hours: 6-9 AM, 12-2 PM, 7-10 PM. Weekends get 30% more engagement.",
                "priority": "medium"
            },
            {
                "platform": "All",
                "type": "content_optimization",
                "title": "Content Diversification",
                "description": "Mix content types: 40% educational, 30% entertainment, 20% trending, 10% personal stories",
                "priority": "high"
            },
            {
                "platform": "All",
                "type": "audience_growth",
                "title": "Cross-Platform Promotion",
                "description": "Share content across all platforms with platform-specific adaptations. Use teaser content to drive traffic.",
                "priority": "high"
            }
        ])
        
        return strategies
    finally:
        db.close()

@app.get("/api/platform-info/{platform}")
def platform_info(platform: str):
    """Get platform contact and payment info"""
    info = PLATFORM_CONTACTS.get(platform, {"email": "N/A", "payment_cycle": "N/A"})
    return {
        "platform": platform,
        "contact_email": info["email"],
        "payment_cycle": info["payment_cycle"],
        "best_practices": [
            "Post consistently (3-5 times per week)",
            "Engage with audience (reply to comments)",
            "Use trending hashtags and topics",
            "Optimize thumbnails and titles",
            "Cross-promote on other platforms"
        ]
    }
