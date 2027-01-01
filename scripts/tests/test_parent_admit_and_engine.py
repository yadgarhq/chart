"""THE SEEDER'S ADMIT GATE, IAM'S INGRESS, TAG'S AVAILABILITY AND THE VERIFIED MARIADB ENGINE HOP.

MOVED VERBATIM from the end of `test_parent_chart.py` (yaadgaar #1529, option
1): that file sat at the 500 KB limit of the `check-added-large-files` hook,
and queue P7 (yaadgaar #855) had to add to it. Nothing here changed but the
module the tests live in, `queue-db` joining `DB_CHARTS`, and the
`[project-off]` kind case turning project's NetworkPolicy on (yaadgaar #1540);
the helpers come from `test_parent_chart.py`, as in `test_tag_wall.py` and
`test_dial_agreement.py`.
"""

from __future__ import annotations

import json
import pytest
import subprocess
import tarfile
import yaml
from pathlib import Path

from test_parent_chart import (
    ADOPTER_VALUES,
    API_VERSIONS,
    CHART,
    EXPLICIT_TLS,
    REPO,
    WORKFLOW,
    adopter,
    application,
    certificates,
    example_render,
    helm,
    kind_render,
    kind_values,
    leaves,
    merged,
    parent_examples,
    pinned,
    render,
    value_at,
    with_placeholder_replaced,
)


# ── the seeder's sync passes `admit` on both hops (ledger 1616) ──────────────
#
# A rendered Job is not a seeded registry. `project` admits `SyncProjects` only
# from the verified leaf `seeder-caller` and relays it to `project-db`, which
# admits only `project-caller` (ADR-0936). A listener reads a caller's leaf only
# when its `LISTEN_TLS_CLIENT_AUTH` verifies, so the kind example must render
# both servers at `"required"`, the seeder and `project` each mounting the leaf
# whose common name the next hop checks, and every OTHER caller mounting its own
# leaf too, or `"required"` on its server refuses that caller's every call.

# (Deployment, the Secret it must mount as its client leaf).
CALLER_LEAVES = {
    ("Deployment", "gateway"): "gateway-client-tls",
    ("Deployment", "iam"): "iam-client-tls",
    ("Deployment", "task"): "task-client-tls",
    ("Deployment", "project"): "project-client-tls",
    ("Job", "seeder"): "seeder-client-tls",
}
VERIFYING_SERVERS = ("iam", "iam-db", "task", "task-db", "project", "project-db")
ADMITTED_COMMON_NAMES = {
    "gateway-client-tls": "gateway-caller",
    "seeder-client-tls": "seeder-caller",
    "project-client-tls": "project-caller",
}


def pod_spec(documents: list[dict], kind: str, name: str) -> dict | None:
    for document in documents:
        if document.get("kind") == kind and (document.get("metadata") or {}).get("name") == name:
            return document["spec"]["template"]["spec"]
    return None


def admit_failures(documents: list[dict]) -> list[str]:
    """Why the seeder's sync would be refused at either hop's `admit`, or []. PURE."""
    failures = []
    for server in VERIFYING_SERVERS:
        spec = pod_spec(documents, "Deployment", server)
        env = {e["name"]: e.get("value") for c in (spec or {}).get("containers", []) for e in c.get("env", [])}
        if env.get("LISTEN_TLS_CLIENT_AUTH") != "required":
            failures.append(
                f"Deployment `{server}` renders LISTEN_TLS_CLIENT_AUTH {env.get('LISTEN_TLS_CLIENT_AUTH')!r}, "
                f"not \"required\", so it never reads a caller's leaf"
            )
    for (kind, name), secret in CALLER_LEAVES.items():
        spec = pod_spec(documents, kind, name)
        mounted = {v["secret"]["secretName"] for v in (spec or {}).get("volumes", []) if "secret" in v}
        if secret not in mounted:
            failures.append(f"{kind} `{name}` mounts no `{secret}`, so it presents no client leaf")
    issued = {str(d["spec"].get("secretName")): d["spec"].get("commonName") for d in certificates(documents)}
    for secret, common_name in ADMITTED_COMMON_NAMES.items():
        if issued.get(secret) != common_name:
            failures.append(f"`{secret}` is issued with common name {issued.get(secret)!r}, not `{common_name}`")
    return failures


