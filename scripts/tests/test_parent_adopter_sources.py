"""WHAT EVERY ADOPTER SOURCE STATES: THE TLS, DIAL, POSTURE AND SEEDER-REGISTRY KEYS.

MOVED VERBATIM from the end of section 10 of `test_parent_chart.py` (yaadgaar
#1529, option 1): that file sat at the 500 KB limit of the
`check-added-large-files` hook. Nothing here changed but the module the tests
live in; the helpers and the key lists come from `test_parent_chart.py`, as in
`test_parent_admit_and_engine.py`.
"""

from __future__ import annotations

import json
import pytest
import re
import yaml
from pathlib import Path

from test_parent_chart import (
    _ABSENT,
    ADOPTER_VALUES,
    API_VERSIONS,
    CHART,
    CI_ADMINISTRATOR,
    COMMITTED_ADOPTER_VALUES,
    copied,
    EXPLICIT_TLS,
    HEAT_DECAY_KEYS,
    HEAT_DIAL_KEYS,
    helm,
    MTLS_POSTURE_KEYS,
    NATS_VALKEY_TLS_KEYS,
    overlay,
    parent_examples,
    PLACEHOLDER_ADMINISTRATOR,
    TLS_CLIENT_AUTH_KEYS,
    value_at,
)


def test_heats_heat_db_dial_is_on_in_every_adopter_source() -> None:
    """Background P13, K-8's contract step: `heat.heatDb.enabled` is the adopter's
    (`HEAT_DIAL_KEYS`), and every adopter source states it `true`, as
    `yadgarhq/argocd` does. The parent ships `heat-db`, so heat dials it."""
    sources = {
        "example/values.yaml": yaml.safe_load(ADOPTER_VALUES.read_text()),
        "chart/ci/values.yaml": yaml.safe_load(EXPLICIT_TLS.read_text()),
    }
    for name, document in parent_examples().items():
        sources[name] = document["spec"]["source"]["helm"]["valuesObject"]
    stated = {name: {key: value_at(values, key) for key in HEAT_DIAL_KEYS} for name, values in sources.items()}
    assert stated == {name: {"heat.heatDb.enabled": True} for name in sources}, stated


def test_heats_decay_factor_is_stated_in_every_adopter_source() -> None:
    """yaadgaar #1335 step 2, K-8's contract step: `heat.decay.factor` is the
    adopter's (`HEAT_DECAY_KEYS`), and every adopter source states the estate's
    0.988, as `yadgarhq/argocd` does since argocd#379."""
    sources = {
        "example/values.yaml": yaml.safe_load(ADOPTER_VALUES.read_text()),
        "chart/ci/values.yaml": yaml.safe_load(EXPLICIT_TLS.read_text()),
    }
    for name, document in parent_examples().items():
        sources[name] = document["spec"]["source"]["helm"]["valuesObject"]
    stated = {name: {key: value_at(values, key) for key in HEAT_DECAY_KEYS} for name, values in sources.items()}
    assert stated == {name: {"heat.decay.factor": 0.988} for name in sources}, stated


def nats_valkey_tls_keys_of(values: dict) -> dict[str, object]:
    """Every one of the NATS/valkey TLS keys `values` states, by path, with its value. PURE."""
    return {path: value_at(values, path) for path in NATS_VALKEY_TLS_KEYS if value_at(values, path) is not _ABSENT}


