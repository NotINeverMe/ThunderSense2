#!/usr/bin/env python3
"""
Thunderbird Email Unified Integration
Works with N8N, OpenWebUI, and Ollama simultaneously
"""

import os
import mailbox
import json
import requests
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Optional, Any
import re
from html.parser import HTMLParser
from flask import Flask, request, jsonify, Response
from flask_cors import CORS
import threading
import hashlib
import time
import asyncio
import aiohttp
from functools import wraps


class HTMLTextExtractor(HTMLParser):
    """Extract text from HTML emails"""
    def __init__(self):
        super().__init__()
        self.text = []
        self.hide_output = False

    def handle_starttag(self, tag, attrs):
        if tag in ['script', 'style']:
            self.hide_output = True

    def handle_endtag(self, tag):
        if tag in ['script', 'style']:
            self.hide_output = False

    def handle_data(self, data):
        if not self.hide_output:
            self.text.append(data)

    def get_text(self):
        return ' '.join(self.text)


class UnifiedEmailProcessor:
    def __init__(self, profile_path: str, config: Dict = None):
        """Initialize the unified processor"""
        self.profile_path = Path(profile_path)
        self.imap_path = self.profile_path / "ImapMail"
        self.local_path = self.profile_path / "Mail" / "Local Folders"
        self._cache = {}
        self._cache_timeout = 300
        
        # Service URLs
        self.config = config or {}
        self.ollama_url = self.config.get('ollama_url', 'http://localhost:11434')
        self.openwebui_url = self.config.get('openwebui_url', 'http://localhost:8080')
        self.n8n_webhook_url = self.config.get('n8n_webhook_url', None)
        
    def find_mbox_files(self) -> List[Dict]:
        """Find all MBOX files"""
        cache_key = "mbox_files"
        
        if cache_key in self._cache:
            cached_data, timestamp = self._cache[cache_key]
            if time.time() - timestamp < self._cache_timeout:
                return cached_data
        
        mbox_files = []
        
        if self.imap_path.exists():
            for account_dir in self.imap_path.iterdir():
                if account_dir.is_dir():
                    account_name = account_dir.name
                    for root, dirs, files in os.walk(account_dir):
                        for file in files:
                            if not file.endswith('.msf') and not file.endswith('.dat'):
                                file_path = Path(root) / file
                                if self._is_mbox_file(file_path):
                                    relative_path = file_path.relative_to(self.profile_path)
                                    mbox_files.append({
                                        'account': account_name,
                                        'folder': file,
                                        'path': str(file_path),
                                        'relative_path': str(relative_path),
                                        'size': file_path.stat().st_size,
                                        'modified': datetime.fromtimestamp(
                                            file_path.stat().st_mtime
                                        ).isoformat()
                                    })
        
        self._cache[cache_key] = (mbox_files, time.time())
        return mbox_files
    
    def _is_mbox_file(self, file_path: Path) -> bool:
        """Check if file is MBOX"""
        try:
            with open(file_path, 'rb') as f:
                first_line = f.readline()
                return first_line.startswith(b'From ')
        except:
            return False
    
    def parse_email(self, msg) -> Dict:
        """Parse email into structured format"""
        body_parts = []
        attachments = []
        
        if msg.is_multipart():
            for part in msg.walk():
                content_type = part.get_content_type()
                filename = part.get_filename()
                
                if filename:
                    attachments.append({
                        'filename': filename,
                        'content_type': content_type,
                        'size': len(part.get_payload())
                    })
                elif content_type == 'text/plain':
                    try:
                        body_parts.append(part.get_payload(decode=True).decode('utf-8', errors='ignore'))
                    except:
                        pass
                elif content_type == 'text/html':
                    try:
                        html_content = part.get_payload(decode=True).decode('utf-8', errors='ignore')
                        parser = HTMLTextExtractor()
                        parser.feed(html_content)
                        body_parts.append(parser.get_text())
                    except:
                        pass
        else:
            try:
                body_parts.append(msg.get_payload(decode=True).decode('utf-8', errors='ignore'))
            except:
                body_parts.append(str(msg.get_payload()))
        
        email_id = hashlib.md5(
            f"{msg.get('Message-ID', '')}{msg.get('Date', '')}".encode()
        ).hexdigest()
        
        return {
            'id': email_id,
            'from': msg.get('From', ''),
            'to': msg.get('To', ''),
            'cc': msg.get('Cc', ''),
            'subject': msg.get('Subject', ''),
            'date': msg.get('Date', ''),
            'message_id': msg.get('Message-ID', ''),
            'body': '\n'.join(body_parts),
            'body_preview': ' '.join(body_parts)[:200] + '...' if body_parts else '',
            'has_attachments': len(attachments) > 0,
            'attachments': attachments
        }
    
    def read_emails(self, folder_path: str, limit: int = 50, 
                   offset: int = 0, filter_criteria: Dict = None) -> Dict:
        """Read emails from folder"""
        result = {
            'success': True,
            'folder': folder_path,
            'emails': [],
            'total': 0,
            'returned': 0
        }
        
        try:
            mbox = mailbox.mbox(folder_path)
            all_emails = []
            
            for i, msg in enumerate(mbox):
                if i >= 1000:  # Max parse limit
                    break
                    
                email_data = self.parse_email(msg)
                
                if filter_criteria:
                    if not self._match_filter(email_data, filter_criteria):
                        continue
                
                all_emails.append(email_data)
            
            result['total'] = len(all_emails)
            
            # Pagination
            start = offset
            end = offset + limit if limit else len(all_emails)
            result['emails'] = all_emails[start:end]
            result['returned'] = len(result['emails'])
            
        except Exception as e:
            result['success'] = False
            result['error'] = str(e)
        
        return result
    
    def _match_filter(self, email: Dict, criteria: Dict) -> bool:
        """Filter matching"""
        for key, value in criteria.items():
            if key in email:
                email_value = str(email[key]).lower()
                search_value = str(value).lower()
                if search_value not in email_value:
                    return False
        return True
    
    async def process_with_ollama_async(self, prompt: str, model: str = "llama3.2") -> Dict:
        """Async Ollama processing"""
        url = f"{self.ollama_url}/api/generate"
        
        payload = {
            "model": model,
            "prompt": prompt,
            "stream": False
        }
        
        async with aiohttp.ClientSession() as session:
            try:
                async with session.post(url, json=payload, timeout=60) as response:
                    if response.status == 200:
                        data = await response.json()
                        return {
                            'success': True,
                            'response': data.get('response', ''),
                            'model': model
                        }
                    else:
                        return {
                            'success': False,
                            'error': f"Ollama returned {response.status}"
                        }
            except Exception as e:
                return {
                    'success': False,
                    'error': str(e)
                }
    
    def process_with_ollama(self, prompt: str, model: str = "llama3.2") -> Dict:
        """Sync wrapper for Ollama"""
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        return loop.run_until_complete(self.process_with_ollama_async(prompt, model))
    
    def send_to_openwebui(self, emails: List[Dict], context: str = "") -> Dict:
        """Send emails to OpenWebUI for processing"""
        # Format emails for OpenWebUI
        formatted_emails = []
        for email in emails:
            formatted_emails.append({
                "role": "user",
                "content": f"Email from {email['from']} - Subject: {email['subject']}\n{email['body'][:500]}"
            })
        
        # Create a session/conversation in OpenWebUI
        url = f"{self.openwebui_url}/api/chat"
        
        payload = {
            "model": "default",
            "messages": [
                {
                    "role": "system",
                    "content": f"You are analyzing emails from Thunderbird. {context}"
                },
                *formatted_emails
            ]
        }
        
        try:
            response = requests.post(url, json=payload, timeout=60)
            if response.status_code == 200:
                return {
                    'success': True,
                    'openwebui_response': response.json()
                }
            else:
                return {
                    'success': False,
                    'error': f"OpenWebUI returned {response.status_code}"
                }
        except Exception as e:
            return {
                'success': False,
                'error': str(e)
            }
    
    def trigger_n8n_workflow(self, workflow_id: str, data: Dict) -> Dict:
        """Trigger N8N workflow with email data"""
        if not self.n8n_webhook_url:
            return {
                'success': False,
                'error': 'N8N webhook URL not configured'
            }
        
        url = f"{self.n8n_webhook_url}/{workflow_id}"
        
        try:
            response = requests.post(url, json=data, timeout=30)
            if response.status_code == 200:
                return {
                    'success': True,
                    'n8n_response': response.json() if response.text else {}
                }
            else:
                return {
                    'success': False,
                    'error': f"N8N returned {response.status_code}"
                }
        except Exception as e:
            return {
                'success': False,
                'error': str(e)
            }
    
    def unified_process(self, emails: List[Dict], instructions: Dict) -> Dict:
        """
        Process emails through all configured services
        
        instructions: {
            "ollama": {"model": "llama3.2", "prompt": "..."},
            "openwebui": {"context": "..."},
            "n8n": {"workflow_id": "..."},
            "action": "summarize|extract_actions|sentiment|custom"
        }
        """
        results = {
            'email_count': len(emails),
            'processed_at': datetime.now().isoformat(),
            'services_used': []
        }
        
        # Prepare email text
        email_text = "\n\n---EMAIL---\n\n".join([
            f"From: {e['from']}\nSubject: {e['subject']}\nDate: {e['date']}\n\n{e['body'][:1000]}"
            for e in emails
        ])
        
        # Process with Ollama if requested
        if instructions.get('ollama'):
            ollama_config = instructions['ollama']
            prompt = ollama_config.get('prompt', self._get_default_prompt(instructions.get('action')))
            full_prompt = f"{prompt}\n\nEmails to analyze:\n{email_text}"
            
            ollama_result = self.process_with_ollama(
                full_prompt,
                ollama_config.get('model', 'llama3.2')
            )
            results['ollama'] = ollama_result
            results['services_used'].append('ollama')
        
        # Process with OpenWebUI if requested
        if instructions.get('openwebui'):
            openwebui_config = instructions['openwebui']
            openwebui_result = self.send_to_openwebui(
                emails,
                openwebui_config.get('context', '')
            )
            results['openwebui'] = openwebui_result
            results['services_used'].append('openwebui')
        
        # Trigger N8N workflow if requested
        if instructions.get('n8n'):
            n8n_config = instructions['n8n']
            n8n_data = {
                'emails': emails,
                'analysis': results.get('ollama', {}).get('response', ''),
                'timestamp': results['processed_at']
            }
            n8n_result = self.trigger_n8n_workflow(
                n8n_config.get('workflow_id'),
                n8n_data
            )
            results['n8n'] = n8n_result
            results['services_used'].append('n8n')
        
        return results
    
    def _get_default_prompt(self, action: str) -> str:
        """Get default prompt for action type"""
        prompts = {
            'summarize': "Summarize these emails concisely, highlighting key points and themes.",
            'extract_actions': "Extract all action items, tasks, and to-dos from these emails. Include who is responsible and any deadlines.",
            'sentiment': "Analyze the sentiment and emotional tone of these emails. Identify any concerns or urgent matters.",
            'categorize': "Categorize these emails by type, priority, and topic.",
            'custom': "Analyze these emails."
        }
        return prompts.get(action, prompts['custom'])