def test_the_kind_example_renders_both_hops_of_the_seeders_sync_admitted(pinned: Path, tmp_path: Path) -> None:
    """THE OFFLINE PROOF (ADR-0881's shape) that the sync can pass `admit` end to end."""
    assert admit_failures(kind_render(pinned, kind_values(), tmp_path / "kind")) == []


@pytest.mark.parametrize(
    ("path", "value", "named"),
    [
        ("project.tls.clientAuth", "off", "Deployment `project` renders LISTEN_TLS_CLIENT_AUTH 'off'"),
        ("project-db.tls.clientAuth", "off", "Deployment `project-db` renders LISTEN_TLS_CLIENT_AUTH 'off'"),
    ],
    ids=["project-off", "project-db-off"],
)
def test_the_kind_example_back_at_the_old_posture_reddens_the_admit_gate(
    pinned: Path, tmp_path: Path, path: str, value: str, named: str
) -> None:
    """THE RED CASES: one hop back at `"off"` (the posture before ledger 1616), or
    `project`'s leaf unnamed. The `"off"` cases also drop that server's
    `clientCaSecret` and `clientCaSecretKey`, exactly the pre-1616 shape.
    """
    values_object = kind_values()
    *parents, leaf = path.split(".")
    node = values_object
    for key in parents:
        node = node[key]
    node[leaf] = value
    if value == "off":
        node.pop("clientCaSecret", None)
        node.pop("clientCaSecretKey", None)
    if path == "project.tls.clientAuth":
        # project 0.6.21 (project#187) refuses `off` while its NetworkPolicy is off, so
        # the pre-1616 posture renders only with the policy on (yaadgaar #1540).
        values_object["project"]["networkPolicy"] = {"enabled": True, "clients": ["gateway", "seeder"]}
    failures = admit_failures(kind_render(pinned, values_object, tmp_path / "kind-red"))
    assert any(named in failure for failure in failures), failures


def test_the_kind_example_without_projects_leaf_is_refused_at_render(pinned: Path, tmp_path: Path) -> None:
    """`project` naming no leaf while `project-db` requires one is refused by the
    parent itself (B-U6 PART 2), before the admit gate is ever reached.
    """
    values_object = kind_values()
    values_object["project"]["projectDb"]["tls"]["clientCertSecret"] = ""
    destination = tmp_path / "kind-no-project-leaf"
    destination.mkdir()
    result = example_render(pinned, values_object, destination)
    assert result.returncode != 0, result.stdout[:2000]
    assert "project.projectDb.tls.clientCertSecret" in result.stderr, result.stderr


@pytest.mark.parametrize(("kind", "name"), list(CALLER_LEAVES), ids=[name for _, name in CALLER_LEAVES])
def test_a_caller_with_its_leaf_unmounted_reddens_the_admit_gate(
    pinned: Path, tmp_path: Path, kind: str, name: str
) -> None:
    """THE MOUNT HALF'S RED CASES: the green render with one caller's leaf volume removed."""
    documents = kind_render(pinned, kind_values(), tmp_path / "kind")
    secret = CALLER_LEAVES[(kind, name)]
    spec = pod_spec(documents, kind, name)
    spec["volumes"] = [v for v in spec["volumes"] if (v.get("secret") or {}).get("secretName") != secret]
    assert admit_failures(documents) == [f"{kind} `{name}` mounts no `{secret}`, so it presents no client leaf"]


