"""Regression checks on the rendered Calico allow rules."""

import subprocess
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[2]
HTTP = 8000
PG = 5432
REDIS = 6379
EXPECTED = {
    ("gateway", "store", HTTP), ("gateway", "orchestrator", HTTP),
    ("gateway", "critic", HTTP), ("gateway", "agentops", HTTP), ("gateway", "redis", REDIS),
    ("orchestrator", "store", HTTP), ("orchestrator", "verdict", HTTP),
    ("orchestrator", "agentops", HTTP), ("orchestrator", "analyst", HTTP),
    ("orchestrator", "critic", HTTP), ("orchestrator", "ideation", HTTP),
    ("orchestrator", "kb", HTTP), ("orchestrator", "orchestrator", HTTP),
    ("orchestrator", "validators", HTTP), ("orchestrator", "redis", REDIS),
    ("critic", "agentops", HTTP), ("critic", "kb", HTTP),
    ("ideation", "agentops", HTTP), ("ideation", "kb", HTTP),
    ("validators", "agentops", HTTP), ("validators", "analyst", HTTP),
    ("validators", "kb", HTTP), ("validators", "scorer", HTTP),
    ("scorer", "agentops", HTTP),
    ("scouts", "tool-layer", HTTP),
    ("tool-layer", "agentops", HTTP), ("tool-layer", "kb", HTTP), ("tool-layer", "redis", REDIS),
    ("store", "postgres", PG), ("store", "redis", REDIS),
    ("kb", "postgres", PG), ("analyst", "postgres", PG),
    ("verdict", "agentops", HTTP), ("agentops", "postgres", PG),
}
LLM_CLIENTS = {"orchestrator", "ideation", "validators", "scorer", "critic"}


def render() -> list[dict[str, Any]]:
    result = subprocess.run(
        ["kubectl", "kustomize", "k8s/base"], cwd=ROOT,
        check=True, capture_output=True, text=True, timeout=15,
    )
    return list(yaml.safe_load_all(result.stdout))


def test_policy_matrix_has_both_sides_and_no_wildcards() -> None:
    outgoing, incoming = set(), set()
    policies = [obj for obj in render() if obj["kind"] == "NetworkPolicy"]
    for policy in policies:
        if not policy["metadata"]["name"].endswith("-service-traffic"):
            continue
        spec = policy["spec"]
        app = spec["podSelector"]["matchLabels"]["app"]
        for direction, peer_field in (("ingress", "from"), ("egress", "to")):
            for rule in spec.get(direction, []):
                assert len(rule["ports"]) == 1 and rule["ports"][0]["protocol"] == "TCP"
                port = rule["ports"][0]["port"]
                assert rule[peer_field]
                for peer in rule[peer_field]:
                    selector = peer["podSelector"]
                    if "matchLabels" in selector:
                        peers = [selector["matchLabels"]["app"]]
                    else:
                        expression, = selector["matchExpressions"]
                        assert (expression["key"], expression["operator"]) == ("app", "In")
                        peers = expression["values"]
                    if direction == "ingress":
                        incoming.update((source, app, port) for source in peers)
                    else:
                        outgoing.update((app, target, port) for target in peers)
    assert outgoing == incoming == EXPECTED


def test_default_deny_dns_ingress_and_workload_labels() -> None:
    objects = render()
    specs = {item["metadata"]["name"]: item["spec"] for item in objects if item["kind"] == "NetworkPolicy"}
    assert specs["default-deny"] == {"podSelector": {}, "policyTypes": ["Ingress", "Egress"]}
    assert "allow-service-and-dns-egress" not in specs and "allow-monitoring" not in specs
    dns = specs["allow-dns"]["egress"][0]
    assert dns["ports"] == [{"port": 53, "protocol": "UDP"}, {"port": 53, "protocol": "TCP"}]
    assert dns["to"][0]["podSelector"]["matchLabels"] == {"k8s-app": "kube-dns"}
    for destination, port in (("gateway", 8000), ("ui", 8080)):
        rule, = specs[f"{destination}-ingress"]["ingress"]
        peer, = rule["from"]
        assert peer["namespaceSelector"]["matchLabels"] == {"kubernetes.io/metadata.name": "ingress-nginx"}
        assert peer["podSelector"]["matchLabels"]["app.kubernetes.io/component"] == "controller"
        assert rule["ports"] == [{"port": port, "protocol": "TCP"}]

    labels = {
        item["metadata"]["name"]: item["spec"]["template"]["metadata"]["labels"]
        for item in objects if item["kind"] == "Deployment"
    }
    assert {app for app, values in labels.items() if values.get("llm-client") == "true"} == LLM_CLIENTS
    assert {app for app, values in labels.items() if values.get("egress-internet") == "true"} == {"tool-layer"}
    internet = specs["allow-tool-layer-internet"]
    assert internet["podSelector"]["matchLabels"] == {"app": "tool-layer", "egress-internet": "true"}
    rule, = internet["egress"]
    block = rule["to"][0]["ipBlock"]
    assert block["cidr"] == "0.0.0.0/0"
    assert {"10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "169.254.0.0/16"} <= set(block["except"])
    assert rule["ports"] == [{"port": 443, "protocol": "TCP"}]