# Flask Application
app = Flask(__name__)
CORS(app)

# Global processor
processor = None


# OpenWebUI Function/Tool Definition
OPENWEBUI_FUNCTION = {
    "name": "thunderbird_email_processor",
    "description": "Process and analyze Thunderbird emails",
    "parameters": {
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "enum": ["list_folders", "read_emails", "analyze", "search"],
                "description": "Action to perform"
            },
            "folder": {
                "type": "string",
                "description": "Email folder path"
            },
            "limit": {
                "type": "integer",
                "description": "Number of emails to process",
                "default": 10
            },
            "query": {
                "type": "string",
                "description": "Search query for emails"
            },
            "analysis_type": {
                "type": "string",
                "enum": ["summarize", "extract_actions", "sentiment", "categorize"],
                "description": "Type of analysis to perform"
            }
        },
        "required": ["action"]
    }
}


@app.route('/health', methods=['GET'])
def health_check():
    """Health check for all services"""
    health_status = {
        'service': 'Thunderbird Unified Integration',
        'timestamp': datetime.now().isoformat(),
        'services': {}
    }
    
    # Check Ollama
    try:
        resp = requests.get(f"{processor.ollama_url}/api/tags", timeout=2)
        health_status['services']['ollama'] = {
            'status': 'healthy' if resp.status_code == 200 else 'unhealthy',
            'url': processor.ollama_url
        }
    except:
        health_status['services']['ollama'] = {'status': 'offline'}
    
    # Check OpenWebUI
    try:
        resp = requests.get(processor.openwebui_url, timeout=2)
        health_status['services']['openwebui'] = {
            'status': 'healthy' if resp.status_code < 500 else 'unhealthy',
            'url': processor.openwebui_url
        }
    except:
        health_status['services']['openwebui'] = {'status': 'offline'}
    
    return jsonify(health_status)


