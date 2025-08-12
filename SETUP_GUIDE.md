# Complete Setup Guide: Thunderbird + N8N + OpenWebUI + Ollama

## Overview
This integration creates a unified system where:
- **Thunderbird emails** are accessible via REST API
- **N8N** orchestrates workflows and automation
- **OpenWebUI** provides a chat interface to query emails
- **Ollama** processes emails with local LLMs

## Quick Start

### Option 1: Docker Compose (Recommended)
```bash
# Start all services
docker-compose up -d

# Check services are running
docker-compose ps

# View logs
docker-compose logs -f
```

Services will be available at:
- Thunderbird API: http://localhost:5000
- N8N: http://localhost:5678
- OpenWebUI: http://localhost:8080
- Ollama: http://localhost:11434

### Option 2: Manual Setup

#### 1. Start Ollama
```bash
# Install Ollama
curl -fsSL https://ollama.com/install.sh | sh

# Start Ollama service
ollama serve

# Pull a model
ollama pull llama3.2
```

#### 2. Start OpenWebUI
```bash
docker run -d \
  --name openwebui \
  -p 8080:8080 \
  -v openwebui_data:/app/backend/data \
  -e OLLAMA_BASE_URL=http://host.docker.internal:11434 \
  ghcr.io/open-webui/open-webui:main
```

#### 3. Start N8N
```bash
docker run -d \
  --name n8n \
  -p 5678:5678 \
  -v n8n_data:/home/node/.n8n \
  n8nio/n8n
```

#### 4. Start Thunderbird Processor
```bash
# Install dependencies
pip install flask flask-cors requests aiohttp

# Start the server
python3 thunderbird_unified_integration.py
```

## Configuration

### Thunderbird Processor Configuration
Edit the startup command or use environment variables:
```bash
python3 thunderbird_unified_integration.py \
  --profile /path/to/thunderbird/profile \
  --ollama-url http://localhost:11434 \
  --openwebui-url http://localhost:8080 \
  --n8n-webhook http://localhost:5678/webhook
```

## Integration Setup

### 1. N8N Workflow Setup

