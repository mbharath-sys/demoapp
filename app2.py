import streamlit as st
from kubernetes import client, config
from ollama import Client

st.set_page_config(page_title="K8s AI Troubleshooter", page_icon="☸️")
st.title("☸️ Kubernetes AI Troubleshooter")
st.caption("Ask me to check pod health across all namespaces, diagnose errors, or suggest fixes.")

MODEL_NAME = "llama3.1"  # Match your `ollama list`


@st.cache_resource
def init_clients():
    config.load_kube_config()
    v1_api = client.CoreV1Api()
    ollama_client = Client(host="http://localhost:11434")
    return v1_api, ollama_client


try:
    v1, ai_client = init_clients()
except Exception as e:
    st.error(f"Failed to connect to Kubernetes cluster: {e}")
    st.stop()


@st.cache_data(ttl=30)
def get_namespaces() -> list[str]:
    ns_list = v1.list_namespace()
    return ["All Namespaces"] + sorted([ns.metadata.name for ns in ns_list.items])


selected_ns = st.sidebar.selectbox("Target Namespace", get_namespaces())


def get_cluster_summary(namespace: str = "All Namespaces") -> str:
    """Fetches pods, statuses, events, and logs for unhealthy pods across one or all namespaces."""
    if namespace == "All Namespaces":
        pods = v1.list_pod_for_all_namespaces()
    else:
        pods = v1.list_namespaced_pod(namespace=namespace)

    if not pods.items:
        return f"No pods found in '{namespace}'."

    summary = []
    for pod in pods.items:
        ns = pod.metadata.namespace
        name = pod.metadata.name
        phase = pod.status.phase
        is_unhealthy = phase not in ("Running", "Succeeded")
        failing_containers = []

        if pod.status.container_statuses:
            for cs in pod.status.container_statuses:
                if cs.state.waiting or (cs.state.terminated and cs.state.terminated.exit_code != 0):
                    is_unhealthy = True
                    failing_containers.append(cs.name)

        if is_unhealthy:
            events = v1.list_namespaced_event(
                namespace=ns,
                field_selector=f"involvedObject.name={name}",
            )
            event_text = "; ".join([f"[{e.reason}] {e.message}" for e in events.items]) or "No events"

            target_containers = failing_containers or [c.name for c in pod.spec.containers]
            log_snippets = []
            for container_name in target_containers:
                try:
                    logs = v1.read_namespaced_pod_log(
                        name=name, namespace=ns, container=container_name, tail_lines=20
                    )
                except Exception:
                    try:
                        logs = v1.read_namespaced_pod_log(
                            name=name, namespace=ns, container=container_name, previous=True, tail_lines=20
                        )
                    except Exception:
                        logs = "No logs available"
                log_snippets.append(f"[{container_name}]: {logs}")

            summary.append(
                f"Namespace: {ns} | Pod: {name} | Phase: {phase} | ISSUE DETECTED\n"
                f"Events: {event_text}\nLogs:\n" + "\n".join(log_snippets)
            )
        else:
            summary.append(f"Namespace: {ns} | Pod: {name} | Phase: {phase} | Status: Healthy")

    return "\n\n".join(summary)


# Initialize chat history
if "messages" not in st.session_state:
    st.session_state.messages = []

# Display chat messages
for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

# Chat input
if user_prompt := st.chat_input("e.g., Check all namespaces and tell me which pods are failing"):
    st.session_state.messages.append({"role": "user", "content": user_prompt})
    with st.chat_message("user"):
        st.markdown(user_prompt)

    with st.chat_message("assistant"):
        with st.spinner(f"Scanning {selected_ns} & asking Ollama..."):
            cluster_context = get_cluster_summary(selected_ns)
            full_prompt = f"""
You are a Senior Kubernetes SRE assistant.
Answer the user's request based on the live Kubernetes cluster state below.
Always include the namespace (`-n <namespace>`) in any kubectl commands you recommend.
If all pods are healthy, clearly say "All is well!"
If any pod has issues, explain the Root Cause and Recommended Solution (kubectl command or YAML fix).

Live Cluster State ({selected_ns}):
{cluster_context}

User Request:
{user_prompt}
"""
            def stream_reply():
                stream = ai_client.chat(
                    model=MODEL_NAME,
                    messages=[{"role": "user", "content": full_prompt}],
                    stream=True,
                )
                for chunk in stream:
                    yield chunk["message"]["content"]

            reply = st.write_stream(stream_reply())

    st.session_state.messages.append({"role": "assistant", "content": reply})