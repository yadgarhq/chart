"""queue P7 (yaadgaar #855, K-8 expand): `queue-db`, `queue` and `write` in the parent.

WHAT THIS FILE PINS, over the render of `example/values.yaml` and the
parent's own defaults:

  * the three modules render, and `platform` mints their five leaves;
  * the two client leaves the parent names are gathered by PART 1 of
    `_validate.tpl`: a typo is not a leaf, and another module's leaf carries a
    common name the server does not admit (`queue-db` admits `queue-caller`;
    `queue` and `memory` admit `write-caller` on the drain's verbs);
  * the three servers' `tls.clientCaSecret` join the client-CA leaf-map check;
  * four presenter clauses: a verifying `queue-db` with no `queue` leaf, a
    verifying `queue` with no `write` or no `memory` leaf, and a verifying
    `memory` (the example's posture) with no `write` leaf;
  * memory's sealing key (ADR-1703) is the adopter's: `example/values.yaml`
    names it, and neither the parent's defaults nor the two deployable example
    Applications do, because memory refuses to boot while the named Secret has
    no `current` key and the Secret's value is a hand-over.

A FILE OF ITS OWN because `test_parent_chart.py` sits at the 500 KB limit of the
`check-added-large-files` hook (yaadgaar #1529). The helpers come from there.

Run: python3 -m pytest scripts/tests/test_queue_parent.py -q
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from test_parent_chart import (
    ADOPTER_VALUES,
    API_VERSIONS,
    CHART,
    EXPLICIT_TLS,
    MEMORY_SEAL_KEYS,
    adopter_render,
    helm,
    overlay,
    parent_examples,
    render,
    value_at,
    _ABSENT,
)

SEAL_KEY = "memory.sealKey.secretName"
LEAVES = {
    "queue-db-tls": "queue-db",
    "queue-tls": "queue",
    "queue-client-tls": "queue-caller",
    "write-tls": "write",
    "write-client-tls": "write-caller",
}


def refused(tmp_path: Path, name: str, body: str) -> str:
    values = overlay(tmp_path / name, body)
    result = helm("template", "yadgar", str(CHART), *API_VERSIONS, "-f", str(ADOPTER_VALUES), "-f", str(values))
    assert result.returncode != 0, f"{name} rendered"
    return result.stderr


def env_of(documents: list[dict], name: str) -> dict[str, str]:
    (workload,) = [d for d in documents if d.get("kind") == "Deployment" and d["metadata"]["name"] == name]
    container = workload["spec"]["template"]["spec"]["containers"][0]
    return {e["name"]: e.get("value") for e in container.get("env", [])}


def test_the_three_modules_and_their_five_leaves_render() -> None:
    documents = adopter_render()
    deployments = {d["metadata"]["name"] for d in documents if d.get("kind") == "Deployment"}
    assert {"queue-db", "queue", "write"} <= deployments, sorted(deployments)
    certificates = {
        d["metadata"]["name"]: d["spec"]["commonName"] for d in documents if d.get("kind") == "Certificate"
    }
    assert {name: certificates.get(name) for name in LEAVES} == LEAVES
    write = env_of(documents, "write")
    assert write["QUEUE_HOST"] == "queue" and write["SINKS_MEMORY_HOST"] == "memory", write
    assert env_of(documents, "memory")["QUEUE_HOST"] == "queue"


@pytest.mark.parametrize(
    ("key", "body", "secret", "carried", "admitted"),
    [
        pytest.param(
            "queue.queueDb.tls.clientCertSecret",
            "queue:\n  queueDb:\n    tls:\n      clientCertSecret: audit-client-tls\n",
            "audit-client-tls", "audit-caller", "queue-caller",
            id="queue-db-refuses-audits-leaf",
        ),
        pytest.param(
            "write.queue.tls.clientCertSecret",
            "write:\n  queue:\n    tls:\n      clientCertSecret: memory-client-tls\n",
            "memory-client-tls", "memory-caller", "write-caller",
            id="queue-and-memory-refuse-memorys-leaf-from-write",
        ),
    ],
)
def test_a_queue_client_leaf_with_the_wrong_common_name_refuses(
    tmp_path: Path, key: str, body: str, secret: str, carried: str, admitted: str
) -> None:
    stderr = refused(tmp_path, "wrong-cn.yaml", body)
    assert "carries the common name" in stderr, stderr
    assert f'{key} names the Secret "{secret}"' in stderr, stderr
    assert f'"{carried}"' in stderr and f'"{admitted}"' in stderr, stderr


@pytest.mark.parametrize(
    ("key", "body"),
    [
        ("queue.queueDb.tls.clientCertSecret", "queue:\n  queueDb:\n    tls:\n      clientCertSecret: qeueu-client-tls\n"),
        ("write.queue.tls.clientCertSecret", "write:\n  queue:\n    tls:\n      clientCertSecret: wrtie-client-tls\n"),
    ],
    ids=["queue", "write"],
)
def test_a_typo_in_a_queue_client_leaf_refuses_against_the_leaf_map(tmp_path: Path, key: str, body: str) -> None:
    stderr = refused(tmp_path, "typo.yaml", body)
    assert key in stderr and "is not a key of platform.certificates.leaves" in stderr, stderr


@pytest.mark.parametrize("module", ["queue-db", "queue", "write"])
def test_a_typo_in_a_queue_servers_client_ca_refuses_against_the_leaf_map(tmp_path: Path, module: str) -> None:
    body = f"{module}:\n  tls:\n    clientCaSecret: a-typo-d-name\n    clientCaSecretKey: ca.crt\n"
    stderr = refused(tmp_path, "client-ca.yaml", body)
    assert f"{module}.tls.clientCaSecret" in stderr and '"a-typo-d-name"' in stderr, stderr
    assert "platform.certificates.leaves" in stderr, stderr


def verifying(module: str) -> str:
    return f'{module}:\n  tls:\n    clientAuth: required\n    clientCaSecret: {module}-tls\n    clientCaSecretKey: ca.crt\n'


@pytest.mark.parametrize(
    ("body", "named"),
    [
        pytest.param(
            verifying("queue-db") + "queue:\n  queueDb:\n    tls:\n      clientCertSecret: ''\n",
            ['queue-db.tls.clientAuth is "required"', 'queue.queueDb.tls.clientCertSecret is ""'],
            id="queue-db-from-queue",
        ),
        pytest.param(
            verifying("queue")
            + "memory:\n  queue:\n    tls:\n      clientCertSecret: memory-client-tls\n"
            + "write:\n  queue:\n    tls:\n      clientCertSecret: ''\n",
            ['queue.tls.clientAuth is "required"', "write — a caller of queue — presents none"],
            id="queue-from-write",
        ),
        pytest.param(
            verifying("queue"),
            ['queue.tls.clientAuth is "required"', 'memory.queue.tls.clientCertSecret is ""'],
            id="queue-from-memory",
        ),
        pytest.param(
            "write:\n  queue:\n    tls:\n      clientCertSecret: ''\n",
            ['memory.tls.clientAuth is "required"', 'write.queue.tls.clientCertSecret is ""'],
            id="memory-from-write",
        ),
    ],
)
def test_a_verifying_queue_hop_with_no_presenter_refuses(tmp_path: Path, body: str, named: list[str]) -> None:
    stderr = refused(tmp_path, "no-presenter.yaml", body)
    assert "presents none" in stderr, stderr
    for text in named:
        assert text in stderr, stderr


def test_a_verifying_queue_with_both_callers_presenting_renders(tmp_path: Path) -> None:
    """The green half: `memory` and `write` each name their own leaf."""
    values = overlay(
        tmp_path / "queue-verifies.yaml",
        verifying("queue-db") + verifying("queue") + "memory:\n  queue:\n    tls:\n      clientCertSecret: memory-client-tls\n",
    )
    result = helm("template", "yadgar", str(CHART), *API_VERSIONS, "-f", str(ADOPTER_VALUES), "-f", str(values))
    assert result.returncode == 0, result.stderr
    env = env_of(yaml_documents(result.stdout), "queue")
    assert env["LISTEN_TLS_CLIENT_AUTH"] == "required", env


def yaml_documents(text: str) -> list[dict]:
    return [d for d in yaml.safe_load_all(text) if isinstance(d, dict) and d.get("apiVersion")]


def test_the_seal_key_is_named_only_where_nothing_deploys() -> None:
    """ADR-1703: the adopter names the Secret, and only after creating it."""
    assert MEMORY_SEAL_KEYS == {SEAL_KEY}, sorted(MEMORY_SEAL_KEYS)
    assert value_at(yaml.safe_load(ADOPTER_VALUES.read_text()), SEAL_KEY) == "memory-seal-key"
    assert value_at(yaml.safe_load((CHART / "values.yaml").read_text()), SEAL_KEY) is _ABSENT
    for name, document in parent_examples().items():
        assert value_at(document["spec"]["source"]["helm"]["valuesObject"], SEAL_KEY) is _ABSENT, name
    defaults = render(str(CHART), *API_VERSIONS, "-f", str(EXPLICIT_TLS))
    assert "MEMORY_SEAL_KEY_DIR" not in env_of(defaults, "memory")
    assert env_of(adopter_render(), "memory")["MEMORY_SEAL_KEY_DIR"] == "/var/run/secrets/seal-key"
