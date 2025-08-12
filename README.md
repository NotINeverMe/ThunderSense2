# ThunderSense2 - Thunderbird Email Integration

A unified integration system that connects Thunderbird email with N8N, OpenWebUI, and Ollama for intelligent email processing and automation.

## Features

- 📧 **Email Processing**: Parse and analyze emails from multiple Thunderbird accounts
- 🤖 **AI Analysis**: Process emails with Ollama for summaries, action items, and insights
- 💬 **Chat Interface**: Query emails naturally through OpenWebUI
- 🔄 **Workflow Automation**: Create email workflows with N8N
- 🔍 **Smart Search**: Search across all email accounts and folders
- 📊 **Real-time Monitoring**: Stream email updates via Server-Sent Events

## Quick Start

### For Existing Docker Services

If you already have Ollama, OpenWebUI, and N8N running:

```bash
# Install dependencies
pip install flask flask-cors requests aiohttp

# Run the processor
./start_thunderbird_processor.sh
```

### Configuration

The processor connects to:
- **Ollama**: `http://localhost:11434`
- **OpenWebUI**: `http://localhost:3000`
- **N8N**: `http://localhost:5678`

Adjust if your services use different ports:
```bash
export OPENWEBUI_URL="http://localhost:8080"
./start_thunderbird_processor.sh
```

## Components

- **`thunderbird_unified_integration.py`** - Main API server
- **`start_thunderbird_processor.sh`** - Startup script for standalone mode
- **`openwebui_function_config.py`** - OpenWebUI function integration
- **`n8n_workflow_example.json`** - Example N8N workflow
- **`docker-compose.yml`** - Full stack deployment (optional)

## API Endpoints

- `GET /health` - Service health check
- `GET /api/folders` - List all email folders
- `POST /api/emails` - Get emails from folder
- `POST /api/process` - Process emails with LLM
- `POST /api/search` - Search across emails
- `GET /api/stream/emails` - Real-time email updates

## Use Cases

### OpenWebUI Chat Examples
- "Show me today's important emails"
- "Extract action items from my inbox"
- "Summarize emails from my boss"
- "Find emails about the project deadline"

### N8N Workflow Ideas
- Daily email digest at 9am
- Extract action items → Create tasks
- Monitor specific senders → Send alerts
- Categorize emails → Update CRM

## Documentation

- [Standalone Setup Guide](STANDALONE_SETUP.md) - Connect to existing services
- [Complete Setup Guide](SETUP_GUIDE.md) - Full deployment with Docker
- [N8N Integration](README_N8N_SETUP.md) - Detailed N8N workflows

## Requirements

- Python 3.8+
- Thunderbird with configured email accounts
- Running instances of:
  - Ollama
  - OpenWebUI
  - N8N

## Security Notes

- Runs locally by default
- Add authentication for production use
- Email data stays on your machine
- All processing happens locally with Ollama

## License

MIT

## Support

For issues or questions, please open an issue on GitHub.