@app.route('/api/folders', methods=['GET'])
def list_folders():
    """List all email folders"""
    folders = processor.find_mbox_files()
    return jsonify({
        'success': True,
        'folders': folders,
        'count': len(folders)
    })


@app.route('/api/emails', methods=['POST'])
def get_emails():
    """Get emails with filtering"""
    data = request.json or {}
    
    folder = data.get('folder')
    if not folder:
        return jsonify({'success': False, 'error': 'No folder specified'}), 400
    
    result = processor.read_emails(
        folder,
        data.get('limit', 50),
        data.get('offset', 0),
        data.get('filter', {})
    )
    return jsonify(result)


@app.route('/api/process', methods=['POST'])
def unified_process():
    """
    Unified processing endpoint for all services
    
    Request:
    {
        "folder": "/path/to/folder",
        "emails": [...],  // or provide folder
        "instructions": {
            "ollama": {"model": "llama3.2", "prompt": "..."},
            "openwebui": {"context": "..."},
            "n8n": {"workflow_id": "..."},
            "action": "summarize"
        }
    }
    """
    data = request.json or {}
    
    # Get emails
    emails = data.get('emails', [])
    
    if not emails and data.get('folder'):
        email_result = processor.read_emails(
            data['folder'],
            data.get('limit', 20)
        )
        if email_result['success']:
            emails = email_result['emails']
        else:
            return jsonify(email_result), 500
    
    if not emails:
        return jsonify({'success': False, 'error': 'No emails to process'}), 400
    
    # Process through services
    instructions = data.get('instructions', {'action': 'summarize'})
    result = processor.unified_process(emails, instructions)
    
    return jsonify(result)