def test_the_nats_and_valkey_tls_keys_agree_across_every_adopter_source() -> None:
    """B-P2, K-8's "fixture" step (ADR-0857): the same NATS and valkey TLS
    keys are PRESENT, and agree on the same value, wherever an adopter reads
    them from — `example/values.yaml`, both parent examples' `valuesObject`,
    and `chart/ci/values.yaml`. The twin of
    `test_the_tls_switches_agree_across_every_adopter_source`, for the
    keys first declared in `platform` 0.1.36, `gateway` 0.10.1 and `iam` 0.9.1,
    after that gate was written.

    CHECKS PRESENCE AND AGREEMENT ONLY, not that the stated value is the one
    the binary enforces — there is no binary enforcement yet to check. Today
    every value here is guarded by the child charts' own EXPAND refusals
    (`platform`'s render check, gateway/iam's `deployment.yaml` guards): each
    one refuses any value but the off posture. That guard, not this test, is
    what keeps a values file from looking encrypted while nothing renders. It
    lifts chart by chart as B-N2 / B-V2 / B-N3 / B-V3 land their CONTRACT
    step, at which point a value other than the off posture becomes possible
    again, read by a binary that actually enforces it.
    """
    sources = {
        "example/values.yaml": yaml.safe_load(ADOPTER_VALUES.read_text()),
        "chart/ci/values.yaml": yaml.safe_load(EXPLICIT_TLS.read_text()),
    }
    for name, document in parent_examples().items():
        sources[name] = document["spec"]["source"]["helm"]["valuesObject"]
    stated = {name: nats_valkey_tls_keys_of(values) for name, values in sources.items()}
    missing = {name: sorted(NATS_VALKEY_TLS_KEYS - switches.keys()) for name, switches in stated.items()}
    assert missing == {name: [] for name in sources}, missing
    assert len({frozenset(switches.items()) for switches in stated.values()}) == 1, stated


def tls_client_auth_keys_of(values: dict) -> dict[str, object]:
    """Every one of the `tls.clientAuth` keys `values` states, by path, with its value. PURE."""
    return {path: value_at(values, path) for path in TLS_CLIENT_AUTH_KEYS if value_at(values, path) is not _ABSENT}


def test_the_tls_client_auth_keys_agree_across_every_adopter_source() -> None:
    """B-P1, K-8's "fixture" step for `tls.clientAuth` (ledger 925): the same
    `tls.clientAuth` keys — one per gRPC server (iam, iam-db, task, task-db,
    project, project-db, then each later pair) — are PRESENT in all four adopter sources, and agree on
    `"required"` across the three examples (`example/values.yaml` and both
    parent examples' `valuesObject`), while `chart/ci/values.yaml` holds
    `CI_EXPECTED_CLIENT_AUTH` (`CI_ONLY_POSTURE_REASON`, ledger 1616, K1). The twin of
    `test_the_tls_switches_agree_across_every_adopter_source`, for the
    key first declared in `iam` 0.9.2 / `iam-db` 0.9.0 / `task` 0.6.1 /
    `task-db` 0.8.1 / `project` 0.2.1 / `project-db` 0.5.1 (the B-U5E expand).

    ASSERTS `str`, NOT JUST PRESENCE AND AGREEMENT: `yaml.safe_load` resolves
    YAML 1.1, so a value that loses its quotes (`clientAuth: off` rather than
    `clientAuth: "off"`) parses as the bool `False` rather than the string
    `"off"` — the exact regression B-U5E's convention names. A bare `False`
    still agrees with five other bare `False`s, so presence-and-agreement
    alone would not catch it; the `str` check does.
    """
    sources = {
        "example/values.yaml": yaml.safe_load(ADOPTER_VALUES.read_text()),
        "chart/ci/values.yaml": yaml.safe_load(EXPLICIT_TLS.read_text()),
    }
    for name, document in parent_examples().items():
        sources[name] = document["spec"]["source"]["helm"]["valuesObject"]
    stated = {name: tls_client_auth_keys_of(values) for name, values in sources.items()}
    missing = {name: sorted(TLS_CLIENT_AUTH_KEYS - switches.keys()) for name, switches in stated.items()}
    assert missing == {name: [] for name in sources}, missing
    not_quoted_strings = {
        name: sorted(path for path, value in switches.items() if not isinstance(value, str))
        for name, switches in stated.items()
    }
    assert not_quoted_strings == {name: [] for name in sources}, not_quoted_strings
    # LEDGER 1616 SPLITS THE AGREEMENT IN TWO, AND THE SPLIT IS FORCED. The
    # examples hold every key at `"required"`; `chart/ci/values.yaml` holds the
    # servers that still refuse a verifying `clientAuth` over a cleartext listener
    # at `"off"` (`CI_ONLY_POSTURE_REASON`), and iam, iam-db, task, project and tag
    # at `"required"`, because they ignore the mode with TLS off (K1, #1497).
    examples = {name: switches for name, switches in stated.items() if name != "chart/ci/values.yaml"}
    assert len({frozenset(switches.items()) for switches in examples.values()}) == 1, examples
    assert stated["chart/ci/values.yaml"] == CI_EXPECTED_CLIENT_AUTH, stated["chart/ci/values.yaml"]


