import os
from ollama import Client

# Initialize Ollama client (uses your OLLAMA_API_KEY)
ai_client = Client(
    host="https://ollama.com",
    headers={"Authorization": f"Bearer {os.environ['OLLAMA_API_KEY']}"}
)

def analyze_with_ai(diagnostics: str) -> str:
    """Sends diagnostics to Ollama for Root Cause Analysis."""
    prompt = f"""
You are a Senior Kubernetes SRE. Analyze the following pod diagnostics and provide:
1. **Root Cause** (concise explanation)
2. **Evidence** (which event/log/status proves it)
3. **Recommended Fix** (exact kubectl command or YAML change)

Diagnostics:
{diagnostics}
"""
    response = ai_client.chat(
        model="gpt-oss:120b",  # or another model available on your Ollama account, e.g. llama3.1, qwen2.5
        messages=[{"role": "user", "content": prompt}],
    )
    return response["message"]["content"]