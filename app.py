import streamlit as st
from kubernetes import client, config
from ollama import Client

# Load kubeconfig & connect to local Ollama
config.load_kube_config()
v1 = client.CoreV1Api()
ai_client = Client(host="http://localhost:11434")
MODEL_NAME = "llama3.1"  # Match your `ollama list`

st.set_page_config(page_title="K8s AI Troubleshooter", page_icon="☸️")
st.title("☸️ Kubernetes AI Troubleshooter")
st.caption("Ask me to check pod health, diagnose errors, or suggest fixes.")


def get_cluster_summary(namespace: str = "default") -> str:
    """Fetches current pods, statuses, events, and logs for unhealthy pods."""
    pods = v1.list_namespaced_pod(namespace=namespace)
    if not pods.items:
        return f"No pods found in namespace '{namespace}'."

    summary = []
    for pod in pods.items:
        name = pod.metadata.name
        phase = pod.status.phase
        is_unhealthy = phase not in ("Running", "Succeeded")

        if pod.status.container_statuses:
            for cs in pod.status.container_statuses:
                if cs.state.waiting or (cs.state.terminated and cs.state.terminated.exit_code != 0):
                    is_unhealthy = True

        if is_unhealthy:
            events = v1.list_namespaced_event(
                namespace=namespace,
                field_selector=f"involvedObject.name={name}"
            )
            event_text = "; ".join([f"[{e.reason}] {e.message}" for e in events.items]) or "No events"
            try:
                logs = v1.read_namespaced_pod_log(name=name, namespace=namespace, tail_lines=20)
            except Exception:
                try:
                    logs = v1.read_namespaced_pod_log(name=name, namespace=namespace, previous=True, tail_lines=20)
                except Exception:
                    logs = "No logs"

            summary.append(
                f"Pod: {name} | Phase: {phase} | ISSUE DETECTED\n"
                f"Events: {event_text}\nLogs: {logs}"
            )
        else:
            summary.append(f"Pod: {name} | Phase: {phase} | Status: Healthy")

    return "\n\n".join(summary)


# Initialize chat history
if "messages" not in st.session_state:
    st.session_state.messages = []

# Display chat messages
for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

# Chat input
if user_prompt := st.chat_input("e.g., Check all pods and tell me what's wrong"):
    st.session_state.messages.append({"role": "user", "content": user_prompt})
    with st.chat_message("user"):
        st.markdown(user_prompt)

    with st.chat_message("assistant"):
        with st.spinner("Checking Kubernetes cluster & asking Ollama..."):
            cluster_context = get_cluster_summary("default")
            full_prompt = f"""
You are a Senior Kubernetes SRE assistant.
Answer the user's request based on the live Kubernetes cluster state below.
If all pods are healthy, clearly say "All is well!"
If any pod has issues, explain the Root Cause and Recommended Solution (kubectl command or YAML fix).

Live Cluster State (namespace: default):
{cluster_context}

User Request:
{user_prompt}
"""
            response = ai_client.chat(
                model=MODEL_NAME,
                messages=[{"role": "user", "content": full_prompt}],
            )
            reply = response["message"]["content"]
            st.markdown(reply)

    st.session_state.messages.append({"role": "assistant", "content": reply})