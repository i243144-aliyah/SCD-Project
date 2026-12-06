import base64
import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]


def test_kustomize_uses_database_init_file() -> None:
    compiled = subprocess.run(
        ["kubectl", "kustomize", "k8s/base"],
        cwd=ROOT, capture_output=True, text=True, check=True, timeout=10,
    )
    objects = {(item["kind"], item["metadata"]["name"]): item
               for item in yaml.safe_load_all(compiled.stdout)}
    stateful_set = objects["StatefulSet", "postgres"]["spec"]
    init_name = stateful_set["template"]["spec"]["volumes"][0]["configMap"]["name"]
    init = objects["ConfigMap", init_name]["data"]["001_init.sql"]
    assert init == (ROOT / "db/init/001_init.sql").read_text()
    assert stateful_set["volumeClaimTemplates"][0]["spec"]["resources"]["requests"]["storage"] == "2Gi"
    for name in ("postgres", "redis"):
        pod = objects["StatefulSet", name]["spec"]["template"]["spec"]
        assert pod["securityContext"]["runAsNonRoot"]
        container = pod["containers"][0]
        assert "@sha256:" in container["image"]
        assert {"readinessProbe", "livenessProbe", "resources"} <= container.keys()


def test_kb_encoder_has_increased_memory_budget() -> None:
    compiled = subprocess.run(
        ["kubectl", "kustomize", "k8s/base"],
        cwd=ROOT, capture_output=True, text=True, check=True, timeout=10,
    )
    objects = {(item["kind"], item["metadata"]["name"]): item
               for item in yaml.safe_load_all(compiled.stdout)}
    deployment = objects["Deployment", "kb"]["spec"]["template"]["spec"]
    container = next(item for item in deployment["containers"] if item["name"] == "app")
    assert container["resources"]["requests"]["memory"] == "1Gi"
    assert container["resources"]["limits"]["memory"] == "2Gi"


def test_scorer_has_persistent_readonly_model_and_memory_budget() -> None:
    compiled = subprocess.run(
        ["kubectl", "kustomize", "k8s/base"],
        cwd=ROOT, capture_output=True, text=True, check=True, timeout=10,
    )
    objects = {(item["kind"], item["metadata"]["name"]): item
               for item in yaml.safe_load_all(compiled.stdout)}
    pvc = objects["PersistentVolumeClaim", "models-pvc"]
    assert pvc["spec"]["resources"]["requests"]["storage"] == "2Gi"
    deployment = objects["Deployment", "scorer"]["spec"]["template"]["spec"]
    container = next(item for item in deployment["containers"] if item["name"] == "app")
    assert container["volumeMounts"] == [
        {"name": "models", "mountPath": "/models", "readOnly": True},
    ]
    assert container["resources"]["requests"]["memory"] == "1Gi"
    assert container["resources"]["limits"]["memory"] == "2Gi"
    assert objects["ConfigMap", "scorer-config"]["data"]["SCORER_BACKEND"] == "ollama_base"


def test_ollama_render_keeps_service_and_policy_in_sync(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    target = scripts / "render_ollama_host.sh"
    shutil.copy2(ROOT / "scripts/render_ollama_host.sh", target)
    base = tmp_path / "k8s/base"
    base.mkdir(parents=True)
    shutil.copy2(ROOT / "k8s/base/ollama-host.yaml", base / "ollama-host.yaml")
    policies = base / "netpol"
    policies.mkdir()
    template = "allow-ollama-egress.yaml.in"
    shutil.copy2(ROOT / "k8s/base/netpol" / template, policies / template)
    monkeypatch.setenv("OLLAMA_HOST_IP", "192.0.2.8")
    result = subprocess.run([str(target)], capture_output=True, text=True, check=True, timeout=10)
    rendered = Path(result.stdout.strip())
    objects = {item["kind"] + "/" + item["metadata"]["name"]: item
               for item in yaml.safe_load_all(rendered.read_text())}
    assert "selector" not in objects["Service/ollama-host"]["spec"]
    assert objects["Endpoints/ollama-host"]["subsets"][0]["addresses"] == [{"ip": "192.0.2.8"}]
    llm = objects["NetworkPolicy/allow-ollama-egress"]["spec"]
    assert llm["podSelector"]["matchLabels"] == {"llm-client": "true"}
    assert llm["egress"][0]["to"][0]["ipBlock"]["cidr"] == "192.0.2.8/32"
    assert "NetworkPolicy/allow-tool-layer-internet" not in objects
    assert llm["egress"][0]["ports"] == [{"protocol": "TCP", "port": 11434}]


def test_ollama_host_resolution_uses_route_source(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    resolver = scripts / "resolve_host_ip.sh"
    shutil.copy2(ROOT / "scripts/resolve_host_ip.sh", resolver)
    minikube = tmp_path / "minikube"
    minikube.write_text(
        '#!/usr/bin/env bash\n'
        'if [[ "$*" == "-p idea-validator ip" ]]; then\n'
        '  printf "%s\\n" "192.168.58.2"\n'
        'fi\n'
    )
    minikube.chmod(0o755)
    ip_command = tmp_path / "ip"
    ip_command.write_text(
        '#!/usr/bin/env bash\n'
        'printf "%s\\n" "192.168.58.2 via 192.168.176.1 dev eth0 src 192.168.187.237"\n'
    )
    ip_command.chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path}{os.pathsep}{os.environ['PATH']}")

    result = subprocess.run(
        [str(resolver)], capture_output=True, text=True, check=True, timeout=10,
    )

    assert result.stdout.strip() == "192.168.187.237"


def test_model_import_dry_run_reports_hash_without_cluster_access(tmp_path: Path) -> None:
    model = tmp_path / "scorer-lora-v1.gguf"
    model.write_bytes(b"dry-run model bytes")
    expected_hash = hashlib.sha256(model.read_bytes()).hexdigest()

    result = subprocess.run(
        ["bash", str(ROOT / "scripts/import_model.sh"), "--dry-run", str(model)],
        cwd=ROOT, capture_output=True, text=True, check=True, timeout=10,
    )

    assert f"sha256={expected_hash}" in result.stdout
    assert "destination=/models/scorer.gguf" in result.stdout


def test_secret_whitelists_keys_and_escapes_password(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    stub = tmp_path / "kubectl"
    capture = tmp_path / "secret.json"
    stub.write_text('#!/usr/bin/env bash\ncat > "$TEST_SECRET_CAPTURE"\n')
    stub.chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path}:/usr/bin:/bin")
    monkeypatch.setenv("TEST_SECRET_CAPTURE", str(capture))
    env = tmp_path / ".env"
    env.write_text("POSTGRES_PASSWORD='abc@/$'\nJWT_SECRET=fake-test-jwt\nUNRELATED=keep-out\n")
    result = subprocess.run(
        [str(ROOT / "scripts/make_secrets.sh"), str(env)],
        capture_output=True, text=True, check=True, timeout=10,
    )
    assert "fake-test-jwt" not in result.stdout + result.stderr
    manifest = json.loads(capture.read_text())
    assert manifest["metadata"] == {"namespace": "idea-validator", "name": "app-secrets"}
    data = {key: base64.b64decode(value).decode() for key, value in manifest["data"].items()}
    assert data == {
        "POSTGRES_PASSWORD": "abc@/$",
        "JWT_SECRET": "fake-test-jwt",
        "POSTGRES_USER": "idea",
        "DATABASE_URL": "postgresql+psycopg://idea:abc%40%2F%24@postgres:5432/idea",
    }