def mtls_posture_keys_of(values: dict) -> dict[str, object]:
    """Every one of `MTLS_POSTURE_KEYS` `values` states, by path, with its value. PURE."""
    return {path: value_at(values, path) for path in MTLS_POSTURE_KEYS if value_at(values, path) is not _ABSENT}


# WHY `chart/ci/values.yaml` IS NOT A POSTURE SOURCE (ledger 1616). The shared
# D80 gate (`d80_portability.py` in `yadgarhq/actions`) renders the chart over
# that file with every `enabled` key set false, `tls.enabled` included, and every
# server refuses `clientAuth: "required"` over a cleartext listener. Measured on
# this PR's first CI run: `ci / portability` failed at
# `task/templates/render-checks.yaml:280`. So that file keeps those servers at
# `"off"` and states none of their `MTLS_POSTURE_KEYS`; the posture moves no
# object, so K1 and `parent_example_failures` still compare equal object sets.
#
# `iam`, `iam-db`, `task`, `project` AND `tag` ARE THE EXCEPTION (K1, ledger
# 1629, ADR-0972, ADR-0975; yaadgaar #1497, ADR-1918). From iam 0.13.0, iam-db
# 0.11.0, task 0.8.70, project 0.6.20 and tag 0.2.4, with TLS off (D80's flip)
# each ignores the mode, and the parent's no-presenter clause for each is
# skipped (ADR-0974). So that file holds them at `"required"` with the
# example's authority, and names their callers' client leaves (B-U6 PART 2).
CI_ONLY_POSTURE_REASON = "D80 renders chart/ci/values.yaml with every tls.enabled false"

# THE `clientAuth` EACH SERVER HOLDS IN `chart/ci/values.yaml`: `"required"` for
# the five above, `"off"` for the ones that refuse a verifying mode over a
# cleartext listener.
CI_EXPECTED_CLIENT_AUTH = {
    "iam.tls.clientAuth": "required",
    "iam-db.tls.clientAuth": "required",
    "task.tls.clientAuth": "required",
    "task-db.tls.clientAuth": "off",
    "project.tls.clientAuth": "required",
    "project-db.tls.clientAuth": "off",
    "tag.tls.clientAuth": "required",
    "tag-db.tls.clientAuth": "off",
    "memory.tls.clientAuth": "off",
    "memory-db.tls.clientAuth": "off",
    "agent-prompt.tls.clientAuth": "off",
    "agent-prompt-db.tls.clientAuth": "off",
    "block.tls.clientAuth": "off",
    "block-db.tls.clientAuth": "off",
    "audit.tls.clientAuth": "off",
    "audit-db.tls.clientAuth": "off",
    "heat.tls.clientAuth": "off",
    "heat-db.tls.clientAuth": "off",
}
assert CI_EXPECTED_CLIENT_AUTH.keys() == TLS_CLIENT_AUTH_KEYS, sorted(CI_EXPECTED_CLIENT_AUTH)