@app.route('/api/search', methods=['POST'])
def search_emails():
    """
    Search emails across all folders
    
    Request:
    {
        "query": "search terms",
        "folders": ["folder1", "folder2"],  // optional
        "limit": 20
    }
    """
    data = request.json or {}
    query = data.get('query', '').lower()
    
    if not query:
        return jsonify({'success': False, 'error': 'No search query'}), 400
    
    # Get folders to search
    folders = data.get('folders')
    if not folders:
        all_folders = processor.find_mbox_files()
        folders = [f['path'] for f in all_folders]
    
    # Search emails
    results = []
    for folder_path in folders[:10]:  # Limit folders searched
        folder_emails = processor.read_emails(folder_path, limit=100)
        if folder_emails['success']:
            for email in folder_emails['emails']:
                # Search in subject, from, and body
                searchable = f"{email['subject']} {email['from']} {email['body']}".lower()
                if query in searchable:
                    results.append({
                        **email,
                        'folder': folder_path
                    })
    
    return jsonify({
        'success': True,
        'results': results[:data.get('limit', 50)],
        'total': len(results)
    })


# OpenWebUI Function Endpoint
@app.route('/api/openwebui/function', methods=['POST'])
def openwebui_function():
    """
    OpenWebUI function/tool endpoint
    This endpoint is called when OpenWebUI uses this as a function/tool
    """
    data = request.json or {}
    action = data.get('action')
    
    if action == 'list_folders':
        return list_folders()
    
    elif action == 'read_emails':
        folder = data.get('folder')
        if not folder:
            return jsonify({'error': 'Folder required'}), 400
        
        result = processor.read_emails(
            folder,
            data.get('limit', 10)
        )
        return jsonify(result)
    
    elif action == 'analyze':
        folder = data.get('folder')
        analysis_type = data.get('analysis_type', 'summarize')
        
        # Get emails
        emails_result = processor.read_emails(folder, limit=20)
        if not emails_result['success']:
            return jsonify(emails_result), 500
        
        # Process with Ollama
        prompt = processor._get_default_prompt(analysis_type)
        email_text = "\n\n".join([
            f"Subject: {e['subject']}\n{e['body'][:500]}"
            for e in emails_result['emails']
        ])
        
        result = processor.process_with_ollama(f"{prompt}\n\n{email_text}")
        return jsonify(result)
    
    elif action == 'search':
        return search_emails()
    
    else:
        return jsonify({'error': 'Invalid action'}), 400


