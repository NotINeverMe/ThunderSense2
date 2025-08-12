#!/bin/bash

# Thunderbird Email Processor - Standalone Startup Script
# Connects to your existing Ollama, OpenWebUI, and N8N Docker containers

# Configuration - Adjust these to match your Docker setup
OLLAMA_URL="${OLLAMA_URL:-http://localhost:11434}"
OPENWEBUI_URL="${OPENWEBUI_URL:-http://localhost:3000}"  # Default OpenWebUI port is 3000
N8N_WEBHOOK_URL="${N8N_WEBHOOK_URL:-http://localhost:5678/webhook}"
PROCESSOR_PORT="${PROCESSOR_PORT:-5000}"
PROFILE_PATH="${PROFILE_PATH:-/home/notme/snap/thunderbird/common/.thunderbird/svrsnmek.default}"

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

echo -e "${GREEN}Thunderbird Email Processor Startup${NC}"
echo "======================================="

# Check Python installation
if ! command -v python3 &> /dev/null; then
    echo -e "${RED}Error: Python 3 is not installed${NC}"
    exit 1
fi

# Install dependencies if needed
echo -e "${YELLOW}Checking Python dependencies...${NC}"
pip3 install --quiet --user flask flask-cors requests aiohttp 2>/dev/null || {
    echo -e "${YELLOW}Installing dependencies...${NC}"
    pip3 install flask flask-cors requests aiohttp
}

# Test connection to existing services
echo -e "\n${YELLOW}Testing connections to existing services...${NC}"

# Test Ollama
echo -n "Ollama ($OLLAMA_URL): "
if curl -s -f -o /dev/null "$OLLAMA_URL/api/tags"; then
    echo -e "${GREEN}✓ Connected${NC}"
else
    echo -e "${RED}✗ Not reachable${NC}"
    echo "  Make sure Ollama container is running and accessible"
fi

# Test OpenWebUI
echo -n "OpenWebUI ($OPENWEBUI_URL): "
if curl -s -f -o /dev/null "$OPENWEBUI_URL"; then
    echo -e "${GREEN}✓ Connected${NC}"
else
    echo -e "${RED}✗ Not reachable${NC}"
    echo "  Make sure OpenWebUI container is running and accessible"
fi

# Test N8N
echo -n "N8N (${N8N_WEBHOOK_URL%/webhook}): "
if curl -s -f -o /dev/null "${N8N_WEBHOOK_URL%/webhook}"; then
    echo -e "${GREEN}✓ Connected${NC}"
else
    echo -e "${RED}✗ Not reachable${NC}"
    echo "  Make sure N8N container is running and accessible"
fi

# Check if Thunderbird profile exists
echo -n "Thunderbird Profile: "
if [ -d "$PROFILE_PATH" ]; then
    echo -e "${GREEN}✓ Found${NC}"
else
    echo -e "${RED}✗ Not found at $PROFILE_PATH${NC}"
    exit 1
fi

echo -e "\n${GREEN}Starting Thunderbird Email Processor...${NC}"
echo "======================================="
echo "Server will run on: http://localhost:$PROCESSOR_PORT"
echo "Profile: $PROFILE_PATH"
echo ""
echo "API Endpoints:"
echo "  - GET  http://localhost:$PROCESSOR_PORT/health"
echo "  - GET  http://localhost:$PROCESSOR_PORT/api/folders"
echo "  - POST http://localhost:$PROCESSOR_PORT/api/emails"
echo "  - POST http://localhost:$PROCESSOR_PORT/api/process"
echo "  - POST http://localhost:$PROCESSOR_PORT/api/search"
echo ""
echo "Press Ctrl+C to stop the server"
echo "======================================="

# Start the processor
python3 thunderbird_unified_integration.py \
    --profile "$PROFILE_PATH" \
    --port "$PROCESSOR_PORT" \
    --ollama-url "$OLLAMA_URL" \
    --openwebui-url "$OPENWEBUI_URL" \
    --n8n-webhook "$N8N_WEBHOOK_URL"