#!/usr/bin/env python3
"""
Thunderbird Email Processor with N8N Integration
Provides REST API endpoints for N8N workflows to process Thunderbird emails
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
from flask import Flask, request, jsonify
from flask_cors import CORS
import threading
import hashlib
import time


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


class ThunderbirdEmailProcessor:
    def __init__(self, profile_path: str):
        """Initialize the email processor"""
        self.profile_path = Path(profile_path)
        self.imap_path = self.profile_path / "ImapMail"
        self.local_path = self.profile_path / "Mail" / "Local Folders"
        self._cache = {}
        self._cache_timeout = 300  # 5 minutes
        
    def find_mbox_files(self) -> List[Dict]:
        """Find all MBOX files and return as structured data for N8N"""
        cache_key = "mbox_files"
        
        # Check cache
        if cache_key in self._cache:
            cached_data, timestamp = self._cache[cache_key]
            if time.time() - timestamp < self._cache_timeout:
                return cached_data
        
        mbox_files = []
        
        # Search in ImapMail directories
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
        
        # Cache the results
        self._cache[cache_key] = (mbox_files, time.time())
        return mbox_files
    
    def _is_mbox_file(self, file_path: Path) -> bool:
        """Check if a file is an MBOX file"""
        try:
            with open(file_path, 'rb') as f:
                first_line = f.readline()
                return first_line.startswith(b'From ')
        except:
            return False
    
    def parse_email(self, msg) -> Dict:
        """Parse a single email message into N8N-friendly format"""
        # Extract body
        body_parts = []
        attachments = []
        
        if msg.is_multipart():
            for part in msg.walk():
                content_type = part.get_content_type()
                filename = part.get_filename()
                
                if filename:
                    # This is an attachment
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
        
        # Create email hash for deduplication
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
            'attachments': attachments,
            'headers': dict(msg.items())
        }
    
    def read_mbox(self, mbox_path: str, limit: Optional[int] = None, 
                  offset: int = 0, filter_criteria: Dict = None) -> Dict:
        """
        Read emails from MBOX with pagination and filtering
        Returns N8N-compatible response
        """
        result = {
            'success': True,
            'folder': mbox_path,
            'emails': [],
            'total': 0,
            'returned': 0,
            'offset': offset,
            'limit': limit
        }
        
        try:
            mbox = mailbox.mbox(mbox_path)
            all_emails = []
            
            # Parse all emails (or up to a reasonable limit for performance)
            max_parse = 1000  # Don't parse more than 1000 emails at once
            for i, msg in enumerate(mbox):
                if i >= max_parse:
                    break
                email_data = self.parse_email(msg)
                
                # Apply filters if provided
                if filter_criteria:
                    if not self._match_filter(email_data, filter_criteria):
                        continue
                
                all_emails.append(email_data)
            
            result['total'] = len(all_emails)
            
            # Apply pagination
            start = offset
            end = offset + limit if limit else len(all_emails)
            result['emails'] = all_emails[start:end]
            result['returned'] = len(result['emails'])
            
        except Exception as e:
            result['success'] = False
            result['error'] = str(e)
        
        return result
    
    def _match_filter(self, email: Dict, criteria: Dict) -> bool:
        """Check if email matches filter criteria"""
        for key, value in criteria.items():
            if key in email:
                email_value = str(email[key]).lower()
                search_value = str(value).lower()
                if search_value not in email_value:
                    return False
        return True
    
    def process_with_llm(self, emails: List[Dict], prompt: str, 
                        llm_config: Dict) -> Dict:
        """Process emails with LLM (Ollama or OpenWebUI)"""
        
        # Prepare email text
        email_text = "\n\n---EMAIL---\n\n".join([
            f"From: {e['from']}\nTo: {e['to']}\nSubject: {e['subject']}\n"
            f"Date: {e['date']}\n\nBody:\n{e.get('body', '')[:1000]}"
            for e in emails
        ])
        
        if llm_config.get('provider') == 'ollama':
            return self._process_with_ollama(email_text, prompt, llm_config)
        elif llm_config.get('provider') == 'openwebui':
            return self._process_with_openwebui(email_text, prompt, llm_config)
        else:
            return {
                'success': False,
                'error': 'Invalid LLM provider specified'
            }
    
    def _process_with_ollama(self, text: str, prompt: str, config: Dict) -> Dict:
        """Process with Ollama"""
        url = config.get('url', 'http://localhost:11434') + '/api/generate'
        
        full_prompt = f"{prompt}\n\nContent to analyze:\n{text}"
        
        payload = {
            "model": config.get('model', 'llama3.2'),
            "prompt": full_prompt,
            "stream": False,
            "temperature": config.get('temperature', 0.7)
        }
        
        try:
            response = requests.post(url, json=payload, timeout=60)
            if response.status_code == 200:
                return {
                    'success': True,
                    'response': response.json().get('response', ''),
                    'model': payload['model']
                }
            else:
                return {
                    'success': False,
                    'error': f"Ollama returned status {response.status_code}"
                }
        except Exception as e:
            return {
                'success': False,
                'error': str(e)
            }
    
    def _process_with_openwebui(self, text: str, prompt: str, config: Dict) -> Dict:
        """Process with OpenWebUI"""
        url = config.get('url', 'http://localhost:3000') + '/api/chat/completions'
        
        headers = {"Content-Type": "application/json"}
        if config.get('api_key'):
            headers["Authorization"] = f"Bearer {config['api_key']}"
        
        payload = {
            "messages": [
                {"role": "system", "content": prompt},
                {"role": "user", "content": text}
            ],
            "model": config.get('model', 'default'),
            "temperature": config.get('temperature', 0.7)
        }
        
        try:
            response = requests.post(url, json=payload, headers=headers, timeout=60)
            if response.status_code == 200:
                data = response.json()
                return {
                    'success': True,
                    'response': data['choices'][0]['message']['content'],
                    'model': payload['model']
                }
            else:
                return {
                    'success': False,
                    'error': f"OpenWebUI returned status {response.status_code}"
                }
        except Exception as e:
            return {
                'success': False,
                'error': str(e)
            }


# Initialize Flask app
app = Flask(__name__)
CORS(app)  # Enable CORS for N8N

# Global processor instance
processor = None


@app.route('/health', methods=['GET'])
def health_check():
    """Health check endpoint for N8N"""
    return jsonify({
        'status': 'healthy',
        'service': 'Thunderbird Email Processor',
        'timestamp': datetime.now().isoformat()
    })


@app.route('/folders', methods=['GET'])
def list_folders():
    """List all email folders"""
    folders = processor.find_mbox_files()
    return jsonify({
        'success': True,
        'folders': folders,
        'count': len(folders)
    })


@app.route('/emails', methods=['POST'])
def get_emails():
    """
    Get emails from a specific folder
    
    Request body:
    {
        "folder": "/path/to/mbox",
        "limit": 10,
        "offset": 0,
        "filter": {
            "from": "example@email.com",
            "subject": "important"
        }
    }
    """
    data = request.json or {}
    
    folder = data.get('folder')
    if not folder:
        return jsonify({'success': False, 'error': 'No folder specified'}), 400
    
    limit = data.get('limit', 50)
    offset = data.get('offset', 0)
    filter_criteria = data.get('filter', {})
    
    result = processor.read_mbox(folder, limit, offset, filter_criteria)
    return jsonify(result)


@app.route('/process', methods=['POST'])
def process_emails():
    """
    Process emails with LLM
    
    Request body:
    {
        "emails": [...],  // Optional: specific emails to process
        "folder": "/path/to/mbox",  // Optional: folder to read from
        "limit": 10,
        "prompt": "Summarize these emails",
        "llm": {
            "provider": "ollama",
            "model": "llama3.2",
            "url": "http://localhost:11434",
            "temperature": 0.7
        }
    }
    """
    data = request.json or {}
    
    # Get emails either from provided list or folder
    emails = data.get('emails', [])
    
    if not emails and data.get('folder'):
        folder_result = processor.read_mbox(
            data['folder'], 
            data.get('limit', 10),
            data.get('offset', 0),
            data.get('filter', {})
        )
        if folder_result['success']:
            emails = folder_result['emails']
        else:
            return jsonify(folder_result), 500
    
    if not emails:
        return jsonify({'success': False, 'error': 'No emails to process'}), 400
    
    # Process with LLM
    prompt = data.get('prompt', 'Summarize these emails and extract action items')
    llm_config = data.get('llm', {'provider': 'ollama'})
    
    result = processor.process_with_llm(emails, prompt, llm_config)
    
    # Add email count to response
    result['email_count'] = len(emails)
    result['processed_at'] = datetime.now().isoformat()
    
    return jsonify(result)


@app.route('/analyze', methods=['POST'])
def analyze_emails():
    """
    Advanced email analysis endpoint
    
    Request body:
    {
        "folder": "/path/to/mbox",
        "analysis_type": "summary|actions|sentiment|categorize|custom",
        "custom_prompt": "...",  // For custom analysis
        "llm": {...}
    }
    """
    data = request.json or {}
    
    folder = data.get('folder')
    if not folder:
        return jsonify({'success': False, 'error': 'No folder specified'}), 400
    
    # Read emails
    emails_result = processor.read_mbox(folder, limit=50)
    if not emails_result['success']:
        return jsonify(emails_result), 500
    
    emails = emails_result['emails']
    
    # Determine prompt based on analysis type
    analysis_type = data.get('analysis_type', 'summary')
    
    prompts = {
        'summary': """Analyze these emails and provide:
1. Brief summary of each email
2. Overall themes and topics
3. Priority items requiring attention
Format as JSON with keys: summaries, themes, priorities""",
        
        'actions': """Extract all action items and tasks from these emails.
For each action item provide:
1. The task description
2. Who it's assigned to (if mentioned)
3. Due date (if mentioned)
4. Priority level (high/medium/low based on context)
Format as JSON with keys: action_items (array of objects)""",
        
        'sentiment': """Analyze the sentiment and tone of these emails.
Provide:
1. Overall sentiment (positive/neutral/negative)
2. Emotional indicators
3. Urgency level
4. Any concerns or issues raised
Format as JSON with keys: sentiment, emotions, urgency, concerns""",
        
        'categorize': """Categorize these emails into groups.
Provide:
1. Categories/labels for each email
2. Main topics discussed
3. Email types (personal/business/marketing/automated)
Format as JSON with keys: categories, topics, email_types"""
    }
    
    prompt = data.get('custom_prompt') if analysis_type == 'custom' else prompts.get(analysis_type)
    
    if not prompt:
        return jsonify({'success': False, 'error': 'Invalid analysis type'}), 400
    
    # Process with LLM
    llm_config = data.get('llm', {'provider': 'ollama'})
    result = processor.process_with_llm(emails, prompt, llm_config)
    
    # Try to parse JSON from response
    if result['success']:
        try:
            response_text = result['response']
            # Extract JSON if present
            json_match = re.search(r'\{.*\}', response_text, re.DOTALL)
            if json_match:
                result['parsed_response'] = json.loads(json_match.group())
        except:
            # Keep original response if JSON parsing fails
            pass
    
    result['analysis_type'] = analysis_type
    result['email_count'] = len(emails)
    
    return jsonify(result)


@app.route('/webhook/n8n', methods=['POST'])
def n8n_webhook():
    """
    Generic webhook endpoint for N8N workflows
    Processes the request based on the action specified
    """
    data = request.json or {}
    action = data.get('action')
    
    if action == 'list_folders':
        return list_folders()
    elif action == 'get_emails':
        return get_emails()
    elif action == 'process':
        return process_emails()
    elif action == 'analyze':
        return analyze_emails()
    else:
        return jsonify({
            'success': False,
            'error': 'Invalid action',
            'available_actions': ['list_folders', 'get_emails', 'process', 'analyze']
        }), 400


def run_server(profile_path: str, host: str = '0.0.0.0', port: int = 5000):
    """Run the Flask server"""
    global processor
    processor = ThunderbirdEmailProcessor(profile_path)
    
    print(f"Starting Thunderbird Email Processor API Server")
    print(f"Server running on http://{host}:{port}")
    print(f"Profile path: {profile_path}")
    print("\nAvailable endpoints:")
    print("  GET  /health          - Health check")
    print("  GET  /folders         - List email folders")
    print("  POST /emails          - Get emails from folder")
    print("  POST /process         - Process emails with LLM")
    print("  POST /analyze         - Advanced email analysis")
    print("  POST /webhook/n8n     - N8N webhook endpoint")
    
    app.run(host=host, port=port, debug=False)


if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description='Thunderbird Email API Server for N8N')
    parser.add_argument('--profile', type=str,
                       default='/home/notme/snap/thunderbird/common/.thunderbird/svrsnmek.default',
                       help='Path to Thunderbird profile')
    parser.add_argument('--host', type=str, default='0.0.0.0',
                       help='Host to bind to')
    parser.add_argument('--port', type=int, default=5000,
                       help='Port to listen on')
    
    args = parser.parse_args()
    
    run_server(args.profile, args.host, args.port)