# THE `MTLS_POSTURE_KEYS` `chart/ci/values.yaml` MUST STATE, at the example's
# value: the five servers' authority and their callers' leaves (memory: tag).
# Every other posture key stays unstated there (nothing reads it at `"off"`).
CI_REQUIRED_POSTURE_KEYS = {
    *(f"{m}.tls.clientCaSecret{k}" for m in ("iam", "iam-db", "task", "project", "tag") for k in ("", "Key")),
    "gateway.clientCertificate.secret",
    "iam.iamDb.tls.clientCertSecret",
    "memory.tag.tls.clientCertSecret",
}
assert CI_REQUIRED_POSTURE_KEYS <= MTLS_POSTURE_KEYS, sorted(CI_REQUIRED_POSTURE_KEYS - MTLS_POSTURE_KEYS)


def posture_sources() -> dict[str, dict]:
    """The adopter sources that carry the ledger-1616 posture: every one but `chart/ci/values.yaml`."""
    sources = {"example/values.yaml": yaml.safe_load(ADOPTER_VALUES.read_text())}
    for name, document in parent_examples().items():
        sources[name] = document["spec"]["source"]["helm"]["valuesObject"]
    return sources


def ci_posture_failures(values: dict) -> list[str]:
    """Why `chart/ci/values.yaml` would fail D80's all-off render, K1's refusal
    of `"off"`, or the parent's no-presenter clause on the posture, or []. PURE."""
    example = yaml.safe_load(ADOPTER_VALUES.read_text())
    failures = [
        f"`{path}` is {value_at(values, path)!r}, not {expected!r} ({CI_ONLY_POSTURE_REASON}; K1)"
        for path, expected in sorted(CI_EXPECTED_CLIENT_AUTH.items())
        if value_at(values, path) != expected
    ]
    failures += [
        f"`{path}` is {value_at(values, path)!r}, not the example's {value_at(example, path)!r} (K1, B-U6 PART 2)"
        for path in sorted(CI_REQUIRED_POSTURE_KEYS)
        if value_at(values, path) != value_at(example, path)
    ]
    failures += [
        f"`{path}` is stated; with `clientAuth` \"off\" nothing reads it ({CI_ONLY_POSTURE_REASON})"
        for path in sorted(mtls_posture_keys_of(values).keys() - CI_REQUIRED_POSTURE_KEYS)
    ]
    return failures


def set_at(values: dict, path: str, value: object) -> None:
    """Set the dotted `path` in `values` to `value`, creating parents. MUTATES `values`."""
    *parents, leaf = path.split(".")
    node = values
    for key in parents:
        node = node.setdefault(key, {})
    node[leaf] = value


def test_the_ci_values_hold_the_k1_posture_and_keep_the_others_off_for_d80() -> None:
    assert ci_posture_failures(yaml.safe_load(EXPLICIT_TLS.read_text())) == []


def test_the_example_posture_in_the_ci_values_reddens_the_d80_gate() -> None:
    """THE RED CASE: `chart/ci/values.yaml` given `example/values.yaml`'s posture.
    The `"off"` servers go `"required"` and their posture keys appear."""
    values = copied(yaml.safe_load(EXPLICIT_TLS.read_text()))
    example = yaml.safe_load(ADOPTER_VALUES.read_text())
    for path in sorted(TLS_CLIENT_AUTH_KEYS | MTLS_POSTURE_KEYS):
        set_at(values, path, value_at(example, path))
    failures = ci_posture_failures(values)
    off_servers = [path for path, mode in CI_EXPECTED_CLIENT_AUTH.items() if mode == "off"]
    assert len(failures) == len(off_servers) + len(MTLS_POSTURE_KEYS - CI_REQUIRED_POSTURE_KEYS), failures


def test_iam_and_iam_db_back_at_off_in_the_ci_values_redden_the_gate() -> None:
    """THE RED CASE for K1: `iam` and `iam-db` back at `"off"` with their
    authority and caller leaves dropped, the posture of chart#55."""
    values = copied(yaml.safe_load(EXPLICIT_TLS.read_text()))
    set_at(values, "iam.tls.clientAuth", "off")
    set_at(values, "iam-db.tls.clientAuth", "off")
    for path in CI_REQUIRED_POSTURE_KEYS:
        *parents, leaf = path.split(".")
        node = values
        for key in parents:
            node = node[key]
        del node[leaf]
    failures = ci_posture_failures(values)
    assert len(failures) == 2 + len(CI_REQUIRED_POSTURE_KEYS), failures


