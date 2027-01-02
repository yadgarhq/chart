"""yaadgaar #1565 (K-8 expand): `recall` in the parent, and #1531 step 1.

WHAT THIS FILE PINS, over the render of `example/values.yaml` and the
parent's own defaults:

  * `recall` renders, and `platform` mints its two leaves (`recall-tls`, CN
    `recall`; `recall-client-tls`, CN `recall-caller`);
  * recall presents `recall-client-tls` on its `memory` and `tag` dials, its one
    provider is `memory`, no provider wants a vector (no `EMBED_*`), and its
    `rank` dial is cleartext (no `rank` is deployed yet, #1409);
  * every client leaf recall declares is gathered by PART 1 of `_validate.tpl`
    with the expected common name `recall-caller`: a typo is not a leaf, and
    another module's leaf carries a common name that is not recall's;
  * `recall.tls.clientCaSecret` joins the client-CA leaf-map check;
  * two presenter clauses: a verifying `memory` or `tag` with no recall leaf;
  * the gateway's `recall` dial is stated in every adopter source (#1531
    step 1) and not in the parent's own defaults.

A FILE OF ITS OWN because `test_parent_chart.py` sits near the 500 KB limit of
the `check-added-large-files` hook (yaadgaar #1529). The helpers come from there.

Run: python3 -m pytest scripts/tests/test_recall_parent.py -q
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
    adopter_render,
    helm,
    overlay,
    parent_examples,
    render,
    value_at,
    _ABSENT,
)

LEAVES = {"recall-tls": "recall", "recall-client-tls": "recall-caller"}
RECALL_DIAL = {
    "gateway.recall.host": "recall",
    "gateway.recall.port": 50052,
    "gateway.recall.tls.enabled": True,
    "gateway.recall.tls.caSecret": "recall-tls",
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


def yaml_documents(text: str) -> list[dict]:
    return [d for d in yaml.safe_load_all(text) if isinstance(d, dict) and d.get("apiVersion")]


@pytest.mark.parametrize("source", ["example", "defaults"])
def test_recall_renders_with_its_leaves_memory_only_and_rank_and_embed_off(source: str) -> None:
    documents = adopter_render() if source == "example" else render(str(CHART), *API_VERSIONS, "-f", str(EXPLICIT_TLS))
    certificates = {
        d["metadata"]["name"]: d["spec"]["commonName"] for d in documents if d.get("kind") == "Certificate"
    }
    assert {name: certificates.get(name) for name in LEAVES} == LEAVES
    env = env_of(documents, "recall")
    assert env["LISTEN_TLS_ENABLED"] == "1" and env["LISTEN_TLS_CLIENT_AUTH"] == "off", env
    assert env["RECALL_PROVIDERS"] == "memory", env
    assert env["PROVIDER_MEMORY_WANTS_EMBEDDING"] == "0", env
    assert not [name for name in env if name.startswith("EMBED_")], sorted(env)
    for prefix, host in (("PROVIDER_MEMORY", "memory"), ("TAG", "tag")):
        assert env[f"{prefix}_HOST"] == host and env[f"{prefix}_TLS_ENABLED"] == "1", env
        assert env[f"{prefix}_TLS_CLIENT_CERT_FILE"].endswith("/client.crt"), env
    assert env["RANK_TLS_ENABLED"] == "0" and "RANK_TLS_CLIENT_CERT_FILE" not in env, env
    (workload,) = [d for d in documents if d.get("kind") == "Deployment" and d["metadata"]["name"] == "recall"]
    secrets = {v["secret"]["secretName"] for v in workload["spec"]["template"]["spec"]["volumes"] if "secret" in v}
    assert {"recall-tls", "recall-client-tls"} <= secrets, sorted(secrets)


@pytest.mark.parametrize(
    "key",
    [
        "recall.providers.memory.tls.clientCertSecret",
        "recall.tag.tls.clientCertSecret",
        "recall.rank.tls.clientCertSecret",
        "recall.embed.tls.clientCertSecret",
    ],
)
def test_a_recall_client_leaf_with_the_wrong_common_name_refuses(tmp_path: Path, key: str) -> None:
    path = key.split(".")[1:]
    body: dict = {}
    node = body
    for segment in path[:-1]:
        node = node.setdefault(segment, {})
    node[path[-1]] = "memory-client-tls"
    stderr = refused(tmp_path, "wrong-cn.yaml", yaml.safe_dump({"recall": body}))
    assert f'{key} names the Secret "memory-client-tls"' in stderr, stderr
    assert 'carries the common name "memory-caller"' in stderr and '"recall-caller"' in stderr, stderr


def test_a_provider_the_adopter_adds_is_gathered_under_its_own_name(tmp_path: Path) -> None:
    """`providers.*`: a second provider's leaf is checked like memory's, and the
    refusal names the provider, not the `*` the gather is written with."""
    body = {
        "recall": {
            "providerOrder": ["memory", "graph"],
            "providers": {
                "graph": {
                    "host": "graph",
                    "port": 50052,
                    "requestTimeoutSeconds": 15,
                    "wantsEmbedding": False,
                    "tls": {"enabled": True, "caSecret": "memory-tls", "caSecretKey": "ca.crt", "clientCertSecret": "grpah-client-tls",
                        "clientCertSecretKey": "tls.crt", "clientKeySecretKey": "tls.key"},
                }
            },
        }
    }
    stderr = refused(tmp_path, "provider.yaml", yaml.safe_dump(body))
    assert 'recall.providers.graph.tls.clientCertSecret names the Secret "grpah-client-tls"' in stderr, stderr
    assert "is not a key of platform.certificates.leaves" in stderr, stderr


@pytest.mark.parametrize(
    ("key", "body"),
    [
        (
            "recall.providers.memory.tls.clientCertSecret",
            "recall:\n  providers:\n    memory:\n      tls:\n        clientCertSecret: recal-client-tls\n",
        ),
        ("recall.tag.tls.clientCertSecret", "recall:\n  tag:\n    tls:\n      clientCertSecret: recal-client-tls\n"),
    ],
    ids=["memory", "tag"],
)
def test_a_typo_in_a_recall_client_leaf_refuses_against_the_leaf_map(tmp_path: Path, key: str, body: str) -> None:
    stderr = refused(tmp_path, "typo.yaml", body)
    assert key in stderr and "is not a key of platform.certificates.leaves" in stderr, stderr


def test_a_typo_in_recalls_client_ca_refuses_against_the_leaf_map(tmp_path: Path) -> None:
    body = "recall:\n  tls:\n    clientCaSecret: a-typo-d-name\n    clientCaSecretKey: ca.crt\n"
    stderr = refused(tmp_path, "client-ca.yaml", body)
    assert "recall.tls.clientCaSecret" in stderr and '"a-typo-d-name"' in stderr, stderr


@pytest.mark.parametrize(
    ("body", "named"),
    [
        pytest.param(
            "recall:\n  providers:\n    memory:\n      tls:\n        clientCertSecret: ''\n",
            ['memory.tls.clientAuth is "required"', "recall — a caller of memory — presents none",
             'recall.providers.memory.tls.clientCertSecret is ""'],
            id="memory-from-recall-no-leaf",
        ),
        pytest.param(
            "recall:\n  providers:\n    memory:\n      tls:\n        enabled: false\n",
            ['memory.tls.clientAuth is "required"', "recall.providers.memory.tls.enabled is false"],
            id="memory-from-recall-cleartext",
        ),
        pytest.param(
            "recall:\n  tag:\n    tls:\n      clientCertSecret: ''\n",
            ['tag.tls.clientAuth is "required"', "recall — a caller of tag — presents none",
             'recall.tag.tls.clientCertSecret is ""'],
            id="tag-from-recall-no-leaf",
        ),
        pytest.param(
            "recall:\n  tag:\n    tls:\n      enabled: false\n",
            ['tag.tls.clientAuth is "required"', "recall.tag.tls.enabled is false"],
            id="tag-from-recall-cleartext",
        ),
    ],
)
def test_a_verifying_memory_or_tag_with_no_recall_leaf_refuses(tmp_path: Path, body: str, named: list[str]) -> None:
    stderr = refused(tmp_path, "no-presenter.yaml", body)
    for text in named:
        assert text in stderr, stderr


def test_a_recall_that_does_not_dial_memory_is_not_held_to_memorys_posture(tmp_path: Path) -> None:
    """The memory clause applies only while `memory` is in `providerOrder`."""
    body = {
        "recall": {
            "providerOrder": ["graph"],
            "providers": {
                "memory": None,
                "graph": {
                    "host": "graph",
                    "port": 50052,
                    "requestTimeoutSeconds": 15,
                    "wantsEmbedding": False,
                    "tls": {"enabled": True, "caSecret": "memory-tls", "caSecretKey": "ca.crt", "clientCertSecret": "recall-client-tls",
                        "clientCertSecretKey": "tls.crt", "clientKeySecretKey": "tls.key"},
                },
            },
        }
    }
    values = overlay(tmp_path / "no-memory.yaml", yaml.safe_dump(body))
    result = helm("template", "yadgar", str(CHART), *API_VERSIONS, "-f", str(ADOPTER_VALUES), "-f", str(values))
    assert "a caller of memory — presents none" not in result.stderr, result.stderr
    assert result.returncode == 0, result.stderr
    assert env_of(yaml_documents(result.stdout), "recall")["RECALL_PROVIDERS"] == "graph"


def test_the_gateways_recall_dial_is_stated_in_every_adopter_source() -> None:
    """#1531 step 1: `gateway.recall` at host `recall`, port 50052, TLS on with
    `recall-tls`, in `chart/ci/values.yaml`, `example/values.yaml` and both
    example Applications; never in the parent's own defaults (ADR-1851: the
    gateway's dial keys are the adopter's)."""
    sources = {
        "example/values.yaml": yaml.safe_load(ADOPTER_VALUES.read_text()),
        "chart/ci/values.yaml": yaml.safe_load(EXPLICIT_TLS.read_text()),
    }
    for name, document in parent_examples().items():
        sources[name] = document["spec"]["source"]["helm"]["valuesObject"]
    stated = {name: {key: value_at(values, key) for key in RECALL_DIAL} for name, values in sources.items()}
    assert stated == {name: RECALL_DIAL for name in sources}, stated
    assert value_at(yaml.safe_load((CHART / "values.yaml").read_text()), "gateway.recall") is _ABSENT


@pytest.mark.parametrize("source", ["example", "ci"])
def test_the_gateway_renders_its_recall_dial(source: str) -> None:
    documents = (
        adopter_render() if source == "example" else render(str(CHART), *API_VERSIONS, "-f", str(EXPLICIT_TLS))
    )
    env = env_of(documents, "gateway")
    assert env["RECALL_HOST"] == "recall" and env["RECALL_PORT"] == "50052", env
    assert env["RECALL_TLS_ENABLED"] == "1" and env["RECALL_TLS_CA_FILE"].endswith("/ca.pem"), env