# N8N Webhook Endpoint
@app.route('/webhook/n8n', methods=['POST'])
@app.route('/webhook/n8n/<workflow_id>', methods=['POST'])
def n8n_webhook(workflow_id=None):
    """
    N8N webhook endpoint
    Can be used as webhook trigger in N8N workflows
    """
    data = request.json or {}
    
    # Process based on webhook data
    action = data.get('action', 'process')
    
    if action == 'process':
        return unified_process()
    elif action == 'search':
        return search_emails()
    elif action == 'list_folders':
        return list_folders()
    else:
        # Default: process emails
        return unified_process()


# SSE Endpoint for real-time updates
@app.route('/api/stream/emails', methods=['GET'])
def stream_emails():
    """
    Server-Sent Events endpoint for real-time email updates
    Can be used by N8N, OpenWebUI, or custom clients
    """
    def generate():
        last_check = time.time()
        
        while True:
            # Check for new emails every 30 seconds
            current_folders = processor.find_mbox_files()
            
            for folder in current_folders:
                # Check if folder was modified
                if folder['modified'] > datetime.fromtimestamp(last_check).isoformat():
                    # Get new emails
                    emails = processor.read_emails(folder['path'], limit=5)
                    if emails['success'] and emails['emails']:
                        yield f"data: {json.dumps({'new_emails': emails['emails'], 'folder': folder['folder']})}\n\n"
            
            last_check = time.time()
            time.sleep(30)
    
    return Response(generate(), mimetype='text/event-stream')


# OpenWebUI Registration Endpoint
@app.route('/api/openwebui/register', methods=['GET'])
def register_with_openwebui():
    """
    Returns the function definition for OpenWebUI registration
    """
    return jsonify({
        'function': OPENWEBUI_FUNCTION,
        'endpoint': request.url_root + 'api/openwebui/function',
        'description': 'Thunderbird Email Processor for OpenWebUI'
    })


def run_server(profile_path: str, config: Dict = None):
    """Run the unified server"""
    global processor
    
    config = config or {}
    processor = UnifiedEmailProcessor(profile_path, config)
    
    host = config.get('host', '0.0.0.0')
    port = config.get('port', 5000)
    
    print(f"""
╔════════════════════════════════════════════════════════════╗
║     Thunderbird Unified Integration Server                 ║
║     N8N + OpenWebUI + Ollama                              ║
╚════════════════════════════════════════════════════════════╝

Server Configuration:
- Host: {host}:{port}
- Profile: {profile_path}
- Ollama: {processor.ollama_url}
- OpenWebUI: {processor.openwebui_url}
- N8N Webhook: {processor.n8n_webhook_url or 'Not configured'}

API Endpoints:
- GET  /health                    - Service health check
- GET  /api/folders               - List email folders
- POST /api/emails                - Get emails from folder
- POST /api/process               - Unified processing (all services)
- POST /api/search                - Search emails
- GET  /api/stream/emails         - Real-time email updates (SSE)

N8N Integration:
- POST /webhook/n8n               - N8N webhook endpoint
- POST /webhook/n8n/<workflow_id> - Workflow-specific webhook

OpenWebUI Integration:
- POST /api/openwebui/function    - OpenWebUI function endpoint
- GET  /api/openwebui/register    - Get function definition

Starting server...
""")
    
    app.run(host=host, port=port, debug=False)


if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description='Thunderbird Unified Integration Server')
    parser.add_argument('--profile', type=str,
                       default='/home/notme/snap/thunderbird/common/.thunderbird/svrsnmek.default',
                       help='Thunderbird profile path')
    parser.add_argument('--host', type=str, default='0.0.0.0')
    parser.add_argument('--port', type=int, default=5000)
    parser.add_argument('--ollama-url', type=str, default='http://localhost:11434')
    parser.add_argument('--openwebui-url', type=str, default='http://localhost:8080')
    parser.add_argument('--n8n-webhook', type=str, help='N8N webhook base URL')
    
    args = parser.parse_args()
    
    config = {
        'host': args.host,
        'port': args.port,
        'ollama_url': args.ollama_url,
        'openwebui_url': args.openwebui_url,
        'n8n_webhook_url': args.n8n_webhook
    }
    
    run_server(args.profile, config)