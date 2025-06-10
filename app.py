
from flask import Flask, jsonify, request
from flask_cors import CORS
from supabase import create_client, Client
import os
from datetime import datetime
import logging
from main import process_chatbot_data, get_distinct_chatbot_ids, fetch_all_conversations, extract_leads

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = Flask(__name__)
CORS(app)  # Enable CORS for all routes

# Initialize Supabase client
SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")

if not SUPABASE_URL or not SUPABASE_KEY:
    raise ValueError("SUPABASE_URL and SUPABASE_KEY environment variables must be set")

supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY)

@app.route('/', methods=['GET'])
def health_check():
    """Health check endpoint"""
    return jsonify({
        "status": "success",
        "message": "Lead Collection Backend API is running",
        "timestamp": datetime.now().isoformat()
    })

@app.route('/api/chatbots', methods=['GET'])
def get_chatbots():
    """Get all distinct chatbot IDs"""
    try:
        chatbot_ids = get_distinct_chatbot_ids()
        return jsonify({
            "status": "success",
            "data": {
                "chatbot_ids": chatbot_ids,
                "total_count": len(chatbot_ids)
            },
            "timestamp": datetime.now().isoformat()
        })
    except Exception as e:
        logger.error(f"Error fetching chatbot IDs: {e}")
        return jsonify({
            "status": "error",
            "error": str(e),
            "timestamp": datetime.now().isoformat()
        }), 500

@app.route('/api/leads/collect', methods=['POST'])
def collect_leads():
    """Trigger lead collection process"""
    try:
        process_chatbot_data()
        return jsonify({
            "status": "success",
            "message": "Lead collection process completed successfully",
            "timestamp": datetime.now().isoformat()
        })
    except Exception as e:
        logger.error(f"Error in lead collection: {e}")
        return jsonify({
            "status": "error",
            "error": str(e),
            "timestamp": datetime.now().isoformat()
        }), 500

@app.route('/api/leads', methods=['GET'])
def get_leads():
    """Get collected leads with optional filters"""
    try:
        chatbot_id = request.args.get('chatbot_id')
        limit = request.args.get('limit', 100, type=int)
        offset = request.args.get('offset', 0, type=int)
        
        query = supabase.table('collected_leads').select('*')
        
        if chatbot_id:
            query = query.eq('chatbot_id', chatbot_id)
        
        query = query.range(offset, offset + limit - 1).order('created_at', desc=True)
        response = query.execute()
        
        return jsonify({
            "status": "success",
            "data": {
                "leads": response.data,
                "count": len(response.data)
            },
            "timestamp": datetime.now().isoformat()
        })
    except Exception as e:
        logger.error(f"Error fetching leads: {e}")
        return jsonify({
            "status": "error",
            "error": str(e),
            "timestamp": datetime.now().isoformat()
        }), 500

@app.route('/api/chatbot/<chatbot_id>/conversations', methods=['GET'])
def get_chatbot_conversations(chatbot_id):
    """Get conversations for a specific chatbot"""
    try:
        conversations = fetch_all_conversations(chatbot_id)
        return jsonify({
            "status": "success",
            "data": {
                "conversations": conversations,
                "total_count": len(conversations),
                "chatbot_id": chatbot_id
            },
            "timestamp": datetime.now().isoformat()
        })
    except Exception as e:
        logger.error(f"Error fetching conversations for chatbot {chatbot_id}: {e}")
        return jsonify({
            "status": "error",
            "error": str(e),
            "timestamp": datetime.now().isoformat()
        }), 500

@app.route('/api/chatbot/<chatbot_id>/leads/extract', methods=['POST'])
def extract_chatbot_leads(chatbot_id):
    """Extract leads for a specific chatbot"""
    try:
        conversations = fetch_all_conversations(chatbot_id)
        leads = extract_leads(conversations)
        
        return jsonify({
            "status": "success",
            "data": {
                "leads": leads,
                "chatbot_id": chatbot_id
            },
            "timestamp": datetime.now().isoformat()
        })
    except Exception as e:
        logger.error(f"Error extracting leads for chatbot {chatbot_id}: {e}")
        return jsonify({
            "status": "error",
            "error": str(e),
            "timestamp": datetime.now().isoformat()
        }), 500

@app.route('/api/job-status', methods=['GET'])
def get_job_status():
    """Get the latest job status from insights_schedule table"""
    try:
        response = supabase.table('insights_schedule').select('job_status, created_at').order('created_at', desc=True).limit(1).execute()
        
        if response.data:
            return jsonify({
                "status": "success",
                "data": response.data[0],
                "timestamp": datetime.now().isoformat()
            })
        else:
            return jsonify({
                "status": "success",
                "data": None,
                "message": "No job status found",
                "timestamp": datetime.now().isoformat()
            })
    except Exception as e:
        logger.error(f"Error fetching job status: {e}")
        return jsonify({
            "status": "error",
            "error": str(e),
            "timestamp": datetime.now().isoformat()
        }), 500

@app.errorhandler(404)
def not_found(error):
    return jsonify({
        "status": "error",
        "error": "Endpoint not found",
        "timestamp": datetime.now().isoformat()
    }), 404

@app.errorhandler(500)
def internal_error(error):
    return jsonify({
        "status": "error",
        "error": "Internal server error",
        "timestamp": datetime.now().isoformat()
    }), 500

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port, debug=True)
