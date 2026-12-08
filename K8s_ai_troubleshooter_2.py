import os
from ollama import Client

# Connect to your local Ollama instance
ai_client = Client(host="http://localhost:11434")

def analyze_with_ai(diagnostics: str) -> str:
    """Sends diagnostics to local Ollama for Root Cause Analysis."""
    prompt = f"""
You are a Senior Kubernetes SRE. Analyze the following pod diagnostics and provide:
1. **Root Cause** (concise explanation)
2. **Evidence** (which event/log/status proves it)
3. **Recommended Fix** (exact kubectl command or YAML change)

Diagnostics:
{diagnostics}
"""
    response = ai_client.chat(
        model="llama3.1",  # must match the model you pulled
        messages=[{"role": "user", "content": prompt}],
    )
    return response["message"]["content"]