@pytest.mark.parametrize("secret", list(ADMITTED_COMMON_NAMES), ids=list(ADMITTED_COMMON_NAMES))
def test_a_renamed_caller_common_name_reddens_the_admit_gate(pinned: Path, tmp_path: Path, secret: str) -> None:
    """THE COMMON-NAME HALF'S RED CASES (yaadgaar 176): platform issues one caller leaf
    under another common name. The callee's constant (`gateway-caller`, `seeder-caller`,
    `project-caller`) then no longer matches the leaf, and the gate reads the RENDERED
    Certificate, not a literal, so it must name that secret.
    """
    documents = kind_render(pinned, kind_values(), tmp_path / "kind")
    issued = [d for d in certificates(documents) if d["spec"].get("secretName") == secret]
    assert len(issued) == 1, f"expected one Certificate for `{secret}`, found {len(issued)}"
    issued[0]["spec"]["commonName"] = "renamed-caller"
    expected = ADMITTED_COMMON_NAMES[secret]
    assert admit_failures(documents) == [f"`{secret}` is issued with common name 'renamed-caller', not `{expected}`"]


@pytest.mark.parametrize("secret", list(ADMITTED_COMMON_NAMES), ids=list(ADMITTED_COMMON_NAMES))
def test_a_renamed_caller_common_name_is_refused_at_render_by_the_pinned_parent(
    pinned: Path, tmp_path: Path, secret: str
) -> None:
    """A pin at or after chart#152 refuses the renamed leaf at render time (PART 1's CN
    check), earlier than the admit gate reads the rendered Certificate. This holds the
    refusal on its own, so a pin that stops refusing goes red here and not silently.
    """
    values_object = kind_values()
    leaves = values_object["platform"].setdefault("certificates", {}).setdefault("leaves", {})
    leaves.setdefault(secret, {})["commonName"] = "renamed-caller"
    (tmp_path / "kind").mkdir(parents=True, exist_ok=True)
    result = example_render(pinned, values_object, tmp_path / "kind")
    expected = ADMITTED_COMMON_NAMES[secret]
    assert result.returncode != 0, result.stdout
    assert "refuses to render" in result.stderr, result.stderr
    assert f'"{secret}"' in result.stderr and '"renamed-caller"' in result.stderr, result.stderr
    assert f'not "{expected}"' in result.stderr, result.stderr


def test_the_release_job_passes_the_release_app_for_the_argocd_nudge() -> None:
    """C7 of plans/auto-deploy-parent-chart.md (ADR-1004 item 5): `release`
    hands `ci-release.yaml` the release App, so its `argocd-pin-nudge` job can
    send `chart-published` to `yadgarhq/argocd`. EXACTLY the two names, each
    to its same-named secret: `secrets: inherit` would pass every organisation
    secret and grow silently (zizmor `secrets-inherit`).
    """
    jobs = yaml.safe_load(WORKFLOW.read_text())["jobs"]
    secrets = jobs["release"].get("secrets")
    assert secrets != "inherit", "`release` must name its secrets, not inherit them."
    assert secrets == {
        "RELEASE_APP_CLIENT_ID": "${{ secrets.RELEASE_APP_CLIENT_ID }}",
        "RELEASE_APP_PRIVATE_KEY": "${{ secrets.RELEASE_APP_PRIVATE_KEY }}",
    }, f"`release` passes {secrets!r}; the argocd nudge needs exactly the release App."


# ─── team access stage 7 (plans/team-access.md): the seeder reaches iam ─────────
#
# THE SEEDER DIALS iam FOR `SyncTeams` (team access stage 6), so iam's ingress
# NetworkPolicy must admit pods labelled `app: seeder` on 50052. iam's own chart
# reads `networkPolicy.clients`, default `[gateway]`; the parent and every
# adopter source set `[gateway, seeder]`. The policy is off by default
# (`networkPolicy.enabled`, D80's asymmetric-cost reason), so the test turns it on
# per render: the list must already be right for the adopter who turns it on.
IAM_INGRESS_POLICY = "iam-ingress"
SEEDER_SELECTOR = {"podSelector": {"matchLabels": {"app": "seeder"}}}


def adopter_value_sources() -> dict[str, dict]:
    """Every adopter source of values: the two values files and both parent examples."""
    sources = {
        "example/values.yaml": yaml.safe_load(ADOPTER_VALUES.read_text()),
        "chart/ci/values.yaml": yaml.safe_load(EXPLICIT_TLS.read_text()),
    }
    for name, document in parent_examples().items():
        sources[name] = document["spec"]["source"]["helm"]["valuesObject"]
    return sources


