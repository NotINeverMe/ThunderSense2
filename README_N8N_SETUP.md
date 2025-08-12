# Thunderbird Email Processor with N8N Integration

## Overview
This system provides a REST API server that exposes your Thunderbird emails to N8N workflows, allowing you to:
- List all email folders across multiple accounts
- Retrieve emails with filtering and pagination
- Process emails with Ollama or OpenWebUI
- Extract summaries, action items, sentiment analysis, and more
- Integrate email processing into complex automation workflows

## Components

### 1. `thunderbird_n8n_server.py`
REST API server that runs locally and provides endpoints for N8N to access your emails.

### 2. `n8n_workflow_example.json`
Example N8N workflow that demonstrates the integration.

## Installation

### Prerequisites
```bash
# Install Python dependencies
pip install flask flask-cors requests

# Make sure Ollama is running (if using Ollama)
ollama serve

# Or ensure OpenWebUI is accessible (if using OpenWebUI)
```

## Starting the Server

### Basic Usage
```bash
# Make the script executable
chmod +x thunderbird_n8n_server.py

# Start the server
python3 thunderbird_n8n_server.py

# Or with custom settings
python3 thunderbird_n8n_server.py --port 5000 --host 0.0.0.0
```

### Run as a Service (systemd)
Create `/etc/systemd/system/thunderbird-n8n.service`:
```ini
[Unit]
Description=Thunderbird N8N Email Processor
After=network.target

[Service]
Type=simple
User=notme
WorkingDirectory=/home/notme
ExecStart=/usr/bin/python3 /home/notme/snap/thunderbird/common/.thunderbird/svrsnmek.default/thunderbird_n8n_server.py
Restart=always

[Install]
WantedBy=multi-user.target
```

Then:
```bash
sudo systemctl enable thunderbird-n8n
sudo systemctl start thunderbird-n8n
```

## API Endpoints

### 1. List Email Folders
**GET** `/folders`
```json
Response:
{
  "success": true,
  "folders": [
    {
      "account": "imap.gmail.com",
      "folder": "INBOX",
      "path": "/full/path/to/mbox",
      "size": 1234567,
      "modified": "2025-08-11T..."
    }
  ],
  "count": 25
}
```

### 2. Get Emails
**POST** `/emails`
```json
Request:
{
  "folder": "/path/to/mbox",
  "limit": 10,
  "offset": 0,
  "filter": {
    "from": "boss@company.com",
    "subject": "urgent"
  }
}

Response:
{
  "success": true,
  "emails": [...],
  "total": 150,
  "returned": 10
}
```

### 3. Process with LLM
**POST** `/process`
```json
Request:
{
  "folder": "/path/to/INBOX",
  "limit": 20,
  "prompt": "Summarize these emails",
  "llm": {
    "provider": "ollama",
    "model": "llama3.2",
    "url": "http://localhost:11434"
  }
}
```

### 4. Analyze Emails
**POST** `/analyze`
```json
Request:
{
  "folder": "/path/to/INBOX",
  "analysis_type": "actions",  // options: summary, actions, sentiment, categorize, custom
  "llm": {
    "provider": "ollama",
    "model": "llama3.2"
  }
}
```

## N8N Integration

### Method 1: HTTP Request Node
1. Add HTTP Request node in N8N
2. Set Method: POST
3. Set URL: `http://localhost:5000/analyze`
4. Configure body with your parameters

### Method 2: Webhook Node
1. Create Webhook node in N8N
2. Set URL: `http://localhost:5000/webhook/n8n`
3. Send action in request body:
```json
{
  "action": "analyze",
  "folder": "/path/to/INBOX",
  "analysis_type": "actions"
}
```

### Method 3: Import Workflow
1. Open N8N
2. Go to Workflows > Import
3. Import `n8n_workflow_example.json`
4. Adjust the folder paths to match your system

## Example N8N Workflows

### Daily Email Summary
```
Trigger (Cron: 9am) 
  → List Folders 
  → Get Today's Emails 
  → Summarize with LLM 
  → Send to Slack/Discord
```

### Action Items Extractor
```
Trigger (Every 2 hours)
  → Get Unread Emails
  → Extract Action Items
  → Create Todoist/Notion Tasks
  → Mark Emails as Processed
```

### Email Categorizer
```
Email Webhook
  → Categorize Email
  → Route to Different Folders
  → Update CRM/Database
  → Send Notifications
```

## Advanced Usage

### Custom Analysis Prompts
```json
{
  "folder": "/path/to/INBOX",
  "analysis_type": "custom",
  "custom_prompt": "Identify all emails mentioning project deadlines and extract the dates",
  "llm": {
    "provider": "ollama",
    "model": "llama3.2"
  }
}
```

### Batch Processing Multiple Folders
Use N8N's Split in Batches node to process multiple folders:
1. Get all folders
2. Split in batches of 1
3. Process each folder
4. Merge results

### Integration with Other Services
Connect the email processor to:
- **Notion**: Create database entries for important emails
- **Todoist**: Create tasks from action items
- **Slack**: Send summaries to channels
- **Google Sheets**: Log email metrics
- **Airtable**: Track email conversations
- **ClickUp**: Create tasks and update projects

## Security Considerations

1. **Local Only**: By default, server binds to localhost only
2. **Authentication**: Add authentication if exposing externally:
```python
# Add to thunderbird_n8n_server.py
from functools import wraps

def require_api_key(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        api_key = request.headers.get('X-API-Key')
        if api_key != 'your-secret-key':
            return jsonify({'error': 'Invalid API key'}), 401
        return f(*args, **kwargs)
    return decorated_function

# Apply to routes:
@app.route('/emails', methods=['POST'])
@require_api_key
def get_emails():
    ...
```

3. **HTTPS**: Use nginx reverse proxy for HTTPS:
```nginx
server {
    listen 443 ssl;
    server_name your-domain.com;
    
    location /thunderbird-api/ {
        proxy_pass http://localhost:5000/;
        proxy_set_header Host $host;
    }
}
```

## Troubleshooting

### Server won't start
- Check if port 5000 is already in use: `lsof -i :5000`
- Verify Python dependencies are installed
- Check file permissions on Thunderbird profile

### Can't connect from N8N
- Ensure server is running: `curl http://localhost:5000/health`
- Check firewall settings if N8N is on different machine
- Verify N8N HTTP node timeout is sufficient (60s recommended)

### Ollama errors
- Ensure Ollama is running: `ollama list`
- Check model is downloaded: `ollama pull llama3.2`
- Verify Ollama URL in requests

### Email parsing issues
- Some emails might have encoding issues - the script handles these gracefully
- Large attachments are noted but not processed
- HTML emails are converted to text automatically

## Performance Tips

1. **Caching**: The server caches folder listings for 5 minutes
2. **Pagination**: Use limit/offset for large folders
3. **Filtering**: Apply filters to reduce data transfer
4. **Batch Size**: Process emails in batches of 10-20 for LLM
5. **Model Selection**: Smaller models (llama3.2) are faster than larger ones

## Support

For issues or questions:
1. Check the server logs for error messages
2. Test endpoints with curl or Postman first
3. Verify your Thunderbird profile path is correct
4. Ensure all email accounts are properly configured in Thunderbird