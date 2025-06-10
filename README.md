
# Lead Collection Backend API

A Flask-based backend API for collecting and managing chatbot leads from Supabase.

## Setup

### Environment Variables
Create a `.env` file with the following variables:
```
SUPABASE_URL=your_supabase_project_url
SUPABASE_KEY=your_supabase_anon_key
```

### Installation
Dependencies are automatically installed when you run the project.

## API Endpoints

### Health Check
- **GET** `/` - Health check endpoint

### Chatbots
- **GET** `/api/chatbots` - Get all distinct chatbot IDs

### Leads
- **GET** `/api/leads` - Get collected leads (with optional filters: chatbot_id, limit, offset)
- **POST** `/api/leads/collect` - Trigger lead collection process

### Chatbot Specific
- **GET** `/api/chatbot/<chatbot_id>/conversations` - Get conversations for a specific chatbot
- **POST** `/api/chatbot/<chatbot_id>/leads/extract` - Extract leads for a specific chatbot

### Job Status
- **GET** `/api/job-status` - Get the latest job status

## Running the Application

### Development
Click the "Start Server" button or run:
```bash
python app.py
```

### Lead Collection Only
Use the "Collect Leads" workflow or run:
```bash
python main.py
```

### Production Deployment
The app is configured to deploy with Gunicorn on Replit.

## Response Format
All API responses follow this format:
```json
{
  "status": "success|error",
  "data": {},
  "message": "optional message",
  "error": "error details if status is error",
  "timestamp": "ISO datetime"
}
```
