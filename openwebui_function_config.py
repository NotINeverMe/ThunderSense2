#!/usr/bin/env python3
"""
OpenWebUI Function Configuration for Thunderbird Email Processor
This creates a custom function/tool in OpenWebUI that can be called by the LLM
"""

import requests
import json

class ThunderbirdEmailFunction:
    """
    OpenWebUI Function for Thunderbird Email Processing
    To use this in OpenWebUI:
    1. Go to Settings > Functions
    2. Create a new function
    3. Copy this code into the function editor
    """
    
    def __init__(self):
        self.base_url = "http://localhost:5000"  # Thunderbird processor URL
        
    def __call__(self, action: str, **kwargs):
        """
        Main function called by OpenWebUI
        
        Args:
            action: The action to perform (list_folders, read_emails, analyze, search)
            **kwargs: Additional parameters based on action
        """
        
        if action == "list_folders":
            return self.list_folders()
        
        elif action == "read_emails":
            folder = kwargs.get("folder")
            limit = kwargs.get("limit", 10)
            return self.read_emails(folder, limit)
        
        elif action == "analyze":
            folder = kwargs.get("folder")
            analysis_type = kwargs.get("analysis_type", "summarize")
            return self.analyze_emails(folder, analysis_type)
        
        elif action == "search":
            query = kwargs.get("query")
            limit = kwargs.get("limit", 20)
            return self.search_emails(query, limit)
        
        else:
            return {"error": f"Unknown action: {action}"}
    
    def list_folders(self):
        """List all email folders"""
        try:
            response = requests.get(f"{self.base_url}/api/folders")
            if response.status_code == 200:
                data = response.json()
                # Format for display
                folders = data.get("folders", [])
                result = "Available email folders:\n"
                for folder in folders:
                    result += f"- {folder['account']}: {folder['folder']} ({folder['size']} bytes)\n"
                return result
            else:
                return f"Error: Unable to list folders (status {response.status_code})"
        except Exception as e:
            return f"Error: {str(e)}"
    
    def read_emails(self, folder: str, limit: int = 10):
        """Read emails from a folder"""
        if not folder:
            return "Error: No folder specified"
        
        try:
            response = requests.post(
                f"{self.base_url}/api/emails",
                json={"folder": folder, "limit": limit}
            )
            
            if response.status_code == 200:
                data = response.json()
                emails = data.get("emails", [])
                
                result = f"Found {len(emails)} emails:\n\n"
                for i, email in enumerate(emails, 1):
                    result += f"{i}. From: {email['from']}\n"
                    result += f"   Subject: {email['subject']}\n"
                    result += f"   Date: {email['date']}\n"
                    result += f"   Preview: {email['body_preview']}\n\n"
                
                return result
            else:
                return f"Error: Unable to read emails (status {response.status_code})"
        except Exception as e:
            return f"Error: {str(e)}"
    
    def analyze_emails(self, folder: str, analysis_type: str = "summarize"):
        """Analyze emails from a folder"""
        if not folder:
            return "Error: No folder specified"
        
        try:
            response = requests.post(
                f"{self.base_url}/api/process",
                json={
                    "folder": folder,
                    "instructions": {
                        "ollama": {
                            "model": "llama3.2",
                            "prompt": self._get_prompt(analysis_type)
                        },
                        "action": analysis_type
                    }
                }
            )
            
            if response.status_code == 200:
                data = response.json()
                
                if "ollama" in data and data["ollama"].get("success"):
                    return data["ollama"]["response"]
                else:
                    return "Error: Analysis failed"
            else:
                return f"Error: Unable to analyze emails (status {response.status_code})"
        except Exception as e:
            return f"Error: {str(e)}"
    
    def search_emails(self, query: str, limit: int = 20):
        """Search emails across all folders"""
        if not query:
            return "Error: No search query specified"
        
        try:
            response = requests.post(
                f"{self.base_url}/api/search",
                json={"query": query, "limit": limit}
            )
            
            if response.status_code == 200:
                data = response.json()
                results = data.get("results", [])
                
                if not results:
                    return f"No emails found matching '{query}'"
                
                result = f"Found {len(results)} emails matching '{query}':\n\n"
                for i, email in enumerate(results, 1):
                    result += f"{i}. From: {email['from']}\n"
                    result += f"   Subject: {email['subject']}\n"
                    result += f"   Folder: {email['folder']}\n"
                    result += f"   Date: {email['date']}\n\n"
                
                return result
            else:
                return f"Error: Search failed (status {response.status_code})"
        except Exception as e:
            return f"Error: {str(e)}"
    
    def _get_prompt(self, analysis_type: str) -> str:
        """Get analysis prompt"""
        prompts = {
            "summarize": "Summarize these emails concisely.",
            "extract_actions": "Extract all action items and tasks from these emails.",
            "sentiment": "Analyze the sentiment and tone of these emails.",
            "categorize": "Categorize these emails by type and priority."
        }
        return prompts.get(analysis_type, "Analyze these emails.")


# OpenWebUI function metadata
FUNCTION_METADATA = {
    "name": "thunderbird_emails",
    "description": "Access and analyze Thunderbird email messages",
    "parameters": {
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "enum": ["list_folders", "read_emails", "analyze", "search"],
                "description": "The action to perform"
            },
            "folder": {
                "type": "string",
                "description": "Path to email folder (required for read_emails and analyze)"
            },
            "query": {
                "type": "string",
                "description": "Search query (required for search)"
            },
            "limit": {
                "type": "integer",
                "description": "Maximum number of results",
                "default": 10
            },
            "analysis_type": {
                "type": "string",
                "enum": ["summarize", "extract_actions", "sentiment", "categorize"],
                "description": "Type of analysis to perform",
                "default": "summarize"
            }
        },
        "required": ["action"]
    }
}


def register_with_openwebui(openwebui_url: str = "http://localhost:8080"):
    """
    Register this function with OpenWebUI
    
    Note: OpenWebUI needs to be configured to accept external functions
    """
    # This would typically be done through OpenWebUI's admin interface
    # or by adding to OpenWebUI's function directory
    
    print("To register this function with OpenWebUI:")
    print("1. Go to OpenWebUI Settings > Functions")
    print("2. Create a new function")
    print("3. Name: thunderbird_emails")
    print("4. Copy the ThunderbirdEmailFunction class code")
    print("5. Save and enable the function")
    print("\nFunction metadata:")
    print(json.dumps(FUNCTION_METADATA, indent=2))


if __name__ == "__main__":
    # Test the function locally
    func = ThunderbirdEmailFunction()
    
    print("Testing Thunderbird Email Function for OpenWebUI")
    print("-" * 50)
    
    # Test listing folders
    print("\n1. Listing folders:")
    print(func("list_folders"))
    
    # Register instructions
    print("\n" + "=" * 50)
    register_with_openwebui()