def iam_ingress_without_seeder(documents: list[dict]) -> list[str]:
    """Why the rendered iam ingress policy does not admit the seeder, or []. PURE."""
    policies = [
        d for d in documents
        if isinstance(d, dict) and d.get("kind") == "NetworkPolicy"
        and (d.get("metadata") or {}).get("name") == IAM_INGRESS_POLICY
    ]
    if len(policies) != 1:
        return [f"{len(policies)} NetworkPolicy objects named {IAM_INGRESS_POLICY}"]
    sources = [peer for rule in policies[0]["spec"].get("ingress") or [] for peer in rule.get("from") or []]
    if SEEDER_SELECTOR not in sources:
        return [f"{IAM_INGRESS_POLICY} admits {sources}, not {SEEDER_SELECTOR}"]
    return []


def render_iam_policy(tmp_path: Path, name: str, values: dict, *extra: str) -> list[dict]:
    source = tmp_path / (name.replace("/", "_") + ".yaml")
    source.write_text(yaml.safe_dump(with_placeholder_replaced(values)))
    return render(str(CHART), *API_VERSIONS, "-f", str(source), "--set", "iam.networkPolicy.enabled=true", *extra)


@pytest.mark.parametrize("name", sorted(adopter_value_sources()))
def test_red_02_iams_ingress_policy_admits_the_seeder_from_every_adopter_source(tmp_path: Path, name: str) -> None:
    documents = render_iam_policy(tmp_path, name, adopter_value_sources()[name])
    assert iam_ingress_without_seeder(documents) == []


def test_red_02_a_render_with_the_seeder_removed_from_iams_clients_fails_the_gate(tmp_path: Path) -> None:
    """THE RED CASE: the same render with `seeder` dropped from the list."""
    values = adopter_value_sources()["example/values.yaml"]
    documents = render_iam_policy(tmp_path, "no-seeder", values, "--set", "iam.networkPolicy.clients={gateway}")
    failures = iam_ingress_without_seeder(documents)
    assert len(failures) == 1 and "not {'podSelector'" in failures[0], failures


def test_red_02_every_adopter_source_states_the_seeder_among_iams_clients() -> None:
    """Stated in each source, not only inherited from the parent default (K1)."""
    sources = adopter_value_sources()
    # THE PARENT DEFAULT TOO: every source above overrides it, so no render test
    # reads it, and an adopter who leaves the key out gets exactly this list.
    sources["chart/values.yaml"] = yaml.safe_load((CHART / "values.yaml").read_text())
    stated = {name: value_at(values, "iam.networkPolicy.clients") for name, values in sources.items()}
    assert stated == {name: ["gateway", "seeder"] for name in stated}, stated


# NOTHING BROADER THAN THE SEEDER JOB ON 50052 (least privilege). The membership
# check above passes a policy that also admits a third client, another peer, or a
# second port; this pins the whole ingress, so any widening is red.
IAM_INGRESS_EXACT = [
    {
        "from": [{"podSelector": {"matchLabels": {"app": "gateway"}}}, SEEDER_SELECTOR],
        "ports": [{"port": 50052, "protocol": "TCP"}],
    }
]


def iam_ingress_rules(documents: list[dict]) -> list[dict]:
    """The `ingress` of the one `iam-ingress` policy. PURE."""
    (policy,) = [
        d for d in documents
        if isinstance(d, dict) and d.get("kind") == "NetworkPolicy"
        and (d.get("metadata") or {}).get("name") == IAM_INGRESS_POLICY
    ]
    return policy["spec"].get("ingress") or []


@pytest.mark.parametrize("name", sorted(adopter_value_sources()))
def test_iams_ingress_admits_exactly_the_gateway_and_the_seeder_on_50052(tmp_path: Path, name: str) -> None:
    documents = render_iam_policy(tmp_path, name, adopter_value_sources()[name])
    assert iam_ingress_rules(documents) == IAM_INGRESS_EXACT