#### Import Example Workflow
1. Open N8N (http://localhost:5678)
2. Go to Workflows > Import
3. Import `n8n_workflow_example.json`

#### Create Custom Workflow
1. Add **Webhook** trigger node
2. Add **HTTP Request** node:
   - Method: POST
   - URL: `http://localhost:5000/api/process`
   - Body:
   ```json
   {
     "folder": "/path/to/INBOX",
     "instructions": {
       "ollama": {"model": "llama3.2"},
       "action": "summarize"
     }
   }
   ```
3. Add output nodes (Slack, Email, Database, etc.)

### 2. OpenWebUI Function Setup

#### Method A: Direct API Integration
1. Open OpenWebUI (http://localhost:8080)
2. Go to Settings > API
3. Add custom endpoint:
   - URL: `http://localhost:5000/api/openwebui/function`
   - Type: Function

#### Method B: Custom Function
1. Go to Settings > Functions
2. Create new function
3. Copy code from `openwebui_function_config.py`
4. Save and enable

#### Using in Chat
Once configured, you can use natural language:
- "List my email folders"
- "Show me emails from today"
- "Summarize emails in my inbox"
- "Find emails about the project deadline"
- "Extract action items from recent emails"

### 3. Ollama Model Configuration

#### Recommended Models
```bash
# For general use (fast, efficient)
ollama pull llama3.2

# For better comprehension
ollama pull mistral

# For code/technical emails
ollama pull codellama

# For multilingual emails
ollama pull aya
```

## Use Cases

### 1. Daily Email Digest (N8N)
```json
{
  "trigger": "0 9 * * *",
  "workflow": [
    {"action": "Get today's emails"},
    {"action": "Summarize with Ollama"},
    {"action": "Send to Slack"}
  ]
}
```

### 2. Smart Email Assistant (OpenWebUI)
Chat examples:
- "What emails need my urgent attention?"
- "Summarize emails from my boss"
- "Find all emails with attachments from last week"
- "Extract meeting times from my emails"

### 3. Automated Task Creation (N8N + Ollama)
1. Monitor inbox every 30 minutes
2. Extract action items with Ollama
3. Create tasks in Todoist/Notion
4. Mark emails as processed

### 4. Email Analytics Dashboard
```python
# Get email statistics
response = requests.post("http://localhost:5000/api/process", json={
    "folder": "/path/to/INBOX",
    "instructions": {
        "ollama": {
            "prompt": "Analyze email patterns and provide statistics"
        }
    }
})
```

## API Reference

### Core Endpoints

#### List Folders
```bash
curl http://localhost:5000/api/folders
```

#### Get Emails
```bash
curl -X POST http://localhost:5000/api/emails \
  -H "Content-Type: application/json" \
  -d '{
    "folder": "/path/to/INBOX",
    "limit": 20,
    "filter": {"from": "boss@company.com"}
  }'
```

#### Process with All Services
```bash
curl -X POST http://localhost:5000/api/process \
  -H "Content-Type: application/json" \
  -d '{
    "folder": "/path/to/INBOX",
    "instructions": {
      "ollama": {"model": "llama3.2", "prompt": "Summarize"},
      "openwebui": {"context": "Email analysis"},
      "n8n": {"workflow_id": "abc123"}
    }
  }'
```

#### Search Emails
```bash
curl -X POST http://localhost:5000/api/search \
  -H "Content-Type: application/json" \
  -d '{
    "query": "project deadline",
    "limit": 50
  }'
```

### N8N Webhook
```bash
curl -X POST http://localhost:5000/webhook/n8n \
  -H "Content-Type: application/json" \
  -d '{
    "action": "process",
    "folder": "/path/to/INBOX"
  }'
```

### OpenWebUI Function
```bash
curl -X POST http://localhost:5000/api/openwebui/function \
  -H "Content-Type: application/json" \
  -d '{
    "action": "analyze",
    "folder": "/path/to/INBOX",
    "analysis_type": "extract_actions"
  }'
```

## Advanced Features

### Real-time Email Monitoring (SSE)
```javascript
// JavaScript example
const eventSource = new EventSource('http://localhost:5000/api/stream/emails');

eventSource.onmessage = (event) => {
    const data = JSON.parse(event.data);
    console.log('New emails:', data.new_emails);
};
```

### Custom Analysis Prompts
```json
{
  "folder": "/path/to/INBOX",
  "instructions": {
    "ollama": {
      "model": "llama3.2",
      "prompt": "Identify all emails that mention budget or financial concerns. For each email, extract: 1) The specific concern, 2) Amount mentioned if any, 3) Deadline or urgency level"
    }
  }
}
```

### Batch Processing Multiple Accounts
```python
import requests

# Get all folders
folders = requests.get("http://localhost:5000/api/folders").json()

# Process each account's inbox
for folder in folders['folders']:
    if 'INBOX' in folder['folder']:
        response = requests.post("http://localhost:5000/api/process", json={
            "folder": folder['path'],
            "instructions": {"action": "summarize"}
        })
        print(f"Account {folder['account']}: {response.json()}")
```

## Security Best Practices

### 1. Authentication
Add to `thunderbird_unified_integration.py`:
```python
API_KEY = "your-secure-api-key"

@app.before_request
def check_api_key():
    if request.headers.get('X-API-Key') != API_KEY:
        return jsonify({'error': 'Unauthorized'}), 401
```

### 2. HTTPS with Nginx
```nginx
server {
    listen 443 ssl;
    ssl_certificate /etc/nginx/ssl/cert.pem;
    ssl_certificate_key /etc/nginx/ssl/key.pem;
    
    location / {
        proxy_pass http://localhost:5000;
        proxy_set_header Host $host;
    }
}
```

### 3. Rate Limiting
```python
from flask_limiter import Limiter

limiter = Limiter(
    app,
    key_func=lambda: request.headers.get('X-API-Key'),
    default_limits=["100 per hour"]
)
```

## Troubleshooting

### Common Issues

1. **Cannot connect to Ollama**
   ```bash
   # Check Ollama is running
   curl http://localhost:11434/api/tags
   ```

2. **OpenWebUI function not working**
   - Ensure CORS is enabled
   - Check browser console for errors
   - Verify API endpoint is accessible

3. **N8N webhook fails**
   - Check webhook URL in N8N matches server
   - Verify network connectivity between containers
   - Check N8N execution logs

4. **Email parsing errors**
   - Some emails may have encoding issues
   - Check file permissions on Thunderbird profile
   - Verify MBOX file format

### Debug Mode
```bash
# Run with debug logging
python3 thunderbird_unified_integration.py --debug
```

### Performance Tuning
- Limit email processing to 20-50 per batch
- Use smaller Ollama models for faster response
- Enable caching in the processor
- Use pagination for large folders

## Support & Updates

- Check logs: `docker-compose logs thunderbird-processor`
- Test endpoints: Use Postman or curl
- Monitor services: http://localhost:5000/health

## Next Steps

1. **Customize prompts** for your specific use cases
2. **Create N8N workflows** for your email patterns
3. **Train OpenWebUI** on your email style
4. **Set up monitoring** for automated processing
5. **Add integrations** with your other tools (Slack, Notion, etc.)