from kubernetes import client, config
from ollama import Client

# 1. Load kubeconfig (uses your current kubectl context)
config.load_kube_config()
v1 = client.CoreV1Api()

# 2. Connect to local Ollama
ai_client = Client(host="http://localhost:11434")
MODEL_NAME = "llama3.1"  # Make sure this matches `ollama list`

print(f"Using Ollama model: {MODEL_NAME}")
def get_pod_diagnostics(namespace: str, pod_name: str) -> str:
    """Collects pod status, events, and logs."""
    pod = v1.read_namespaced_pod(name=pod_name, namespace=namespace)

    events = v1.list_namespaced_event(
        namespace=namespace,
        field_selector=f"involvedObject.name={pod_name}"
    )
    event_text = "\n".join(
        [f"- [{e.reason}] {e.message}" for e in events.items]
    ) or "No events found."

    try:
        logs = v1.read_namespaced_pod_log(name=pod_name, namespace=namespace, tail_lines=30)
    except Exception:
        try:
            logs = v1.read_namespaced_pod_log(name=pod_name, namespace=namespace, previous=True, tail_lines=30)
        except Exception:
            logs = "No logs available."

    return f"""
Pod: {pod_name} (Namespace: {namespace})
Phase: {pod.status.phase}
Container Statuses: {pod.status.container_statuses}

Recent Events:
{event_text}

Logs:
{logs}
"""


def analyze_with_ai(diagnostics: str) -> str:
    """Sends diagnostics to local Ollama for Root Cause Analysis and Solution."""
    prompt = f"""
You are a Senior Kubernetes SRE. Analyze the following pod diagnostics and provide:
1. **Root Cause** (concise explanation)
2. **Evidence** (which event/log/status proves it)
3. **Recommended Solution** (exact kubectl command or YAML change)

Diagnostics:
{diagnostics}
"""
    response = ai_client.chat(
        model=MODEL_NAME,
        messages=[{"role": "user", "content": prompt}],
    )
    return response["message"]["content"]


def main(namespace: str = "default"):
    print(f"Scanning namespace '{namespace}' for pod issues...\n")
    pods = v1.list_namespaced_pod(namespace=namespace)

    if not pods.items:
        print("No pods found in this namespace.")
        return

    issues_found = False

    for pod in pods.items:
        is_unhealthy = pod.status.phase not in ("Running", "Succeeded")
        if pod.status.container_statuses:
            for cs in pod.status.container_statuses:
                if cs.state.waiting or (cs.state.terminated and cs.state.terminated.exit_code != 0):
                    is_unhealthy = True

        if is_unhealthy:
            issues_found = True
            print("=" * 60)
            print(f"[ISSUE DETECTED] Pod: {pod.metadata.name}")
            diag = get_pod_diagnostics(namespace, pod.metadata.name)
            solution = analyze_with_ai(diag)
            print(solution)

    if not issues_found:
        print("All is well! All pods are healthy.")


if __name__ == "__main__":
    main()