def test_a_widened_iam_ingress_fails_the_exact_gate(tmp_path: Path) -> None:
    """THE RED CASE: a third client beside the gateway and the seeder."""
    values = adopter_value_sources()["example/values.yaml"]
    widened = "iam.networkPolicy.clients={gateway,seeder,ns}"
    documents = render_iam_policy(tmp_path, "widened", values, "--set", widened)
    assert iam_ingress_rules(documents) != IAM_INGRESS_EXACT


# ─── team access stage 7 red 1 and the iam authority (seeder 0.2.2) ─────────────
#
# The stage 6 seeder chart passes through the parent unchanged: the parent's
# schema leaves `seeder` open, so the seeder chart's own rules decide. These two
# tests prove that through the parent, from the adopter's example values.
ADMIN_UUID = "0192f3c4-aaaa-7bbb-8ccc-0123456789ab"
ADMIN_READ_WRITE = {"team": "administrators", "level": "readWrite"}


def example_with_registry(**changes: object) -> dict:
    """`example/values.yaml` with its `seeder.registry` changed. PURE but for the read."""
    values = yaml.safe_load(ADOPTER_VALUES.read_text())
    registry = values["seeder"]["registry"]
    for key, value in changes.items():
        registry[key] = value
    return values


def render_values(tmp_path: Path, name: str, values: dict) -> subprocess.CompletedProcess:
    source = tmp_path / f"{name}.yaml"
    source.write_text(yaml.safe_dump(values))
    return helm("template", "yadgar", str(CHART), *API_VERSIONS, "-f", str(source))


def test_red_01_a_parent_values_file_with_no_teams_is_refused(tmp_path: Path) -> None:
    """A DECLARATION WITHOUT `teams` IS REFUSED THROUGH THE PARENT.

    The example declares `teams` since stage 9b item 6, so the red case removes
    it and keeps the root's `administrators` grant. Seeder 0.2.2 refuses the
    grant with no team (the transition rule); seeder#11 refuses the missing
    teams outright. Both messages hold `registry.teams is absent or empty`."""
    values = example_with_registry()
    del values["seeder"]["registry"]["teams"]
    assert values["seeder"]["registry"]["roots"][0]["grants"] == [ADMIN_READ_WRITE]
    result = render_values(tmp_path, "grants-no-teams", values)
    assert result.returncode != 0, "a grant with no `teams` rendered"
    assert "registry.teams is absent or empty" in result.stderr, result.stderr


def test_the_parent_defaults_the_seeders_iam_authority_to_iam_tls() -> None:
    """`platform` mints `iam-tls`, as it mints `project-tls`, so the parent names it."""
    values = yaml.safe_load((CHART / "values.yaml").read_text())
    assert value_at(values, "seeder.iam.tls.caSecret") == "iam-tls"


def test_teams_declared_through_the_parent_render_and_mount_iam_tls(tmp_path: Path) -> None:
    """With teams declared and no `iam.tls.caSecret` stated, the parent default lets
    the render through and the Job mounts `iam-tls`. Without the default the seeder
    chart refuses (`iam.tls.caSecret` has no default there, ADR-0854)."""
    values = example_with_registry(
        teams=[{"name": "administrators", "members": [ADMIN_UUID]}],
        allowMassRevoke=False,
    )
    values["seeder"]["registry"]["roots"][0]["grants"] = [ADMIN_READ_WRITE]
    # The example states the name too (K1); drop it, so only the default is read.
    del values["seeder"]["iam"]
    result = render_values(tmp_path, "teams", values)
    assert result.returncode == 0, result.stderr
    documents = [d for d in yaml.safe_load_all(result.stdout) if isinstance(d, dict) and d.get("apiVersion")]
    secrets = {
        (v.get("secret") or {}).get("secretName") for v in pod_spec(documents, "Job", "seeder").get("volumes") or []
    }
    assert "iam-tls" in secrets, secrets


