
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from supabase import create_client, Client
import os
from datetime import datetime
import logging
from main import process_chatbot_data, get_distinct_chatbot_ids, fetch_all_conversations, extract_leads, get_supabase_client
from typing import Optional
import uvicorn
from config import Config

# Configure logging based on environment
log_level = logging.DEBUG if Config.ENVIRONMENT == "development" else logging.INFO
logging.basicConfig(
    level=log_level,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="Lead Collection Backend API", 
    version="1.0.0",
    docs_url="/docs" if Config.ENVIRONMENT == "development" else None,
    redoc_url="/redoc" if Config.ENVIRONMENT == "development" else None
)

@app.on_event("startup")
async def startup_event():
    """Validate configuration on startup"""
    Config.validate()
    logger.info("Application started successfully")

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Use cached Supabase client
supabase = get_supabase_client()

@app.get("/")
async def health_check():
    """Health check endpoint"""
    return {
        "status": "success",
        "message": "Lead Collection Backend API is running",
        "environment": Config.ENVIRONMENT,
        "timestamp": datetime.now().isoformat()
    }

@app.get("/health")
async def detailed_health():
    """Detailed health check with dependencies"""
    try:
        # Test Supabase connection
        supabase = get_supabase_client()
        supabase.table('collected_leads').select('id').limit(1).execute()
        
        return {
            "status": "healthy",
            "services": {
                "api": "healthy",
                "supabase": "healthy"
            },
            "environment": Config.ENVIRONMENT,
            "timestamp": datetime.now().isoformat()
        }
    except Exception as e:
        logger.error(f"Health check failed: {e}")
        raise HTTPException(status_code=503, detail={
            "status": "unhealthy",
            "services": {
                "api": "healthy",
                "supabase": "unhealthy"
            },
            "error": str(e),
            "timestamp": datetime.now().isoformat()
        })

@app.get("/ready")
async def readiness_check():
    """Readiness check for load balancers"""
    return {"status": "ready", "timestamp": datetime.now().isoformat()}

@app.get("/api/chatbots")
async def get_chatbots():
    """Get all distinct chatbot IDs"""
    try:
        chatbot_ids = get_distinct_chatbot_ids()
        return {
            "status": "success",
            "data": {
                "chatbot_ids": chatbot_ids,
                "total_count": len(chatbot_ids)
            },
            "timestamp": datetime.now().isoformat()
        }
    except Exception as e:
        logger.error(f"Error fetching chatbot IDs: {e}")
        raise HTTPException(status_code=500, detail={
            "status": "error",
            "error": str(e),
            "timestamp": datetime.now().isoformat()
        })

@app.post("/api/leads/collect")
async def collect_leads():
    """Trigger lead collection process"""
    try:
        process_chatbot_data()
        return {
            "status": "success",
            "message": "Lead collection process completed successfully",
            "timestamp": datetime.now().isoformat()
        }
    except Exception as e:
        logger.error(f"Error in lead collection: {e}")
        raise HTTPException(status_code=500, detail={
            "status": "error",
            "error": str(e),
            "timestamp": datetime.now().isoformat()
        })

@app.get("/api/leads")
async def get_leads(
    chatbot_id: Optional[str] = Query(None),
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0)
):
    """Get collected leads with optional filters"""
    try:
        query = supabase.table('collected_leads').select('*')
        
        if chatbot_id:
            query = query.eq('chatbot_id', chatbot_id)
        
        query = query.range(offset, offset + limit - 1).order('created_at', desc=True)
        response = query.execute()
        
        return {
            "status": "success",
            "data": {
                "leads": response.data,
                "count": len(response.data)
            },
            "timestamp": datetime.now().isoformat()
        }
    except Exception as e:
        logger.error(f"Error fetching leads: {e}")
        raise HTTPException(status_code=500, detail={
            "status": "error",
            "error": str(e),
            "timestamp": datetime.now().isoformat()
        })

@app.get("/api/chatbot/{chatbot_id}/conversations")
async def get_chatbot_conversations(chatbot_id: str):
    """Get conversations for a specific chatbot"""
    try:
        conversations = fetch_all_conversations(chatbot_id)
        return {
            "status": "success",
            "data": {
                "conversations": conversations,
                "total_count": len(conversations),
                "chatbot_id": chatbot_id
            },
            "timestamp": datetime.now().isoformat()
        }
    except Exception as e:
        logger.error(f"Error fetching conversations for chatbot {chatbot_id}: {e}")
        raise HTTPException(status_code=500, detail={
            "status": "error",
            "error": str(e),
            "timestamp": datetime.now().isoformat()
        })

@app.post("/api/chatbot/{chatbot_id}/leads/extract")
async def extract_chatbot_leads(chatbot_id: str):
    """Extract leads for a specific chatbot"""
    try:
        conversations = fetch_all_conversations(chatbot_id)
        leads = extract_leads(conversations)
        
        return {
            "status": "success",
            "data": {
                "leads": leads,
                "chatbot_id": chatbot_id
            },
            "timestamp": datetime.now().isoformat()
        }
    except Exception as e:
        logger.error(f"Error extracting leads for chatbot {chatbot_id}: {e}")
        raise HTTPException(status_code=500, detail={
            "status": "error",
            "error": str(e),
            "timestamp": datetime.now().isoformat()
        })

@app.get("/api/job-status")
async def get_job_status():
    """Get the latest job status from insights_schedule table"""
    try:
        response = supabase.table('insights_schedule').select('job_status, created_at').order('created_at', desc=True).limit(1).execute()
        
        if response.data:
            return {
                "status": "success",
                "data": response.data[0],
                "timestamp": datetime.now().isoformat()
            }
        else:
            return {
                "status": "success",
                "data": None,
                "message": "No job status found",
                "timestamp": datetime.now().isoformat()
            }
    except Exception as e:
        logger.error(f"Error fetching job status: {e}")
        raise HTTPException(status_code=500, detail={
            "status": "error",
            "error": str(e),
            "timestamp": datetime.now().isoformat()
        })

@app.post("/api/test-leads")
async def test_lead_system():
    """Run comprehensive lead testing across all difficulty levels"""
    try:
        from test_leads import LeadTester
        
        tester = LeadTester()
        tester.run_comprehensive_test()
        
        # Calculate summary statistics
        total_passed = sum(tester.test_results[level]["passed"] for level in ["easy", "medium", "advanced"])
        total_failed = sum(tester.test_results[level]["failed"] for level in ["easy", "medium", "advanced"])
        total_tests = total_passed + total_failed
        success_rate = (total_passed / total_tests * 100) if total_tests > 0 else 0
        
        return {
            "status": "success",
            "message": "Lead testing completed successfully",
            "data": {
                "summary": {
                    "total_tests": total_tests,
                    "passed": total_passed,
                    "failed": total_failed,
                    "success_rate": round(success_rate, 2)
                },
                "detailed_results": tester.test_results
            },
            "timestamp": datetime.now().isoformat()
        }
    except Exception as e:
        logger.error(f"Error in lead testing: {e}")
        raise HTTPException(status_code=500, detail={
            "status": "error",
            "error": str(e),
            "timestamp": datetime.now().isoformat()
        })

if __name__ == '__main__':
    import os
    port = int(os.environ.get("PORT", Config.PORT))
    uvicorn.run(
        app, 
        host="0.0.0.0", 
        port=port,
        reload=Config.ENVIRONMENT == "development"
    )
