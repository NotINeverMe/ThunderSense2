# Standalone Setup - Connect to Existing Docker Services

Since you already have Ollama, OpenWebUI, and N8N running in Docker, you only need to run the Thunderbird processor locally to connect to them.

## Quick Start

### 1. Make the startup script executable
```bash
chmod +x start_thunderbird_processor.sh
```

### 2. Configure for your Docker services
Edit the script or set environment variables:
```bash
# Default ports for common Docker setups
export OLLAMA_URL="http://localhost:11434"        # Ollama default
export OPENWEBUI_URL="http://localhost:3000"      # OpenWebUI default is 3000 (not 8080)
export N8N_WEBHOOK_URL="http://localhost:5678/webhook"  # N8N default

# Run the processor
./start_thunderbird_processor.sh
```

## Finding Your Docker Service URLs

### Check your running containers:
```bash
# List all running containers with their ports
docker ps --format "table {{.Names}}\t{{.Ports}}"
```

### Common Docker service URLs:
- **Ollama**: Usually `http://localhost:11434`
- **OpenWebUI**: Usually `http://localhost:3000` or `http://localhost:8080`
- **N8N**: Usually `http://localhost:5678`

### If using Docker networks:
```bash
# Find container IP addresses
docker inspect <container_name> | grep IPAddress

# Or use container names if on same network
OLLAMA_URL="http://ollama:11434"
OPENWEBUI_URL="http://open-webui:3000"
```

## Integration Steps

### 1. OpenWebUI Integration