# ─── tag's availability defaults match the -db charts' (ADR-1795, OR7) ───────
#
# ADR-1644 rules that `tag` needs the same availability targets as the `-db`
# tiers, and ADR-1795 (OR7, option a) rules that tag P6 checks it: "P6 checks
# that the tag chart's availability defaults match the -db charts". Read off the
# VENDORED charts this parent pins, so a later pin that moves one side reddens
# here. The rendered PodDisruptionBudget is compared too: a template that set
# `minAvailable` where the `-db` charts set `maxUnavailable` would keep every
# value equal and still change what a drain may take.
AVAILABILITY_KEYS = (
    ("replicaCount",),
    ("autoscaling", "minReplicas"),
    ("autoscaling", "maxReplicas"),
    ("rollingUpdate", "maxUnavailable"),
    ("rollingUpdate", "maxSurge"),
    ("topologySpread", "enabled"),
    ("topologySpread", "maxSkew"),
    ("topologySpread", "whenUnsatisfiable"),
    ("topologySpread", "topologyKey"),
)
DB_CHARTS = ("agent-prompt-db", "audit-db", "block-db", "heat-db", "iam-db", "memory-db", "project-db", "queue-db", "tag-db", "task-db")


def vendored_values(module: str) -> dict:
    import tarfile

    tarballs = sorted((CHART / "charts").glob(f"{module}-[0-9]*.tgz"))
    assert len(tarballs) == 1, (module, tarballs)
    with tarfile.open(tarballs[0], "r:gz") as archive:
        return yaml.safe_load(archive.extractfile(f"{module}/values.yaml").read())


def availability_of(values: dict) -> dict[str, object]:
    found = {}
    for path in AVAILABILITY_KEYS:
        node: object = values
        for step in path:
            node = node.get(step) if isinstance(node, dict) else None
        found[".".join(path)] = node
    return found


def pdb_spec(documents: list[dict], name: str) -> dict:
    found = [d for d in documents if d["kind"] == "PodDisruptionBudget" and d["metadata"]["name"] == name]
    assert len(found) == 1, (name, len(found))
    spec = dict(found[0]["spec"])
    spec.pop("selector", None)
    return spec


def test_tags_availability_defaults_match_every_db_chart(adopter: list[dict]) -> None:
    tag = availability_of(vendored_values("tag"))
    assert None not in tag.values(), tag
    for module in DB_CHARTS:
        assert availability_of(vendored_values(module)) == tag, module
        assert pdb_spec(adopter, module) == pdb_spec(adopter, "tag"), module


def test_a_tag_default_that_drifts_from_the_db_charts_is_named() -> None:
    """THE RED CASE: one replica fewer in `tag` no longer equals the `-db` charts'."""
    drifted = availability_of(merged(vendored_values("tag"), {"replicaCount": 1}))
    assert drifted != availability_of(vendored_values("tag-db")), drifted


def test_a_tag_pdb_that_drifts_from_the_db_charts_is_named(adopter: list[dict]) -> None:
    """THE RED CASE for the PodDisruptionBudget half: `minAvailable` where the `-db` charts set none."""
    drifted = json.loads(json.dumps(adopter))
    pdb = next(d for d in drifted if d["kind"] == "PodDisruptionBudget" and d["metadata"]["name"] == "tag")
    pdb["spec"] = {**{k: v for k, v in pdb["spec"].items() if k != "maxUnavailable"}, "minAvailable": 1}
    assert pdb_spec(drifted, "tag") != pdb_spec(adopter, "tag-db"), pdb_spec(drifted, "tag")


# ─── the -db → MariaDB hops verify the engine's identity (yaadgaar #185) ───────

# THE THREE MODULES WHOSE ENGINE THE MARIADB OPERATOR ISSUES A CERTIFICATE FOR.
# Each `-db` chart dials `database.host` (`<module>-mariadb`), a SAN of the
# operator's `<module>-mariadb-server-cert` (read-only check on kind-yadgar,
# 2027-01-01: SANs `<host>`, `<host>.yadgar`, `<host>.yadgar.svc`,
# `<host>.yadgar.svc.cluster.local`, the -primary/-secondary and
# `*.<host>-internal` forms, and `localhost`). The CA it is checked against is
# the operator's `<host>-ca-bundle` Secret, key `ca.crt`.
MARIADB_VERIFIED_MODULES = ("iam-db", "task-db", "project-db")
VERIFIED_MODE = "verify-identity"