def test_iam_back_at_off_over_tls_in_the_ci_values_is_refused_by_the_pinned_module(tmp_path: Path) -> None:
    """THE RENDER RED CASE for K1: the pinned iam (>= 0.13.0) refuses
    `clientAuth: "off"` while its own TLS is on, so `chart/ci/values.yaml` cannot
    go back to chart#55's mode with TLS on. Renders red against the real pin."""
    values = overlay(tmp_path / "iam-off.yaml", 'iam:\n  tls:\n    clientAuth: "off"\n')
    result = helm("template", "yadgar", str(CHART), *API_VERSIONS, "-f", str(EXPLICIT_TLS), "-f", str(values))
    assert result.returncode != 0, result.stdout
    assert 'iam: tls.clientAuth is "off", which iam refuses while tls.enabled is true' in result.stderr, result.stderr


def test_the_mtls_posture_keys_agree_across_every_adopter_source() -> None:
    """ledger 1616: the sixteen authority and client-leaf keys are PRESENT and the
    SAME in `example/values.yaml` and both parent examples, the twin of the
    `clientAuth` gate above for the keys `"required"` needs. `chart/ci/values.yaml`
    is excluded by `CI_ONLY_POSTURE_REASON` and gated on its own above.
    """
    sources = {"example/values.yaml": yaml.safe_load(ADOPTER_VALUES.read_text())}
    for name, document in parent_examples().items():
        sources[name] = document["spec"]["source"]["helm"]["valuesObject"]
    stated = {name: mtls_posture_keys_of(values) for name, values in sources.items()}
    missing = {name: sorted(MTLS_POSTURE_KEYS - keys.keys()) for name, keys in stated.items()}
    assert missing == {name: [] for name in sources}, missing
    assert len({frozenset(keys.items()) for keys in stated.values()}) == 1, stated


def test_every_adopter_source_states_every_grpc_server_at_required() -> None:
    """ledger 1616: `"required"`, not merely agreeing. Six `"off"` would agree too, and
    under `"off"` the seeder's sync is refused at `project`'s `admit`.
    """
    sources = posture_sources()
    not_required = {
        name: sorted(path for path in TLS_CLIENT_AUTH_KEYS if value_at(values, path) != "required")
        for name, values in sources.items()
    }
    assert not_required == {name: [] for name in sources}, not_required


def seeder_registries_by_source() -> dict[str, object]:
    """`seeder.registry` as each adopter source COMMITS it, `_ABSENT` where it does not."""
    sources = {
        "example/values.yaml": yaml.safe_load(COMMITTED_ADOPTER_VALUES.read_text()),
        "chart/ci/values.yaml": yaml.safe_load(EXPLICIT_TLS.read_text()),
    }
    for name, document in parent_examples().items():
        sources[name] = document["spec"]["source"]["helm"]["valuesObject"]
    return {name: value_at(values, "seeder.registry") for name, values in sources.items()}