#### Option A: Add as External Tool
1. Open OpenWebUI (http://localhost:3000)
2. Go to **Settings → External Tools** (or **Settings → Functions**)
3. Add new tool:
   - Name: `Thunderbird Emails`
   - Endpoint: `http://host.docker.internal:5000/api/openwebui/function`
   - Type: `Function`

#### Option B: Use in Pipelines
If your OpenWebUI supports pipelines:
1. Go to **Settings → Pipelines**
2. Create new pipeline
3. Add HTTP Request step:
   ```json
   {
     "url": "http://host.docker.internal:5000/api/process",
     "method": "POST",
     "body": {
       "action": "analyze",
       "folder": "{{folder_path}}"
     }
   }
   ```

### 2. N8N Workflow Configuration

#### Create HTTP Request Nodes
In your N8N workflows, use HTTP Request nodes with:

**URL**: `http://host.docker.internal:5000/api/[endpoint]`
or
**URL**: `http://172.17.0.1:5000/api/[endpoint]` (Docker bridge IP)

#### Example N8N Workflow Node:
```json
{
  "name": "Get Thunderbird Emails",
  "type": "n8n-nodes-base.httpRequest",
  "parameters": {
    "method": "POST",
    "url": "http://host.docker.internal:5000/api/emails",
    "sendBody": true,
    "bodyParameters": {
      "folder": "/home/notme/snap/thunderbird/common/.thunderbird/svrsnmek.default/ImapMail/imap.gmail.com/INBOX",
      "limit": 10
    }
  }
}
```

### 3. Ollama Connection
The processor will automatically connect to your Ollama instance. Make sure you have models installed:
```bash
# Check available models
docker exec ollama ollama list

# Pull a model if needed
docker exec ollama ollama pull llama3.2
```

## Network Connectivity Issues?

### If Docker containers can't reach localhost:5000

#### Option 1: Run processor in host network mode
```bash
# Add to your existing docker-compose.yml
thunderbird-processor:
  image: python:3.11-slim
  network_mode: host
  volumes:
    - ./:/app
    - /home/notme/snap/thunderbird/common/.thunderbird:/thunderbird:ro
  command: |
    sh -c "pip install flask flask-cors requests aiohttp && 
           python /app/thunderbird_unified_integration.py --profile /thunderbird/svrsnmek.default"
```

#### Option 2: Use host.docker.internal
In your Docker containers, reference the processor as:
- `http://host.docker.internal:5000` (Docker Desktop)
- `http://172.17.0.1:5000` (Linux Docker - default bridge IP)

#### Option 3: Add processor to Docker network
```bash
# Find your Docker network
docker network ls

# Run processor in Docker network (without creating new containers)
docker run --rm -it \
  --network <your_network_name> \
  -v $(pwd):/app \
  -v /home/notme/snap/thunderbird/common/.thunderbird:/thunderbird:ro \
  -p 5000:5000 \
  python:3.11-slim \
  sh -c "cd /app && pip install flask flask-cors requests aiohttp && python thunderbird_unified_integration.py"
```

## Testing the Integration

### 1. Test Processor Health
```bash
curl http://localhost:5000/health
```

### 2. Test from OpenWebUI
In OpenWebUI chat:
- "List my email folders" (after configuring the function)
- "Show recent emails"
- "Summarize my inbox"

### 3. Test from N8N
Create a simple workflow:
1. Manual Trigger
2. HTTP Request to `http://host.docker.internal:5000/api/folders`
3. Debug node to see output

### 4. Test Ollama Processing
```bash
curl -X POST http://localhost:5000/api/process \
  -H "Content-Type: application/json" \
  -d '{
    "folder": "/home/notme/snap/thunderbird/common/.thunderbird/svrsnmek.default/ImapMail/imap.gmail.com/INBOX",
    "instructions": {
      "ollama": {
        "model": "llama3.2",
        "prompt": "Summarize these emails"
      }
    }
  }'
```

## Run as System Service (Optional)

### Create systemd service
```bash
sudo nano /etc/systemd/system/thunderbird-processor.service
```

```ini
[Unit]
Description=Thunderbird Email Processor
After=network.target docker.service
Wants=docker.service

[Service]
Type=simple
User=notme
WorkingDirectory=/home/notme/snap/thunderbird/common/.thunderbird/svrsnmek.default
Environment="OLLAMA_URL=http://localhost:11434"
Environment="OPENWEBUI_URL=http://localhost:3000"
Environment="N8N_WEBHOOK_URL=http://localhost:5678/webhook"
ExecStart=/usr/bin/python3 /home/notme/snap/thunderbird/common/.thunderbird/svrsnmek.default/thunderbird_unified_integration.py
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

### Enable and start
```bash
sudo systemctl daemon-reload
sudo systemctl enable thunderbird-processor
sudo systemctl start thunderbird-processor
sudo systemctl status thunderbird-processor
```

## Environment Variables

You can configure the processor using environment variables:

```bash
# Create .env file
cat > .env << EOF
OLLAMA_URL=http://localhost:11434
OPENWEBUI_URL=http://localhost:3000
N8N_WEBHOOK_URL=http://localhost:5678/webhook
PROCESSOR_PORT=5000
PROFILE_PATH=/home/notme/snap/thunderbird/common/.thunderbird/svrsnmek.default
EOF

# Source and run
source .env
./start_thunderbird_processor.sh
```

## Troubleshooting

### "Connection refused" errors
- Check Docker container ports: `docker ps`
- Try `host.docker.internal` instead of `localhost` from containers
- Check firewall: `sudo ufw status`

### "Cannot find Thunderbird profile"
- Verify path: `ls -la /home/notme/snap/thunderbird/common/.thunderbird/`
- Check permissions: `chmod -R +r /home/notme/snap/thunderbird/common/.thunderbird/`

### OpenWebUI can't call the processor
- Enable CORS is already in the code
- Check browser console for errors
- Try direct API call first: `curl http://localhost:5000/api/folders`

### N8N webhook not working
- Check N8N webhook URL format
- Test with curl first
- Check N8N execution logs

## Next Steps

1. **Configure OpenWebUI** to use the processor as a function
2. **Create N8N workflows** for email automation
3. **Test Ollama models** for best results with your emails
4. **Set up monitoring** with the health endpoint
5. **Add authentication** if exposing beyond localhost