def engine_ca_failures(documents: list[dict], module: str) -> list[str]:
    """What the `-db` Deployment says about its engine's identity, as failures. PURE."""
    found = [d for d in documents if d["kind"] == "Deployment" and d["metadata"]["name"] == module]
    if len(found) != 1:
        return [f"{module}: expected one Deployment, found {len(found)}"]
    pod = found[0]["spec"]["template"]["spec"]
    env = {
        e["name"]: e.get("value")
        for c in pod["containers"]
        for e in c.get("env", [])
        if "value" in e
    }
    host = f"{module}-mariadb"
    failures = []
    if env.get("DB_SSL_MODE") != VERIFIED_MODE:
        failures.append(f"{module}: DB_SSL_MODE is {env.get('DB_SSL_MODE')!r}, want {VERIFIED_MODE!r}")
    if env.get("DB_HOST") != host:
        failures.append(f"{module}: DB_HOST is {env.get('DB_HOST')!r}, want the server certificate SAN {host!r}")
    if not env.get("DB_SSL_CA_FILE"):
        failures.append(f"{module}: DB_SSL_CA_FILE is not set, so the mode checks public roots only")
    mounted = [
        v["secret"]
        for v in pod.get("volumes", [])
        if v.get("secret", {}).get("secretName") == f"{host}-ca-bundle"
    ]
    if not mounted:
        failures.append(f"{module}: no volume mounts the Secret {host}-ca-bundle")
    elif [i["key"] for s in mounted for i in s.get("items", [])] != ["ca.crt"]:
        failures.append(f"{module}: the {host}-ca-bundle volume does not select the key ca.crt")
    return failures


def test_the_default_render_verifies_every_mariadb_engine(adopter: list[dict]) -> None:
    for documents in (adopter, render(str(CHART), *API_VERSIONS, "-f", str(EXPLICIT_TLS))):
        for module in MARIADB_VERIFIED_MODULES:
            assert engine_ca_failures(documents, module) == [], module


@pytest.mark.parametrize("source", ["example/application.yaml", "example/kind/application.yaml"])
def test_the_parent_examples_never_weaken_the_verified_engine_hop(source: str) -> None:
    """The examples inherit the defaults; a `database` block they state must not loosen them."""
    values = application(REPO / source)["spec"]["source"]["helm"]["valuesObject"]
    for module in MARIADB_VERIFIED_MODULES:
        database = (values.get(module) or {}).get("database") or {}
        assert database.get("sslMode", VERIFIED_MODE) == VERIFIED_MODE, (source, module)
        assert database.get("sslCaSecret", f"{module}-mariadb-ca-bundle") == f"{module}-mariadb-ca-bundle", (source, module)


def test_a_verify_ca_mode_reddens_the_engine_gate(adopter: list[dict]) -> None:
    """THE RED CASE: `verify-ca` (which the binary refuses at boot) is named."""
    drifted = json.loads(json.dumps(adopter))
    deployment = next(d for d in drifted if d["kind"] == "Deployment" and d["metadata"]["name"] == "task-db")
    for container in deployment["spec"]["template"]["spec"]["containers"]:
        for variable in container.get("env", []):
            if variable["name"] == "DB_SSL_MODE":
                variable["value"] = "verify-ca"
    assert engine_ca_failures(drifted, "task-db") != []


def test_a_wrong_ca_secret_name_reddens_the_engine_gate(adopter: list[dict]) -> None:
    """THE RED CASE: a volume naming another Secret is named."""
    drifted = json.loads(json.dumps(adopter))
    deployment = next(d for d in drifted if d["kind"] == "Deployment" and d["metadata"]["name"] == "iam-db")
    for volume in deployment["spec"]["template"]["spec"]["volumes"]:
        if volume.get("secret", {}).get("secretName") == "iam-db-mariadb-ca-bundle":
            volume["secret"]["secretName"] = "iam-db-mariadb-ca"
    assert engine_ca_failures(drifted, "iam-db") != []