# WHO DECLARES `teams`, AND WITH WHICH `administrators` MEMBER (team access stage
# 9b item 6). The two adopter examples and the kind example carry the placeholder
# an adopter replaces; the ci file carries a fixed test uuid. `bootstrap/kind-up.sh`
# replaces the kind example's placeholder per install with the uuid it mints
# (stage 9b item 3) and never edits the committed file.
KIND_EXAMPLE = "example/kind/application.yaml"
ADMINISTRATORS_BY_SOURCE = {
    "example/values.yaml": [PLACEHOLDER_ADMINISTRATOR],
    "example/application.yaml": [PLACEHOLDER_ADMINISTRATOR],
    KIND_EXAMPLE: [PLACEHOLDER_ADMINISTRATOR],
    "chart/ci/values.yaml": [CI_ADMINISTRATOR],
}
TEAM_KEYS = ("teams", "allowMassRevoke")
UUIDV7 = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-7[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$")


def without_teams(registry: dict) -> dict:
    """`registry` with `teams`, `allowMassRevoke` and every row's `grants` removed. PURE."""
    stripped = {key: value for key, value in registry.items() if key not in TEAM_KEYS}
    for key in ("roots", "projects"):
        if isinstance(stripped.get(key), list):
            stripped[key] = [
                {k: v for k, v in row.items() if k != "grants"} if isinstance(row, dict) else row
                for row in stripped[key]
            ]
    return stripped


def administrators_of(registry: dict) -> object:
    """The `administrators` members `registry` declares, `_ABSENT` without the team. PURE."""
    teams = [t for t in registry.get("teams") or [] if isinstance(t, dict) and t.get("name") == "administrators"]
    return teams[0].get("members") if len(teams) == 1 else _ABSENT


def team_part(registry: dict) -> dict:
    """What `without_teams` sets aside, with the `administrators` members replaced
    by one marker: `teams`, `allowMassRevoke`, and each row's `grants` by position. PURE."""
    teams = copied({"teams": registry.get("teams") or []})["teams"]
    for team in teams:
        if isinstance(team, dict) and team.get("name") == "administrators":
            team["members"] = ["<administrator>"]
    return {
        "teams": teams,
        "allowMassRevoke": registry.get("allowMassRevoke"),
        **{key: [row.get("grants") for row in registry.get(key) or [] if isinstance(row, dict)] for key in ("roots", "projects")},
    }


def registry_disagreements(registries: dict[str, object]) -> list[str]:
    """Every source missing `seeder.registry`, and every way two sources disagree. PURE.

    1. Every source states the same registry once `teams`, `allowMassRevoke` and
       the rows' `grants` are set aside.
    2. Every source states the same `teams`, grants and `allowMassRevoke` too,
       `administrators` members aside.
    3. Each of those states exactly its `ADMINISTRATORS_BY_SOURCE` members.
    """
    failures = [f"`{name}` states no `seeder.registry`" for name, value in registries.items() if value is _ABSENT]
    stated = {name: value for name, value in registries.items() if value is not _ABSENT}
    if len({json.dumps(without_teams(value), sort_keys=True) for value in stated.values()}) > 1:
        failures.append(f"the sources state different registries: {stated}")
    declaring = stated
    if len({json.dumps(team_part(value), sort_keys=True) for value in declaring.values()}) > 1:
        failures.append(f"the sources state different teams or grants: {declaring}")
    for name, value in declaring.items():
        members = administrators_of(value)
        expected = ADMINISTRATORS_BY_SOURCE.get(name)
        if members != expected:
            failures.append(
                f"`{name}` declares `administrators` members {'none' if members is _ABSENT else members}, not {expected}"
            )
    return failures


def test_the_ci_administrator_is_a_lowercase_canonical_uuidv7_and_the_placeholder_is_not() -> None:
    assert UUIDV7.match(CI_ADMINISTRATOR), CI_ADMINISTRATOR
    assert not UUIDV7.match(PLACEHOLDER_ADMINISTRATOR), PLACEHOLDER_ADMINISTRATOR


def test_the_seeder_registry_agrees_across_every_adopter_source() -> None:
    """ADR-0857's FIXTURE STEP: one placeholder `seeder.registry`, PRESENT and the
    SAME, in `example/values.yaml`, `chart/ci/values.yaml` and both parent examples.

    THE CHAIN THAT FORCES ALL FOUR. The kind example must declare it so a cold
    install seeds (plans/the-d35-seeder.md stage 8). `parent_example_failures`
    then holds each parent example's object set equal to the pinned parent over
    `chart/ci/values.yaml`, which forces the ci file and `example/application.yaml`;
    K1 holds the ci render equal to `example/values.yaml`'s, which forces that
    one. Object identity alone cannot see two registries that differ in content,
    so this gate compares the declarations themselves.

    AMENDED FOR TEAM ACCESS STAGE 9b ITEM 6. `teams` differs by source on
    purpose: the placeholder administrator in the two adopter examples and the
    kind example, a fixed test uuid in the ci file (`registry_disagreements`
    says which part each must agree on). Stage 12's tightened seeder refuses a
    declaration without `teams`, so every source must carry them before that pin.
    """
    assert registry_disagreements(seeder_registries_by_source()) == []


def test_a_source_that_drops_or_changes_the_registry_reddens_the_agreement_gate() -> None:
    """THE RED CASE: one source without the block, and one stating another root."""
    registries = seeder_registries_by_source()
    dropped = dict(registries, **{"example/kind/application.yaml": _ABSENT})
    assert registry_disagreements(dropped) == ["`example/kind/application.yaml` states no `seeder.registry`"]
    changed = copied(registries["chart/ci/values.yaml"])
    changed["roots"][0]["path"] = "other"
    failures = registry_disagreements(dict(registries, **{"chart/ci/values.yaml": changed}))
    assert len(failures) == 1 and "different registries" in failures[0], failures


def test_a_source_that_drops_or_changes_its_teams_reddens_the_agreement_gate() -> None:
    """THE RED CASES FOR STAGE 9b ITEM 6, one per rule of `registry_disagreements`."""
    registries = seeder_registries_by_source()

    no_teams = without_teams(registries["chart/ci/values.yaml"])
    failures = registry_disagreements(dict(registries, **{"chart/ci/values.yaml": no_teams}))
    assert any("different teams or grants" in f for f in failures), failures
    assert any("`chart/ci/values.yaml` declares `administrators` members none" in f for f in failures), failures

    replaced = copied(registries["example/application.yaml"])
    replaced["teams"][0]["members"] = [CI_ADMINISTRATOR]
    failures = registry_disagreements(dict(registries, **{"example/application.yaml": replaced}))
    assert failures == [
        f"`example/application.yaml` declares `administrators` members {[CI_ADMINISTRATOR]}, not {[PLACEHOLDER_ADMINISTRATOR]}"
    ], failures

    revoking = copied(registries["example/values.yaml"])
    revoking["allowMassRevoke"] = True
    failures = registry_disagreements(dict(registries, **{"example/values.yaml": revoking}))
    assert len(failures) == 1 and "different teams or grants" in failures[0], failures

    kind = copied(registries[KIND_EXAMPLE])
    kind["teams"][0]["members"] = [CI_ADMINISTRATOR]
    failures = registry_disagreements(dict(registries, **{KIND_EXAMPLE: kind}))
    assert failures == [
        f"`{KIND_EXAMPLE}` declares `administrators` members {[CI_ADMINISTRATOR]}, not {[PLACEHOLDER_ADMINISTRATOR]}"
    ], failures

    no_kind_teams = without_teams(registries[KIND_EXAMPLE])
    failures = registry_disagreements(dict(registries, **{KIND_EXAMPLE: no_kind_teams}))
    assert any("different teams or grants" in f for f in failures), failures


@pytest.mark.parametrize("name", ["example/values.yaml", "example/application.yaml", KIND_EXAMPLE])
def test_the_committed_adopter_examples_refuse_their_placeholder_administrator(tmp_path: Path, name: str) -> None:
    """STAGE 9b ITEM 6: "the render check refuses the documented placeholder value".
    The committed file, NOT the replaced copy every other render uses, is refused
    by the seeder chart's member check, which names the key."""
    if name == "example/values.yaml":
        source = COMMITTED_ADOPTER_VALUES
    else:
        source = tmp_path / "values-object.yaml"
        source.write_text(yaml.safe_dump(parent_examples()[name]["spec"]["source"]["helm"]["valuesObject"]))
    result = helm("template", "yadgar", str(CHART), *API_VERSIONS, "-f", str(source))
    assert result.returncode != 0, f"`{name}` rendered with the placeholder administrator"
    assert "registry.teams[0].members[0]" in result.stderr, result.stderr
    assert PLACEHOLDER_ADMINISTRATOR in result.stderr, result.stderr
