"""THE PARENT'S CLIENT-SECRET, COMMON-NAME AND PRESENTER REFUSALS (B-U6, PART 1 to PART 3).

MOVED VERBATIM from the middle of `test_parent_chart.py` (yaadgaar #1529,
option 1): that file sat at 488 KB against the 500 KB limit of the
`check-added-large-files` hook. Nothing here changed but the module the tests
live in; the helpers come from `test_parent_chart.py`, as in
`test_parent_admit_and_engine.py`, `test_tag_wall.py` and
`test_dial_agreement.py`.
"""

from __future__ import annotations

import json
import pytest
import re
import shutil
import subprocess
import tarfile
import yaml
from pathlib import Path

from test_parent_chart import (
    adopter,
    adopter_render,
    ADOPTER_VALUES,
    API_VERSIONS,
    CHART,
    chart_with_a_vendored_member_rewritten_in_place,
    EXPLICIT_TLS,
    helm,
    overlay,
    refusal,
    render,
    THE_TEXTS_A_RAISE_LEAVES,
)


# ── B-U6: parent cross-checks (ledger 925/770) ───────────────────────────────
#
# PART 1 covers every client Secret a module names against
# `platform.certificates.leaves`. PART 2 and PART 3 cover a server (or NATS or
# valkey) enforcing a handshake its one caller in this estate never presents.
#
# PART 2 NEEDS NO VENDORING, UNLIKE PART 3. All six B-U5 contracts merged
# during this unit's own work (iam#95, iam-db#86, task#74, task-db#87,
# project#30, project-db#56) and the parent's auto-pin bump landed — rebased
# onto it and re-ran `helm dependency update chart` before this suite was
# finished — so every one of the six servers' own `clientAuth` render check
# now accepts `optional`/`required` directly, measured 2026-10-08. Each one
# ALSO now requires `tls.clientCaSecret` whenever `clientAuth` is
# `optional`/`required` (the server's OWN verifying-side check, not this
# clause's); every case below sets it to a real leaf key so that check passes
# and the render reaches `_validate.tpl`'s PART 2 clause on its own premise —
# the caller's missing presentation — rather than on the server's.
#
# Every key or dial path below is read off the pinned tarballs, never assumed:
# `gateway` 0.10.2 dials `iam`, `task` and `project`, one `clientCertificate`
# shared across all three; `iam` 0.10.0 dials `iam-db`; `task` 0.7.0 dials
# `task-db`; `project` 0.3.0 dials `project-db`.
GRPC_ENFORCE_WITHOUT_PRESENTER_CASES = [
    pytest.param(
        "iam:\n  tls:\n    clientAuth: required\n    clientCaSecret: iam-tls\n    clientCaSecretKey: ca.crt\n"
        "gateway:\n  iam:\n    tls:\n      enabled: false\n",
        ['iam.tls.clientAuth is "required"', "gateway.iam.tls.enabled is false"],
        id="iam-from-gateway",
    ),
    pytest.param(
        "task:\n  tls:\n    clientAuth: required\n    clientCaSecret: task-tls\n    clientCaSecretKey: ca.crt\n"
        "gateway:\n  task:\n    tls:\n      enabled: false\n",
        ['task.tls.clientAuth is "required"', "gateway.task.tls.enabled is false"],
        id="task-from-gateway",
    ),
    pytest.param(
        "project:\n  tls:\n    clientAuth: required\n    clientCaSecret: project-tls\n    clientCaSecretKey: ca.crt\n"
        "gateway:\n  project:\n    tls:\n      enabled: false\n",
        ['project.tls.clientAuth is "required"', "gateway.project.tls.enabled is false"],
        id="project-from-gateway",
    ),
    pytest.param(
        "iam-db:\n  tls:\n    clientAuth: required\n    clientCaSecret: iam-db-tls\n    clientCaSecretKey: ca.crt\n"
        "iam:\n  iamDb:\n    tls:\n      enabled: false\n",
        ['iam-db.tls.clientAuth is "required"', "iam.iamDb.tls.enabled is false"],
        id="iam-db-from-iam",
    ),
    pytest.param(
        "task-db:\n  tls:\n    clientAuth: required\n    clientCaSecret: task-db-tls\n    clientCaSecretKey: ca.crt\n"
        "task:\n  taskDb:\n    tls:\n      enabled: false\n",
        ['task-db.tls.clientAuth is "required"', "task.taskDb.tls.enabled is false"],
        id="task-db-from-task",
    ),
    pytest.param(
        # `optional`, not `required` — the only one of the six, so a mutant
        # that narrowed `has $tls.clientAuth (list "optional" "required")` to
        # `eq $tls.clientAuth "required"` still reddens somewhere (coordinator
        # review 2026-10-09: all six used `required` before this).
        "project-db:\n  tls:\n    clientAuth: optional\n    clientCaSecret: project-db-tls\n"
        "    clientCaSecretKey: ca.crt\nproject:\n  projectDb:\n    tls:\n      enabled: false\n",
        ['project-db.tls.clientAuth is "optional"', "project.projectDb.tls.enabled is false"],
        id="project-db-from-project-optional",
    ),
    # TAG P6: the tag pair's two clauses, the same shapes as the project pair's.
    pytest.param(
        "tag:\n  tls:\n    clientAuth: required\n    clientCaSecret: tag-tls\n    clientCaSecretKey: ca.crt\n"
        "gateway:\n  tag:\n    tls:\n      enabled: false\n",
        ['tag.tls.clientAuth is "required"', "gateway.tag.tls.enabled is false"],
        id="tag-from-gateway",
    ),
    # MEMORY P8, K-8's CONTRACT STEP: `memory`'s caller is the gateway.
    pytest.param(
        "memory:\n  tls:\n    clientAuth: required\n    clientCaSecret: memory-tls\n    clientCaSecretKey: ca.crt\n"
        "gateway:\n  memory:\n    tls:\n      enabled: false\n",
        ['memory.tls.clientAuth is "required"', "gateway.memory.tls.enabled is false"],
        id="memory-from-gateway",
    ),
    pytest.param(
        "tag-db:\n  tls:\n    clientAuth: required\n    clientCaSecret: tag-db-tls\n    clientCaSecretKey: ca.crt\n"
        "tag:\n  tagDb:\n    tls:\n      enabled: false\n",
        ['tag-db.tls.clientAuth is "required"', "tag.tagDb.tls.enabled is false"],
        id="tag-db-from-tag",
    ),
    # MEMORY P8: `memory-db` admits `memory` alone, and `memory` is a second
    # caller of `tag`, so a verifying `tag` needs memory's leaf as well.
    pytest.param(
        "memory-db:\n  tls:\n    clientAuth: required\n    clientCaSecret: memory-db-tls\n    clientCaSecretKey: ca.crt\n"
        "memory:\n  memoryDb:\n    tls:\n      enabled: false\n",
        ['memory-db.tls.clientAuth is "required"', "memory.memoryDb.tls.enabled is false"],
        id="memory-db-from-memory",
    ),
    pytest.param(
        "memory:\n  tag:\n    tls:\n      enabled: false\n",
        ['tag.tls.clientAuth is "required"', "memory.tag.tls.enabled is false"],
        id="tag-from-memory",
    ),
    # P7 (K-8 expand): `block`'s caller is the gateway; each `-db` admits its
    # own logic tier alone. No `agent-prompt` case: the gateway has no
    # `agentPrompt` dial until AP6, which adds that clause.
    pytest.param(
        "block:\n  tls:\n    clientAuth: required\n    clientCaSecret: block-tls\n    clientCaSecretKey: ca.crt\n"
        "gateway:\n  block:\n    tls:\n      enabled: false\n",
        ['block.tls.clientAuth is "required"', "gateway.block.tls.enabled is false"],
        id="block-from-gateway",
    ),
    pytest.param(
        "agent-prompt-db:\n  tls:\n    clientAuth: required\n    clientCaSecret: agent-prompt-db-tls\n"
        "    clientCaSecretKey: ca.crt\n"
        "agent-prompt:\n  agentPromptDb:\n    tls:\n      enabled: false\n",
        ['agent-prompt-db.tls.clientAuth is "required"', "agent-prompt.agentPromptDb.tls.enabled is false"],
        id="agent-prompt-db-from-agent-prompt",
    ),
    pytest.param(
        "block-db:\n  tls:\n    clientAuth: required\n    clientCaSecret: block-db-tls\n    clientCaSecretKey: ca.crt\n"
        "block:\n  blockDb:\n    tls:\n      enabled: false\n",
        ['block-db.tls.clientAuth is "required"', "block.blockDb.tls.enabled is false"],
        id="block-db-from-block",
    ),
    # audit P7 (K-8 expand): `audit-db` admits `audit` alone. No `audit` case:
    # nothing calls `audit` over gRPC in this estate.
    pytest.param(
        "audit-db:\n  tls:\n    clientAuth: required\n    clientCaSecret: audit-db-tls\n    clientCaSecretKey: ca.crt\n"
        "audit:\n  auditDb:\n    tls:\n      enabled: false\n",
        ['audit-db.tls.clientAuth is "required"', "audit.auditDb.tls.enabled is false"],
        id="audit-db-from-audit",
    ),
    # background P13 (K-8 expand): `heat-db` admits `heat` alone, and `heat` is
    # memory's second caller (ADR-1834, `AdjustHeat` and `ListHeatTargets`). No
    # `heat` case: nothing calls `heat` over gRPC (it renders no Service).
    pytest.param(
        "heat-db:\n  tls:\n    clientAuth: required\n    clientCaSecret: heat-db-tls\n    clientCaSecretKey: ca.crt\n"
        "heat:\n  heatDb:\n    tls:\n      enabled: false\n",
        ['heat-db.tls.clientAuth is "required"', "heat.heatDb.tls.enabled is false"],
        id="heat-db-from-heat",
    ),
    pytest.param(
        "heat:\n  memory:\n    tls:\n      enabled: false\n",
        ['memory.tls.clientAuth is "required"', "heat.memory.tls.enabled is false"],
        id="memory-from-heat",
    ),
]


@pytest.mark.parametrize(("overlay_body", "expected_substrings"), GRPC_ENFORCE_WITHOUT_PRESENTER_CASES)
def test_a_server_enforcing_clientauth_with_no_presenter_refuses(
    tmp_path: Path, overlay_body: str, expected_substrings: list[str]
) -> None:
    """B-U6 PART 2: the parent refuses a server `clientAuth` its one caller never presents.

    Directly against the real pin, no vendoring — see the module comment
    above. The caller's dial is left `tls.enabled: false`, which is "presents
    nothing" read one of its two ways;
    `test_an_empty_caller_secret_also_counts_as_no_presenter` below is the
    other.
    """
    values = overlay(tmp_path / "no-presenter.yaml", overlay_body)
    result = helm("template", "yadgar", str(CHART), *API_VERSIONS, "-f", str(ADOPTER_VALUES), "-f", str(values))
    assert result.returncode != 0, result.stdout
    for substring in expected_substrings:
        assert substring in result.stderr, result.stderr


# ONE gRPC-TO-SERVER PAIR AND ONE -DB PAIR (coordinator review 2026-10-09):
# the shared `gateway.clientCertificate.secret` and a server-specific
# `<dial>.tls.clientCertSecret` are two different key shapes in
# `_validate.tpl`'s `$callerSecret` read, and a single pair tested the shared
# one only.
EMPTY_CALLER_SECRET_CASES = [
    pytest.param(
        "iam:\n  tls:\n    clientAuth: required\n    clientCaSecret: iam-tls\n    clientCaSecretKey: ca.crt\n"
        "gateway:\n  iam:\n    tls:\n      enabled: true\n  clientCertificate:\n    secret: \"\"\n",
        'iam.tls.clientAuth is "required"',
        "gateway.clientCertificate.secret is \"\"",
        id="iam-from-gateway",
    ),
    pytest.param(
        "iam-db:\n  tls:\n    clientAuth: required\n    clientCaSecret: iam-db-tls\n    clientCaSecretKey: ca.crt\n"
        "iam:\n  iamDb:\n    tls:\n      enabled: true\n      clientCertSecret: \"\"\n",
        'iam-db.tls.clientAuth is "required"',
        "iam.iamDb.tls.clientCertSecret is \"\"",
        id="iam-db-from-iam",
    ),
    # TAG P6: `tag.tagDb.tls.clientCertSecret`, the tag pair's own key shape.
    pytest.param(
        "tag-db:\n  tls:\n    clientAuth: required\n    clientCaSecret: tag-db-tls\n    clientCaSecretKey: ca.crt\n"
        "tag:\n  tagDb:\n    tls:\n      enabled: true\n      clientCertSecret: \"\"\n",
        'tag-db.tls.clientAuth is "required"',
        "tag.tagDb.tls.clientCertSecret is \"\"",
        id="tag-db-from-tag",
    ),
    # MEMORY P8, K-8's CONTRACT STEP: the shared `gateway.clientCertificate.secret` on `memory`'s dial.
    pytest.param(
        "memory:\n  tls:\n    clientAuth: required\n    clientCaSecret: memory-tls\n    clientCaSecretKey: ca.crt\n"
        "gateway:\n  memory:\n    tls:\n      enabled: true\n  clientCertificate:\n    secret: \"\"\n",
        'memory.tls.clientAuth is "required"',
        "gateway.clientCertificate.secret is \"\"",
        id="memory-from-gateway",
    ),
    # MEMORY P8: both of memory's dials, each its own key shape.
    pytest.param(
        "memory-db:\n  tls:\n    clientAuth: required\n    clientCaSecret: memory-db-tls\n    clientCaSecretKey: ca.crt\n"
        "memory:\n  memoryDb:\n    tls:\n      enabled: true\n      clientCertSecret: \"\"\n",
        'memory-db.tls.clientAuth is "required"',
        "memory.memoryDb.tls.clientCertSecret is \"\"",
        id="memory-db-from-memory",
    ),
    pytest.param(
        "memory:\n  tag:\n    tls:\n      enabled: true\n      clientCertSecret: \"\"\n",
        'tag.tls.clientAuth is "required"',
        "memory.tag.tls.clientCertSecret is \"\"",
        id="tag-from-memory",
    ),
    # P7: the shared gateway leaf on `block`'s dial, and each logic tier's own
    # key shape on its `-db` dial.
    pytest.param(
        "block:\n  tls:\n    clientAuth: required\n    clientCaSecret: block-tls\n    clientCaSecretKey: ca.crt\n"
        "gateway:\n  block:\n    tls:\n      enabled: true\n  clientCertificate:\n    secret: \"\"\n",
        'block.tls.clientAuth is "required"',
        "gateway.clientCertificate.secret is \"\"",
        id="block-from-gateway",
    ),
    pytest.param(
        "agent-prompt-db:\n  tls:\n    clientAuth: required\n    clientCaSecret: agent-prompt-db-tls\n"
        "    clientCaSecretKey: ca.crt\n"
        "agent-prompt:\n  agentPromptDb:\n    tls:\n      enabled: true\n      clientCertSecret: \"\"\n",
        'agent-prompt-db.tls.clientAuth is "required"',
        "agent-prompt.agentPromptDb.tls.clientCertSecret is \"\"",
        id="agent-prompt-db-from-agent-prompt",
    ),
    pytest.param(
        "block-db:\n  tls:\n    clientAuth: required\n    clientCaSecret: block-db-tls\n    clientCaSecretKey: ca.crt\n"
        "block:\n  blockDb:\n    tls:\n      enabled: true\n      clientCertSecret: \"\"\n",
        'block-db.tls.clientAuth is "required"',
        "block.blockDb.tls.clientCertSecret is \"\"",
        id="block-db-from-block",
    ),
    pytest.param(
        "audit-db:\n  tls:\n    clientAuth: required\n    clientCaSecret: audit-db-tls\n    clientCaSecretKey: ca.crt\n"
        "audit:\n  auditDb:\n    tls:\n      enabled: true\n      clientCertSecret: \"\"\n",
        'audit-db.tls.clientAuth is "required"',
        "audit.auditDb.tls.clientCertSecret is \"\"",
        id="audit-db-from-audit",
    ),
]


@pytest.mark.parametrize(("overlay_body", "clientauth_substring", "empty_secret_substring"), EMPTY_CALLER_SECRET_CASES)
def test_an_empty_caller_secret_also_counts_as_no_presenter(
    tmp_path: Path, overlay_body: str, clientauth_substring: str, empty_secret_substring: str
) -> None:
    """THE OTHER HALF OF "presents nothing": `tls.enabled` true, the Secret name empty.

    `gateway.iam.tls.enabled: true` with `gateway.clientCertificate.secret` left
    at its default `""` is an encrypted hop whose client leg names no identity —
    cert-manager mounts nothing, so the handshake is wired for mTLS and carries
    none. The other four pairs share the same two-armed `or` in `_validate.tpl`.
    """
    values = overlay(tmp_path / "enabled-but-empty-secret.yaml", overlay_body)
    result = helm("template", "yadgar", str(CHART), *API_VERSIONS, "-f", str(ADOPTER_VALUES), "-f", str(values))
    assert result.returncode != 0, result.stdout
    assert clientauth_substring in result.stderr, result.stderr
    assert empty_secret_substring in result.stderr, result.stderr


@pytest.mark.parametrize(
    ("overlay_body", "server"),
    [
        (EMPTY_CALLER_SECRET_CASES[0].values[0], "iam"),
        (EMPTY_CALLER_SECRET_CASES[1].values[0], "iam-db"),
    ],
    ids=["iam", "iam-db"],
)
def test_the_no_presenter_refusal_no_longer_offers_off_as_the_way_out(
    tmp_path: Path, overlay_body: str, server: str
) -> None:
    """K1 (ledger 1629, ADR-0972), THE RED CASE for the advice text: `iam` and
    `iam-db` refuse `"off"`, so the parent's refusal may not tell the operator
    to set `<server>.tls.clientAuth` back to it. It names the fix (the caller's
    client certificate) and says `"off"` is no way out."""
    values = overlay(tmp_path / "no-presenter-advice.yaml", overlay_body)
    result = helm("template", "yadgar", str(CHART), *API_VERSIONS, "-f", str(ADOPTER_VALUES), "-f", str(values))
    assert result.returncode != 0, result.stdout
    assert f'{server}.tls.clientAuth "off" is no way out' in result.stderr, result.stderr
    assert f"set {server}.tls.clientAuth back to" not in result.stderr, result.stderr


@pytest.mark.parametrize(
    ("overlay_body", "parent_sentence"),
    [
        (
            "iam:\n  tls:\n    enabled: false\n    clientAuth: required\n    clientCaSecret: iam-tls\n    clientCaSecretKey: ca.crt\n"
            "gateway:\n  iam:\n    tls:\n      enabled: false\n",
            'iam.tls.clientAuth is "required"',
        ),
        (
            "iam-db:\n  tls:\n    enabled: false\n    clientAuth: required\n    clientCaSecret: iam-db-tls\n    clientCaSecretKey: ca.crt\n"
            "iam:\n  iamDb:\n    tls:\n      enabled: false\n",
            'iam-db.tls.clientAuth is "required"',
        ),
    ],
    ids=["iam", "iam-db"],
)
def test_the_no_presenter_refusal_skips_iam_and_iam_db_with_their_own_tls_off(
    tmp_path: Path, overlay_body: str, parent_sentence: str
) -> None:
    """ADR-0974, THE RED CASE for the parent: with the module's own
    `tls.enabled` false (what D80's all-off render produces) the parent's B-U6
    PART 2 clause for `iam` and `iam-db` does not fire. The pinned module may
    still refuse for its own reason until the pin carries K1, so this asserts
    the PARENT's sentence is absent, not that the render succeeds. The
    `tls.enabled: true` rows of the same clause stay in
    `test_a_server_enforcing_clientauth_with_no_presenter_refuses`.
    DISCRIMINATES ONLY ONCE THE PINS CARRY K1: until then the pinned module
    refuses first and this test passes with or without the gate; the
    source-level test below is what is red without it."""
    values = overlay(tmp_path / "module-tls-off.yaml", overlay_body)
    result = helm("template", "yadgar", str(CHART), *API_VERSIONS, "-f", str(ADOPTER_VALUES), "-f", str(values))
    assert parent_sentence not in result.stderr, result.stderr


def test_the_iam_and_iam_db_no_presenter_clauses_are_gated_on_their_own_tls_enabled() -> None:
    """ADR-0974, SOURCE-LEVEL RED CASE. The pinned `iam`/`iam-db` still refuse
    `required` beside a cleartext listener with their own sentence, which helm
    raises before the parent's collected refusals print, so the render test
    above cannot tell the gate from its absence until the pin carries K1. This
    reads the template: the two clauses open with their module's own
    `tls.enabled`, and the `-db` servers' clauses do not."""
    text = (CHART / "templates" / "_validate.tpl").read_text()
    assert '{{- if and $iamTls.enabled (kindIs "string" $iamTls.clientAuth)' in text
    assert '{{- if and $iamDbTls.enabled (kindIs "string" $iamDbTls.clientAuth)' in text
    for server in ("taskDb", "projectDb", "tagDb"):
        assert f"{{{{- if and ${server}Tls.enabled" not in text, server


def test_a_server_enforcing_clientauth_with_a_real_presenter_does_not_refuse(tmp_path: Path) -> None:
    """THE MUTATION CHECK'S GREEN HALF, for the representative `iam` pair.

    Same values as the red case above, with `gateway.iam.tls.enabled: true`
    and `gateway.clientCertificate.secret` named at a real leaf key
    (`platform.certificates.leaves` carries `gateway-client-tls`, verified
    against `platform` 0.1.36's `values.yaml`). Removing the "no presenter"
    half of PART 2's `or` is exactly what this proves green: the render is
    exit 0, so the clause this suite is adding is reachable in both directions.
    """
    values = overlay(
        tmp_path / "a-real-presenter.yaml",
        (
            "iam:\n  tls:\n    clientAuth: required\n    clientCaSecret: iam-tls\n    clientCaSecretKey: ca.crt\n"
            "gateway:\n  iam:\n    tls:\n      enabled: true\n"
            "  clientCertificate:\n    secret: gateway-client-tls\n"
        ),
    )
    documents = render(str(CHART), *API_VERSIONS, "-f", str(ADOPTER_VALUES), "-f", str(values))
    assert documents


# Every one of the four keys `_validate.tpl`'s PART 1 reads, each with its own
# typo'd name — a single key (`gateway`'s, the only one tested before
# coordinator review 2026-10-09) could pass by accident if the template read
# the right key by coincidence; one case per key is what rules that out.
GRPC_CLIENT_SECRET_TYPO_CASES = [
    pytest.param(
        "gateway.clientCertificate.secret",
        "gateway:\n  clientCertificate:\n    secret: gatewy-client-tls\n",
        "gatewy-client-tls",
        id="gateway",
    ),
    pytest.param(
        "iam.iamDb.tls.clientCertSecret",
        "iam:\n  iamDb:\n    tls:\n      clientCertSecret: iam-db-tsl\n",
        "iam-db-tsl",
        id="iam",
    ),
    pytest.param(
        "task.taskDb.tls.clientCertSecret",
        "task:\n  taskDb:\n    tls:\n      clientCertSecret: tsak-db-tls\n",
        "tsak-db-tls",
        id="task",
    ),
    pytest.param(
        "project.projectDb.tls.clientCertSecret",
        "project:\n  projectDb:\n    tls:\n      clientCertSecret: projcet-db-tls\n",
        "projcet-db-tls",
        id="project",
    ),
    pytest.param(
        "tag.tagDb.tls.clientCertSecret",
        "tag:\n  tagDb:\n    tls:\n      clientCertSecret: tga-client-tls\n",
        "tga-client-tls",
        id="tag",
    ),
    pytest.param(
        "memory.memoryDb.tls.clientCertSecret",
        "memory:\n  memoryDb:\n    tls:\n      clientCertSecret: memroy-client-tls\n",
        "memroy-client-tls",
        id="memory-to-memory-db",
    ),
    pytest.param(
        "memory.tag.tls.clientCertSecret",
        "memory:\n  tag:\n    tls:\n      clientCertSecret: memroy-client-tls\n",
        "memroy-client-tls",
        id="memory-to-tag",
    ),
    pytest.param(
        "agent-prompt.agentPromptDb.tls.clientCertSecret",
        "agent-prompt:\n  agentPromptDb:\n    tls:\n      clientCertSecret: agnet-prompt-client-tls\n",
        "agnet-prompt-client-tls",
        id="agent-prompt-to-agent-prompt-db",
    ),
    pytest.param(
        "block.blockDb.tls.clientCertSecret",
        "block:\n  blockDb:\n    tls:\n      clientCertSecret: blokc-client-tls\n",
        "blokc-client-tls",
        id="block-to-block-db",
    ),
    pytest.param(
        "audit.auditDb.tls.clientCertSecret",
        "audit:\n  auditDb:\n    tls:\n      clientCertSecret: audti-client-tls\n",
        "audti-client-tls",
        id="audit-to-audit-db",
    ),
    # background P13: heat presents one leaf, `heat-client-tls`, on both its dials.
    pytest.param(
        "heat.memory.tls.clientCertSecret",
        "heat:\n  memory:\n    tls:\n      clientCertSecret: haet-client-tls\n",
        "haet-client-tls",
        id="heat-to-memory",
    ),
    pytest.param(
        "heat.heatDb.tls.clientCertSecret",
        "heat:\n  heatDb:\n    tls:\n      clientCertSecret: haet-client-tls\n",
        "haet-client-tls",
        id="heat-to-heat-db",
    ),
    # THE SEEDER'S CLIENT LEAF (plans/the-d35-seeder.md stage 6): the parent
    # defaults it to `seeder-client-tls`, which `platform` 0.2.6 issues, and a
    # typo there is a Secret cert-manager never creates.
    pytest.param(
        "seeder.project.tls.clientCertSecret",
        "seeder:\n  project:\n    tls:\n      clientCertSecret: seedr-client-tls\n",
        "seedr-client-tls",
        id="seeder",
    ),
]


@pytest.mark.parametrize(("key", "overlay_body", "typo"), GRPC_CLIENT_SECRET_TYPO_CASES)
def test_a_typo_in_a_client_secret_name_refuses_against_the_leaf_map(
    tmp_path: Path, key: str, overlay_body: str, typo: str
) -> None:
    """B-U6 PART 1: a named client Secret that is not a key of `platform.certificates.leaves` refuses.

    NO VENDORING NEEDED HERE, unlike PART 2 and 3: nothing in `platform`
    refuses a mistyped Secret NAME, so this is reachable through the real,
    unmodified pin today.
    """
    values = overlay(tmp_path / "a-typo-d-client-secret.yaml", overlay_body)
    result = helm("template", "yadgar", str(CHART), *API_VERSIONS, "-f", str(ADOPTER_VALUES), "-f", str(values))
    assert result.returncode != 0, result.stdout
    assert key in result.stderr, result.stderr
    assert f'"{typo}"' in result.stderr, result.stderr
    assert "platform.certificates.leaves" in result.stderr, result.stderr


def test_platform_enabled_false_does_not_check_a_client_secret_against_the_leaf_map(tmp_path: Path) -> None:
    """B-U6 PART 1's SKIP: `platform.enabled: false` removes `platform` from `.Subcharts` entirely.

    The same typo as the red case above, with `platform.enabled: false` —
    `leaves` does not exist to check against (gate [I]), so PART 1 has nothing
    to say and no OTHER refusal fires either: `chart/ci/values.yaml`'s twelve
    `tls.enabled` switches keep every other gate quiet.
    """
    values = overlay(
        tmp_path / "platform-off-with-a-typo-d-secret.yaml",
        "platform:\n  enabled: false\ngateway:\n  clientCertificate:\n    secret: gatewy-client-tls\n",
    )
    documents = render(str(CHART), *API_VERSIONS, "-f", str(EXPLICIT_TLS), "-f", str(values))
    assert documents, "rendered nothing, so this case is not exercising a real install"


def test_certificates_create_false_does_not_check_a_client_secret_against_the_leaf_map(tmp_path: Path) -> None:
    """B-U6 PART 1's OTHER SKIP: `platform.certificates.create: false` leaves no `leaves` to check.

    `platform.enabled` stays true here — `platform` IS a key of `.Subcharts` —
    so this is a different premise from the skip above: an adopter running
    their own CA, with `platform` otherwise on, mints these Secrets under a
    name this chart never sees, and PART 1 has nothing to say about it either.
    """
    values = overlay(
        tmp_path / "certs-create-false-with-a-typo-d-secret.yaml",
        "platform:\n  certificates:\n    create: false\ngateway:\n  clientCertificate:\n    secret: gatewy-client-tls\n",
    )
    documents = render(str(CHART), *API_VERSIONS, "-f", str(ADOPTER_VALUES), "-f", str(values))
    assert documents, "rendered nothing, so this case is not exercising a real install"


def test_a_non_boolean_certificates_create_refuses_by_name_instead_of_panicking(tmp_path: Path) -> None:
    """B-U6 PART 1's GUARD ITSELF: `platform.certificates.create` read untyped panicked.

    `$certsCreate := default false (default dict $platformValues.certificates).create`
    then `eq $certsCreate true` compared a STRING to a BOOL whenever an adopter
    wrote a quoted value — `default` substitutes only on an EMPTY value, so a
    non-empty `"yes"` reaches `eq` unchanged. Measured before this guard existed:
    `platform.certificates.create: "yes"` aborted with `error calling eq:
    incompatible types for comparison: string and bool`, a stack trace where
    ADR-0794 requires a key name.

    THE SAME `kindIs "bool"` DISCIPLINE PART 3 USES for `clientAuth`/`enabled`
    fixes it: typing the raw value before comparing turns the malformed shape
    into `false` rather than a panic, which reaches this parent's own existing
    `platform.%s.create is a %s rather than a boolean` refusal (the `$creating`
    range above, which runs over every `platform.<name>` block including
    `certificates` and already names this shape for `nats`/`operators`).
    """
    message = refusal(
        tmp_path,
        "certificates-create-is-a-quoted-yes",
        'platform:\n  enabled: true\n  certificates:\n    create: "yes"\n'
        "gateway:\n  adminBootstrap:\n    tokenSecret: admin-bootstrap-token\n",
    )
    assert "platform.certificates.create is a string rather than a boolean" in message, message
    for raise_text in THE_TEXTS_A_RAISE_LEAVES:
        assert raise_text not in message, f"RAISED instead of refusing: {message}"


# THE GATEWAY PRESENTING NOTHING, AS THE ADOPTER VALUES HAD IT BEFORE LEDGER 1616.
# `example/values.yaml` now names `gateway-client-tls` and holds `iam`, `task` and
# `project` at `"required"`, so emptying the gateway's leaf there is refused by
# B-U6 PART 2 before any check below can speak. The cases that need the gateway
# to present nothing take this as a second `-f`, which puts its three servers
# back at `"off"` too, the posture those cases were written against.
GATEWAY_PRESENTS_NOTHING = (
    'gateway:\n  clientCertificate:\n    secret: ""\n'
    + "".join(
        f'{server}:\n  tls:\n    clientAuth: "off"\n    clientCaSecret: ""\n'
        # K1 (below): `iam` also goes cleartext, in the SAME mapping (a second
        # `iam:` key would silently replace this one).
        + ("    enabled: false\n" if server in ("iam", "task", "project", "tag") else "")
        for server in ("iam", "task", "project", "tag", "memory", "block")
    )
    # K1 (ADR-0972, ADR-0974): the K1 `iam` refuses `"off"` while its own TLS is
    # on, so `iam` goes cleartext here. With its own TLS off the K1 `iam`
    # ignores the mode, so this overlay renders under the pin. task, project
    # and tag go cleartext too: they refuse "off" with TLS on and the policy
    # off (yaadgaar 1497), and ignore the mode with TLS off (ADR-0975).
)


def gateway_presents_nothing(directory: Path) -> Path:
    return overlay(directory / "gateway-presents-nothing.yaml", GATEWAY_PRESENTS_NOTHING)


def test_an_empty_client_secret_is_not_checked_against_the_leaf_map(tmp_path: Path) -> None:
    """B-U6 PART 1's OTHER SKIP: an empty Secret name means "presents nothing", not "named wrong".

    `gateway.clientCertificate.secret` defaults to `""` in the gateway chart.
    The adopter values name it since ledger 1616, so `GATEWAY_PRESENTS_NOTHING`
    restores the empty name, with the five servers it dials back at `"off"`.
    """
    documents = render(str(CHART), *API_VERSIONS, "-f", str(ADOPTER_VALUES), "-f", str(gateway_presents_nothing(tmp_path)))
    assert documents


# A FIFTH key joins PART 1's `$clientSecrets` (ADR-0885, ledger 1403):
# `iam.nats.tls.clientCertSecret`, iam's own leaf for the broker hop,
# independent of `iamDb.tls.clientCertSecret`. `gateway`'s NATS and valkey
# hops present no separate key of their own — `gateway.clientCertificate.secret`
# already covers them — so no case is needed for `gateway` here.


def test_a_typo_in_iams_nats_client_secret_name_refuses_against_the_leaf_map(tmp_path: Path) -> None:
    """B-U6 PART 1, the new fifth key: a mistyped `iam.nats.tls.clientCertSecret` refuses.

    Unconditional on `nats.tls.enabled`, the same as the four gRPC keys above:
    a named Secret is checked against the leaf map whether or not the hop
    that would present it is turned on.
    """
    values = overlay(
        tmp_path / "a-typo-d-iam-nats-client-secret.yaml",
        "iam:\n  nats:\n    tls:\n      clientCertSecret: iam-cilent-tls\n",
    )
    result = helm("template", "yadgar", str(CHART), *API_VERSIONS, "-f", str(ADOPTER_VALUES), "-f", str(values))
    assert result.returncode != 0, result.stdout
    assert "iam.nats.tls.clientCertSecret" in result.stderr, result.stderr
    assert '"iam-cilent-tls"' in result.stderr, result.stderr
    assert "platform.certificates.leaves" in result.stderr, result.stderr


def test_an_empty_iam_nats_client_secret_is_not_checked_against_the_leaf_map(tmp_path: Path) -> None:
    """THE MUTATION CHECK'S GREEN HALF, and the premise is worth stating explicitly here.

    Unlike `gateway.clientCertificate.secret`, `iam.nats.tls.clientCertSecret`
    defaults to a NON-empty, real leaf name (`iam-client-tls`, ADR-0885), so
    the adopter render's own default never exercises the empty-name skip for
    this key the way it does for `gateway`'s. This case states it on purpose.
    """
    values = overlay(
        tmp_path / "an-empty-iam-nats-client-secret.yaml", 'iam:\n  nats:\n    tls:\n      clientCertSecret: ""\n'
    )
    documents = render(str(CHART), *API_VERSIONS, "-f", str(ADOPTER_VALUES), "-f", str(values))
    assert documents


def test_a_bring_your_own_broker_with_a_custom_iam_nats_client_secret_has_no_false_refusal(tmp_path: Path) -> None:
    """THE SAME FALSE-POSITIVE `$upstreamCaSecrets`' `.runs` ALREADY GUARDS AGAINST,
    now fixed for `$clientSecrets`' `iam.nats.tls.clientCertSecret` entry too.

    `platform.nats.create: false` is bring-your-own: this chart issues no leaf
    for a broker it does not run, so an adopter's own `iam.nats.tls.clientCertSecret`
    naming THEIR broker's client identity is correctly NOT a key of
    `platform.certificates.leaves` — exactly the shape
    `test_a_bring_your_own_broker_names_its_own_ca_with_no_false_refusal` already
    proves for the CA-direction check. Before this entry carried its own `runs`
    (mirroring PART 1b's `$upstreamCaSecrets`), the SAME values rendered exit 1,
    refusing a correct bring-your-own configuration.
    """
    values = overlay(
        tmp_path / "bring-your-own-broker-with-a-custom-iam-nats-client-secret.yaml",
        "platform:\n  nats:\n    create: false\niam:\n  nats:\n    tls:\n      clientCertSecret: my-brokers-client-tls\n",
    )
    documents = render(str(CHART), *API_VERSIONS, "-f", str(ADOPTER_VALUES), "-f", str(values))
    assert documents


# ── yaadgaar #1304: a named client leaf must carry the common name its server admits ──
#
# PART 1 above proves a client Secret NAME is a key of `platform.certificates.leaves`.
# It said nothing about WHICH leaf: `audit.auditDb.tls.clientCertSecret: iam-client-tls`
# names a real leaf, rendered exit 0, and `audit-db` v0.1.3 then refused every call
# PERMISSION_DENIED, because its caller gate (`src/service.rs` `CALLER`) admits only the
# common name `audit-caller` and every leaf verifies against the same internal CA.
#
# THE COMMON NAME IS READ FROM THE LEAF MAP, NOT GUESSED FROM THE SECRET NAME.
# `platform`'s `certificates.yaml` writes `commonName: $leaf.commonName` verbatim, so
# `platform.certificates.leaves.<name>.commonName` is the CN cert-manager mints, an
# adopter's override included. The two cases after the table prove that: an
# overridden CN on the RIGHT name refuses, and a leaf under ANOTHER name with the
# right CN renders.
#
# EACH ROW: (key, overlay, the other module's leaf, the CN that leaf carries, the CN
# the key must carry). The first two rows are the two the task names.
CLIENT_LEAF_WRONG_CN_CASES = [
    pytest.param(
        "audit.auditDb.tls.clientCertSecret",
        "audit:\n  auditDb:\n    tls:\n      clientCertSecret: iam-client-tls\n",
        "iam-client-tls", "iam-caller", "audit-caller",
        id="audit-db-refuses-iams-leaf",
    ),
    # background P13: memory admits only `heat-caller` on `AdjustHeat` and
    # `ListHeatTargets` (memory `src/service/caller.rs` `HEAT_CALLER`), and
    # heat-db admits only `heat-caller` (heat-db `src/service.rs` `HEAT_CALLER`).
    pytest.param(
        "heat.memory.tls.clientCertSecret",
        "heat:\n  memory:\n    tls:\n      clientCertSecret: memory-client-tls\n",
        "memory-client-tls", "memory-caller", "heat-caller",
        id="memory-refuses-memorys-leaf-from-heat",
    ),
    pytest.param(
        "heat.heatDb.tls.clientCertSecret",
        "heat:\n  heatDb:\n    tls:\n      clientCertSecret: audit-client-tls\n",
        "audit-client-tls", "audit-caller", "heat-caller",
        id="heat-db-refuses-audits-leaf",
    ),
    pytest.param(
        "block.blockDb.tls.clientCertSecret",
        "block:\n  blockDb:\n    tls:\n      clientCertSecret: task-client-tls\n",
        "task-client-tls", "task-caller", "block-caller",
        id="block-db-refuses-tasks-leaf",
    ),
    pytest.param(
        "gateway.clientCertificate.secret",
        "gateway:\n  clientCertificate:\n    secret: iam-client-tls\n",
        "iam-client-tls", "iam-caller", "gateway-caller",
        id="gateway",
    ),
    pytest.param(
        "iam.iamDb.tls.clientCertSecret",
        "iam:\n  iamDb:\n    tls:\n      clientCertSecret: gateway-client-tls\n",
        "gateway-client-tls", "gateway-caller", "iam-caller",
        id="iam-db",
    ),
    pytest.param(
        "project.projectDb.tls.clientCertSecret",
        "project:\n  projectDb:\n    tls:\n      clientCertSecret: seeder-client-tls\n",
        "seeder-client-tls", "seeder-caller", "project-caller",
        id="project-db",
    ),
    pytest.param(
        "memory.memoryDb.tls.clientCertSecret",
        "memory:\n  memoryDb:\n    tls:\n      clientCertSecret: tag-client-tls\n",
        "tag-client-tls", "tag-caller", "memory-caller",
        id="memory-db",
    ),
    pytest.param(
        "seeder.project.tls.clientCertSecret",
        "seeder:\n  project:\n    tls:\n      clientCertSecret: project-client-tls\n",
        "project-client-tls", "project-caller", "seeder-caller",
        id="seeder-to-project",
    ),
    pytest.param(
        "task.taskDb.tls.clientCertSecret",
        "task:\n  taskDb:\n    tls:\n      clientCertSecret: block-client-tls\n",
        "block-client-tls", "block-caller", "task-caller",
        id="task-db",
    ),
    pytest.param(
        "tag.tagDb.tls.clientCertSecret",
        "tag:\n  tagDb:\n    tls:\n      clientCertSecret: memory-client-tls\n",
        "memory-client-tls", "memory-caller", "tag-caller",
        id="tag-db",
    ),
    pytest.param(
        "memory.tag.tls.clientCertSecret",
        "memory:\n  tag:\n    tls:\n      clientCertSecret: tag-client-tls\n",
        "tag-client-tls", "tag-caller", "memory-caller",
        id="memory-to-tag",
    ),
    pytest.param(
        "agent-prompt.agentPromptDb.tls.clientCertSecret",
        "agent-prompt:\n  agentPromptDb:\n    tls:\n      clientCertSecret: block-client-tls\n",
        "block-client-tls", "block-caller", "agent-prompt-caller",
        id="agent-prompt-db",
    ),
    pytest.param(
        "tag.valkey.tls.clientCertSecret",
        "tag:\n  valkey:\n    tls:\n      clientCertSecret: memory-client-tls\n",
        "memory-client-tls", "memory-caller", "tag-caller",
        id="tag-to-valkey",
    ),
]


@pytest.mark.parametrize(("key", "overlay_body", "secret", "carried", "admitted"), CLIENT_LEAF_WRONG_CN_CASES)
def test_a_client_leaf_whose_common_name_the_server_does_not_admit_refuses(
    tmp_path: Path, key: str, overlay_body: str, secret: str, carried: str, admitted: str
) -> None:
    """yaadgaar #1304: another module's leaf is a real Secret, and its common name is the wrong identity."""
    values = overlay(tmp_path / "another-modules-leaf.yaml", overlay_body)
    result = helm("template", "yadgar", str(CHART), *API_VERSIONS, "-f", str(ADOPTER_VALUES), "-f", str(values))
    assert result.returncode != 0, result.stdout
    assert "carries the common name" in result.stderr, result.stderr
    assert f'{key} names the Secret "{secret}"' in result.stderr, result.stderr
    assert f'"{carried}"' in result.stderr, result.stderr
    assert f'"{admitted}"' in result.stderr, result.stderr


def test_a_leaf_whose_common_name_is_overridden_refuses_on_its_own_name(tmp_path: Path) -> None:
    """THE CN IS READ FROM THE LEAF MAP: the right Secret name with an overridden CN still refuses."""
    values = overlay(
        tmp_path / "audit-leaf-renamed-cn.yaml",
        "platform:\n  certificates:\n    leaves:\n      audit-client-tls:\n        commonName: audit-caller-2\n"
        # The adopter values leave `audit`'s leaf unnamed until its TLS contract, so name it here.
        "audit:\n  auditDb:\n    tls:\n      clientCertSecret: audit-client-tls\n",
    )
    result = helm("template", "yadgar", str(CHART), *API_VERSIONS, "-f", str(ADOPTER_VALUES), "-f", str(values))
    assert result.returncode != 0, result.stdout
    assert 'audit.auditDb.tls.clientCertSecret names the Secret "audit-client-tls"' in result.stderr, result.stderr
    assert '"audit-caller-2"' in result.stderr, result.stderr
    assert '"audit-caller"' in result.stderr, result.stderr


def test_a_leaf_under_another_name_with_the_admitted_common_name_renders(tmp_path: Path) -> None:
    """NO NAMING CONVENTION IS ASSUMED: an adopter's own leaf name renders when its CN is the admitted one."""
    values = overlay(
        tmp_path / "audit-leaf-under-another-name.yaml",
        "platform:\n  certificates:\n    leaves:\n      my-audit-leaf:\n        commonName: audit-caller\n"
        "        usages: [client auth, digital signature]\n        renewBefore: 912h\n"
        "audit:\n  auditDb:\n    tls:\n      clientCertSecret: my-audit-leaf\n",
    )
    documents = render(str(CHART), *API_VERSIONS, "-f", str(ADOPTER_VALUES), "-f", str(values))
    assert any(
        document.get("kind") == "Certificate" and (document.get("metadata") or {}).get("name") == "my-audit-leaf"
        for document in documents
    ), "the adopter's own leaf did not render, so this case proves nothing"


def test_iams_nats_client_leaf_is_not_held_to_a_common_name(tmp_path: Path) -> None:
    """THE BROKER AUTHORIZES BY USER AND PASSWORD (`platform` `nats.config.merge.authorization`), NOT BY CN.

    So `iam.nats.tls.clientCertSecret` carries no admitted CN, and another real
    leaf there still renders. This case reddens if somebody adds one without a
    gate to justify it.
    """
    values = overlay(
        tmp_path / "iam-nats-gateways-leaf.yaml", "iam:\n  nats:\n    tls:\n      clientCertSecret: gateway-client-tls\n"
    )
    documents = render(str(CHART), *API_VERSIONS, "-f", str(ADOPTER_VALUES), "-f", str(values))
    assert documents


# ── review of chart#161, F1: heat's own opt-in Certificate under this parent ──
#
# `heat.clientCertificate.create: true` renders a Certificate for `heat-caller`
# whose Secret is `heat.clientCertificate.secretName`. heat writes that Secret and
# never mounts it, and the keys heat does mount must name platform leaves, so the
# Secret is either dead (its own name) or a collision with a Secret the platform
# writes. Each row rendered at exit 0 before the clause: `gateway-client-tls`
# would make the internet-facing gateway present `heat-caller`, and the internal
# CA's Secret would break every leaf.
HEAT_OWN_CERTIFICATE_REFUSAL = "heat.clientCertificate.create is true while platform.certificates.leaves issues"
HEAT_OWN_CERTIFICATE_SECRETS = [
    pytest.param("gateway-client-tls", id="overwrites-the-gateways-leaf"),
    pytest.param("yadgar-internal-ca", id="overwrites-the-internal-ca"),
    pytest.param("memory-tls", id="overwrites-memorys-serving-leaf"),
    pytest.param("heat-client-tls", id="overwrites-heats-platform-leaf"),
    pytest.param("heat-caller-tls", id="the-charts-default-a-dead-secret"),
]


@pytest.mark.parametrize("secret_name", HEAT_OWN_CERTIFICATE_SECRETS)
def test_heats_own_certificate_is_refused_while_the_platform_issues_leaves(tmp_path: Path, secret_name: str) -> None:
    """F1: the toggle is refused outright, whatever Secret it would write."""
    values = overlay(
        tmp_path / "heat-own-certificate.yaml",
        "heat:\n  clientCertificate:\n    create: true\n"
        f"    secretName: {secret_name}\n"
        "    issuerRef:\n      name: yadgar-internal-ca\n      kind: Issuer\n",
    )
    result = helm("template", "yadgar", str(CHART), *API_VERSIONS, "-f", str(ADOPTER_VALUES), "-f", str(values))
    assert result.returncode != 0, result.stdout[:500]
    assert HEAT_OWN_CERTIFICATE_REFUSAL in result.stderr, result.stderr
    assert f'writing the Secret "{secret_name}"' in result.stderr, result.stderr


# ── delta review of chart#161: the same toggle with `platform.certificates.create: false` ──
#
# A legitimate posture (heat's own Certificate exists for an install with no
# platform leaf for heat), so the toggle renders. But `internalCA.create` and the
# edge leaf still render, and before this check both names below rendered at
# exit 0 with two Certificates writing one Secret.
HEAT_OWN_SECRET_COLLISION = "a Secret the platform layer already writes"


def heat_own_certificate_without_platform_leaves(tmp_path: Path, secret_name: str) -> subprocess.CompletedProcess[str]:
    values = overlay(
        tmp_path / "heat-own-certificate-no-platform-leaves.yaml",
        "platform:\n  certificates:\n    create: false\n"
        "heat:\n  clientCertificate:\n    create: true\n"
        f"    secretName: {secret_name}\n"
        "    issuerRef:\n      name: yadgar-internal-ca\n      kind: Issuer\n",
    )
    return helm("template", "yadgar", str(CHART), *API_VERSIONS, "-f", str(ADOPTER_VALUES), "-f", str(values))


@pytest.mark.parametrize("secret_name", ["yadgar-internal-ca", "gateway-tls"])
def test_heats_own_certificate_may_not_write_the_ca_or_the_edge_secret(tmp_path: Path, secret_name: str) -> None:
    result = heat_own_certificate_without_platform_leaves(tmp_path, secret_name)
    assert result.returncode != 0, result.stdout[:500]
    assert HEAT_OWN_SECRET_COLLISION in result.stderr, result.stderr
    assert f'heat.clientCertificate.secretName is "{secret_name}"' in result.stderr, result.stderr


def test_heats_own_certificate_renders_without_platform_leaves(tmp_path: Path) -> None:
    """The bring-your-own posture: no platform leaves, heat's own Secret name."""
    result = heat_own_certificate_without_platform_leaves(tmp_path, "heat-caller-tls")
    assert result.returncode == 0, result.stderr
    documents = [d for d in yaml.safe_load_all(result.stdout) if isinstance(d, dict)]
    assert any(
        d.get("kind") == "Certificate" and (d.get("spec") or {}).get("secretName") == "heat-caller-tls" for d in documents
    ), "heat's own Certificate did not render, so this case proves nothing"


# ── yaadgaar #1333: heat's own Certificate may not write a Secret a bootstrap Job or operator mints ──
#
# `platform.certificates.create: false` leaves the bootstrap Job, the password
# hooks and the database operators running, so heat's `secretName` can still name a
# credential Secret that cert-manager would then overwrite with a leaf. Families,
# none a leaf: the Secrets the platform Job posts (literals in its script), every
# `<module>-db` Secret its operator or hook mints (mariadb-operator generates
# `database.passwordSecret` and `database.instance.rootPasswordSecret`; the
# `app-password-hook` mints `database.appPasswordSecret`; CloudNativePG mints
# memory-db's `<cluster>-app`, `-ca`, `-server` and `-replication`; mariadb-operator
# also mints `<host>-ca`, `-server-cert`, `-client-cert` and `-ca-bundle` for each
# MariaDB CR, because the CRs name no server or client CA Secret).
HEAT_OWN_BOOTSTRAP_SECRETS = [
    pytest.param("valkey-password", id="valkey-password"),
    pytest.param("admin-bootstrap-token", id="admin-token"),
    pytest.param("nats-auth", id="nats-auth"),
    pytest.param("nats-auth-gateway", id="nats-auth-gateway"),
    pytest.param("nats-auth-audit", id="nats-auth-audit"),
    pytest.param("iam-keys", id="iam-keys"),
    pytest.param("iam-db-password", id="iam-db-password"),
    pytest.param("heat-db-password", id="heat-db-password"),
    pytest.param("iam-db-mariadb-root", id="mariadb-root-password"),
    pytest.param("heat-db-mariadb-root", id="mariadb-root-password-heat"),
    pytest.param("iam-db-app-password", id="app-password-hook"),
    pytest.param("iam-db-mariadb-ca", id="mariadb-tls-ca"),
    pytest.param("heat-db-mariadb-server-cert", id="mariadb-tls-server-cert"),
    pytest.param("iam-db-mariadb-client-cert", id="mariadb-tls-client-cert"),
    pytest.param("task-db-mariadb-ca-bundle", id="mariadb-tls-ca-bundle"),
    pytest.param("memory-db-pg-app", id="cnpg-app"),
    pytest.param("memory-db-pg-ca", id="cnpg-ca"),
    pytest.param("memory-db-pg-server", id="cnpg-server"),
    pytest.param("memory-db-pg-replication", id="cnpg-replication"),
]
HEAT_OWN_MINTED_REFUSAL = "a Secret a bootstrap Job or a database operator (mariadb-operator, CloudNativePG) mints"


def assert_heat_own_secret_refused(tmp_path: Path, secret_name: str) -> None:
    result = heat_own_certificate_without_platform_leaves(tmp_path, secret_name)
    assert result.returncode != 0, result.stdout[:500]
    assert HEAT_OWN_MINTED_REFUSAL in result.stderr, result.stderr
    assert f'heat.clientCertificate.secretName is "{secret_name}"' in result.stderr, result.stderr


@pytest.mark.parametrize("secret_name", HEAT_OWN_BOOTSTRAP_SECRETS)
def test_heats_own_certificate_may_not_write_a_bootstrap_or_operator_minted_secret(
    tmp_path: Path, secret_name: str
) -> None:
    assert_heat_own_secret_refused(tmp_path, secret_name)


def test_a_mariadb_host_ending_in_rw_still_has_its_tls_secrets_refused(tmp_path: Path) -> None:
    """H1: the render checks allow a MariaDB host ending `-rw`, and mariadb-operator still mints its four TLS Secrets."""
    values = overlay(
        tmp_path / "heat-own-certificate-rw-mariadb-host.yaml",
        "platform:\n  certificates:\n    create: false\n"
        "iam-db:\n  database:\n    host: iam-db-rw\n"
        "heat:\n  clientCertificate:\n    create: true\n"
        "    secretName: iam-db-rw-server-cert\n"
        "    issuerRef:\n      name: yadgar-internal-ca\n      kind: Issuer\n",
    )
    result = helm("template", "yadgar", str(CHART), *API_VERSIONS, "-f", str(ADOPTER_VALUES), "-f", str(values))
    assert result.returncode != 0, result.stdout[:500]
    assert HEAT_OWN_MINTED_REFUSAL in result.stderr, result.stderr
    assert 'heat.clientCertificate.secretName is "iam-db-rw-server-cert"' in result.stderr, result.stderr


def test_the_parents_refused_list_covers_every_secret_the_bootstrap_job_posts(
    adopter: list[dict], tmp_path: Path
) -> None:
    """Reads the TEMPLATE'S list by behaviour: each name the rendered Job posts must be refused.

    The Job's `create <name> <<JSON` bodies are read off the `adopter` render,
    and heat's own Certificate is then pointed at each one. A name the Job posts
    and the parent does not refuse reddens here, and so does a Job that stops
    posting the expected five (the guard never passes over an empty set).
    """
    posted: set[str] = set()
    for document in adopter:
        if document.get("kind") != "Job":
            continue
        for container in document["spec"]["template"]["spec"]["containers"]:
            script = "".join(str(a) for a in container.get("args", []))
            posted.update(re.findall(r'"metadata":\{"name":"([a-z0-9-]+)"\}', script))
    expected = {"valkey-password", "nats-auth", "nats-auth-gateway", "nats-auth-audit", "iam-keys", "admin-bootstrap-token"}
    assert expected <= posted, posted
    for name in sorted(posted):
        sub = tmp_path / name
        sub.mkdir()
        assert_heat_own_secret_refused(sub, name)


# ── review of chart#161, F2: the heat-db presenter clause reads `heat.heatDb.enabled` ──
#
# With the lease store off, heat never dials heat-db, so a verifying heat-db with
# no presenting heat is not a refusal. The overlay also turns heat's heat-db TLS
# off, so the clause's own `tls.enabled` arm WOULD fire without the gate.
def test_a_verifying_heat_db_renders_while_heat_does_not_dial_it(tmp_path: Path) -> None:
    values = overlay(
        tmp_path / "heat-db-verifies-heat-db-off.yaml",
        "heat-db:\n  tls:\n    clientAuth: required\n    clientCaSecret: heat-db-tls\n    clientCaSecretKey: ca.crt\n"
        "heat:\n  heatDb:\n    enabled: false\n    tls:\n      enabled: false\n",
    )
    result = helm("template", "yadgar", str(CHART), *API_VERSIONS, "-f", str(ADOPTER_VALUES), "-f", str(values))
    assert result.returncode == 0, result.stderr
    assert "heat-db.tls.clientAuth is" not in result.stderr, result.stderr


# memory's THIRD dial (review of chart#152): `memory.queue.tls.clientCertSecret`.
# `queue` admits only `memory-caller` on EnqueueWrite (queue `src/service/caller.rs`
# `MEMORY`). memory 0.2.1 renders the hop only with `queue.host`/`port` set, so
# the overlay sets them as a live install does.
MEMORY_QUEUE_HOP = "memory:\n  queue:\n    host: queue\n    port: 50052\n    tls:\n      enabled: true\n      clientCertSecret: %s\n"


def test_memorys_queue_leaf_whose_common_name_queue_does_not_admit_refuses(tmp_path: Path) -> None:
    """The reviewer's case: `iam-client-tls` on memory's queue hop rendered exit 0."""
    values = overlay(tmp_path / "memory-queue-iams-leaf.yaml", MEMORY_QUEUE_HOP % "iam-client-tls")
    result = helm("template", "yadgar", str(CHART), *API_VERSIONS, "-f", str(ADOPTER_VALUES), "-f", str(values))
    assert result.returncode != 0, result.stdout
    assert 'memory.queue.tls.clientCertSecret names the Secret "iam-client-tls"' in result.stderr, result.stderr
    assert '"iam-caller"' in result.stderr, result.stderr
    assert '"memory-caller"' in result.stderr, result.stderr
    assert "EnqueueWrite" in result.stderr, result.stderr


def test_a_typo_in_memorys_queue_client_secret_refuses_against_the_leaf_map(tmp_path: Path) -> None:
    """PART 1 gathers the queue key too: a name that is not a leaf refuses."""
    values = overlay(tmp_path / "memory-queue-typo.yaml", MEMORY_QUEUE_HOP % "memroy-client-tls")
    result = helm("template", "yadgar", str(CHART), *API_VERSIONS, "-f", str(ADOPTER_VALUES), "-f", str(values))
    assert result.returncode != 0, result.stdout
    assert "memory.queue.tls.clientCertSecret" in result.stderr, result.stderr
    assert '"memroy-client-tls"' in result.stderr, result.stderr
    assert "is not a key of platform.certificates.leaves" in result.stderr, result.stderr


def test_memorys_own_leaf_on_the_queue_hop_renders(tmp_path: Path) -> None:
    """The green half: `memory-client-tls` (CN `memory-caller`) on the queue hop renders."""
    values = overlay(tmp_path / "memory-queue-own-leaf.yaml", MEMORY_QUEUE_HOP % "memory-client-tls")
    assert render(str(CHART), *API_VERSIONS, "-f", str(ADOPTER_VALUES), "-f", str(values))


# memory M19's FOURTH dial (yaadgaar #1434): `memory.embed.tls.clientCertSecret`,
# the leaf `memory` presents to `embed`. The parent gathers it BEFORE the memory
# release declares it (the tripwire, chart#152), so the memory pinned in this
# chart (0.3.2) has no such key and its schema refuses it. These cases vendor a
# memory whose schema declares the key, the shape the next release has, and
# render the parent over it. The gather reads through `default dict`, so a
# memory without the key still renders (every other test in this file).
MEMORY_EMBED_SCHEMA_WAS = '            "caSecretKey": {},\n            "domain": {}\n'
MEMORY_EMBED_SCHEMA_NOW = '            "caSecretKey": {},\n            "domain": {},\n            "clientCertSecret": {}\n'
MEMORY_EMBED_HOP = "memory:\n  embed:\n    tls:\n      clientCertSecret: %s\n"


def memory_declares_embed_client_cert(copy: Path) -> bool:
    """Whether the vendored memory tarball's schema declares `embed.tls.clientCertSecret`.

    Read from the parsed schema at `embed.tls`, not by text search: the key also
    appears under `queue.tls`, so a substring test would answer yes for 0.3.2.
    """
    tarballs = sorted(copy.glob("charts/memory-[0-9]*.tgz"))
    assert len(tarballs) == 1, [path.name for path in tarballs]
    with tarfile.open(tarballs[0], "r:gz") as archive:
        schema = json.loads(archive.extractfile("memory/values.schema.json").read())
    return "clientCertSecret" in schema["properties"]["embed"]["properties"]["tls"]["properties"]


def memory_embed_render(tmp_path: Path, name: str, leaf: str) -> subprocess.CompletedProcess[str]:
    copy = tmp_path / "vendored"
    copy.mkdir()
    copy = copy / "chart"
    shutil.copytree(CHART, copy)
    # IDEMPOTENT (yaadgaar 1441): a memory that already declares the key (the
    # release after the pinned 0.3.2, or a candidate vendored by `pre_pin_parent`)
    # needs no rewrite, and the WAS text occurs 0 times in it. Rewrite only when
    # the key is absent, then assert the key is declared either way, so the
    # refusals below can never come from the schema instead of the parent gather.
    if not memory_declares_embed_client_cert(copy):
        chart_with_a_vendored_member_rewritten_in_place(
            copy, "memory/values.schema.json", MEMORY_EMBED_SCHEMA_WAS, MEMORY_EMBED_SCHEMA_NOW, "memory"
        )
    assert memory_declares_embed_client_cert(copy), "the vendored memory schema must declare embed.tls.clientCertSecret"
    values = overlay(tmp_path / name, MEMORY_EMBED_HOP % leaf)
    return helm("template", "yadgar", str(copy), *API_VERSIONS, "-f", str(ADOPTER_VALUES), "-f", str(values))


def test_memorys_embed_leaf_whose_common_name_embed_does_not_admit_refuses(tmp_path: Path) -> None:
    """Another module's leaf on memory's embed key rendered exit 0 before the parent gathered the key."""
    result = memory_embed_render(tmp_path, "memory-embed-tags-leaf.yaml", "tag-client-tls")
    assert result.returncode != 0, result.stdout
    assert 'memory.embed.tls.clientCertSecret names the Secret "tag-client-tls"' in result.stderr, result.stderr
    assert '"tag-caller"' in result.stderr, result.stderr
    assert '"memory-caller"' in result.stderr, result.stderr


def test_a_typo_in_memorys_embed_client_secret_refuses_against_the_leaf_map(tmp_path: Path) -> None:
    """PART 1 gathers the embed key too: a name that is not a leaf refuses."""
    result = memory_embed_render(tmp_path, "memory-embed-typo.yaml", "memroy-client-tls")
    assert result.returncode != 0, result.stdout
    assert "memory.embed.tls.clientCertSecret" in result.stderr, result.stderr
    assert '"memroy-client-tls"' in result.stderr, result.stderr
    assert "is not a key of platform.certificates.leaves" in result.stderr, result.stderr


def test_memorys_own_leaf_on_the_embed_key_renders(tmp_path: Path) -> None:
    """The green half: `memory-client-tls` (CN `memory-caller`) on the embed key renders."""
    result = memory_embed_render(tmp_path, "memory-embed-own-leaf.yaml", "memory-client-tls")
    assert result.returncode == 0, result.stderr


def test_a_bring_your_own_cache_with_a_custom_tag_valkey_client_secret_has_no_false_refusal(tmp_path: Path) -> None:
    """`tag.valkey` carries `"runs" $valkeyRuns`: with `platform.valkey.create: false` the name is the adopter's own."""
    values = overlay(
        tmp_path / "bring-your-own-cache-tag-valkey.yaml",
        "platform:\n  valkey:\n    create: false\ntag:\n  valkey:\n    tls:\n      clientCertSecret: my-caches-client-tls\n",
    )
    assert render(str(CHART), *API_VERSIONS, "-f", str(ADOPTER_VALUES), "-f", str(values))


# ── B-U6 PART 1b: the six servers' own `tls.clientCaSecret` (ruling R7) ──────
#
# NO VENDORING NEEDED HERE, SAME AS PART 2 NOW THAT THE B-U5 CONTRACTS HAVE
# MERGED. `tls.clientCaSecret` and `tls.clientCaSecretKey` were rendered by
# the B-U5E expand, before either the contract or this unit's own work —
# measured 2026-10-08, both keys already render against the chart's CURRENT
# pins. `clientCaSecret` needs `clientCaSecretKey` set alongside it (the
# module's own render check); every case below sets both.

GRPC_SERVER_CLIENT_CA_SECRET_KEYS = [
    pytest.param("iam.tls.clientCaSecret", "iam:\n  tls:\n    clientCaSecret: %s\n    clientCaSecretKey: ca.crt\n", id="iam"),
    pytest.param("task.tls.clientCaSecret", "task:\n  tls:\n    clientCaSecret: %s\n    clientCaSecretKey: ca.crt\n", id="task"),
    pytest.param(
        "project.tls.clientCaSecret", "project:\n  tls:\n    clientCaSecret: %s\n    clientCaSecretKey: ca.crt\n", id="project"
    ),
    pytest.param(
        "iam-db.tls.clientCaSecret",
        "iam-db:\n  tls:\n    clientCaSecret: %s\n    clientCaSecretKey: ca.crt\n",
        id="iam-db",
    ),
    pytest.param(
        "task-db.tls.clientCaSecret",
        "task-db:\n  tls:\n    clientCaSecret: %s\n    clientCaSecretKey: ca.crt\n",
        id="task-db",
    ),
    pytest.param(
        "project-db.tls.clientCaSecret",
        "project-db:\n  tls:\n    clientCaSecret: %s\n    clientCaSecretKey: ca.crt\n",
        id="project-db",
    ),
    pytest.param("tag.tls.clientCaSecret", "tag:\n  tls:\n    clientCaSecret: %s\n    clientCaSecretKey: ca.crt\n", id="tag"),
    pytest.param(
        "tag-db.tls.clientCaSecret",
        "tag-db:\n  tls:\n    clientCaSecret: %s\n    clientCaSecretKey: ca.crt\n",
        id="tag-db",
    ),
    pytest.param(
        "memory.tls.clientCaSecret",
        "memory:\n  tls:\n    clientCaSecret: %s\n    clientCaSecretKey: ca.crt\n",
        id="memory",
    ),
    pytest.param(
        "memory-db.tls.clientCaSecret",
        "memory-db:\n  tls:\n    clientCaSecret: %s\n    clientCaSecretKey: ca.crt\n",
        id="memory-db",
    ),
    pytest.param(
        "agent-prompt.tls.clientCaSecret",
        "agent-prompt:\n  tls:\n    clientCaSecret: %s\n    clientCaSecretKey: ca.crt\n",
        id="agent-prompt",
    ),
    pytest.param(
        "agent-prompt-db.tls.clientCaSecret",
        "agent-prompt-db:\n  tls:\n    clientCaSecret: %s\n    clientCaSecretKey: ca.crt\n",
        id="agent-prompt-db",
    ),
    pytest.param(
        "block.tls.clientCaSecret",
        "block:\n  tls:\n    clientCaSecret: %s\n    clientCaSecretKey: ca.crt\n",
        id="block",
    ),
    pytest.param(
        "block-db.tls.clientCaSecret",
        "block-db:\n  tls:\n    clientCaSecret: %s\n    clientCaSecretKey: ca.crt\n",
        id="block-db",
    ),
    pytest.param(
        "audit.tls.clientCaSecret",
        "audit:\n  tls:\n    clientCaSecret: %s\n    clientCaSecretKey: ca.crt\n",
        id="audit",
    ),
    pytest.param(
        "audit-db.tls.clientCaSecret",
        "audit-db:\n  tls:\n    clientCaSecret: %s\n    clientCaSecretKey: ca.crt\n",
        id="audit-db",
    ),
    pytest.param(
        "heat.tls.clientCaSecret",
        "heat:\n  tls:\n    clientCaSecret: %s\n    clientCaSecretKey: ca.crt\n",
        id="heat",
    ),
    pytest.param(
        "heat-db.tls.clientCaSecret",
        "heat-db:\n  tls:\n    clientCaSecret: %s\n    clientCaSecretKey: ca.crt\n",
        id="heat-db",
    ),
]


@pytest.mark.parametrize(("key", "body_template"), GRPC_SERVER_CLIENT_CA_SECRET_KEYS)
def test_a_typo_in_a_clientcasecret_name_refuses_against_the_leaf_map(
    tmp_path: Path, key: str, body_template: str
) -> None:
    """B-U6 PART 1b: a `clientCaSecret` that is not a key of `platform.certificates.leaves` refuses.

    Directly against the real pin, no vendoring: see the module comment above.
    """
    values = overlay(tmp_path / "a-typo-d-client-ca-secret.yaml", body_template % "a-typo-d-name")
    result = helm("template", "yadgar", str(CHART), *API_VERSIONS, "-f", str(ADOPTER_VALUES), "-f", str(values))
    assert result.returncode != 0, result.stdout
    assert key in result.stderr, result.stderr
    assert '"a-typo-d-name"' in result.stderr, result.stderr
    assert "platform.certificates.leaves" in result.stderr, result.stderr


def test_the_internal_cas_own_secret_is_refused_by_name_as_a_clientcasecret(tmp_path: Path) -> None:
    """THE DANGEROUS NAME, refused by its own sentence rather than the generic typo one.

    `yadgar-internal-ca` is `platform.internalCA.name` — the CA's OWN
    Certificate, which carries the CA's PRIVATE KEY — never a leaf. Only `iam`
    here, as the representative case; the other five servers share the same
    clause in `_validate.tpl`.
    """
    values = overlay(
        tmp_path / "clientcasecret-is-the-ca-itself.yaml",
        "iam:\n  tls:\n    clientCaSecret: yadgar-internal-ca\n    clientCaSecretKey: ca.crt\n",
    )
    result = helm("template", "yadgar", str(CHART), *API_VERSIONS, "-f", str(ADOPTER_VALUES), "-f", str(values))
    assert result.returncode != 0, result.stdout
    assert "iam.tls.clientCaSecret" in result.stderr, result.stderr
    assert '"yadgar-internal-ca"' in result.stderr, result.stderr
    assert "holds the CA's private key" in result.stderr, result.stderr
    # THE GENERIC MESSAGE DOES NOT ALSO FIRE — one problem, one sentence.
    assert "cert-manager never creates" not in result.stderr, result.stderr


def test_the_internal_cas_own_secret_refuses_even_with_certificates_create_false(tmp_path: Path) -> None:
    """THE RESTRUCTURE'S OWN RED CASE (coordinator review 2026-10-09): this check sits outside
    `platform.certificates.create`, so it fires on `platform.internalCA.create: true` alone.

    `platform.certificates.create: false` here — an adopter bringing their own
    leaves — would make the GENERIC not-a-leaf check inert (no `leaves` to
    check against), but the CA's own Secret is dangerous regardless of who
    issues the leaves, because `platform.internalCA.create` is what mints it.
    """
    values = overlay(
        tmp_path / "internalca-true-certs-create-false.yaml",
        "platform:\n  certificates:\n    create: false\n"
        "iam:\n  tls:\n    clientCaSecret: yadgar-internal-ca\n    clientCaSecretKey: ca.crt\n",
    )
    result = helm("template", "yadgar", str(CHART), *API_VERSIONS, "-f", str(ADOPTER_VALUES), "-f", str(values))
    assert result.returncode != 0, result.stdout
    assert "iam.tls.clientCaSecret" in result.stderr, result.stderr
    assert '"yadgar-internal-ca"' in result.stderr, result.stderr
    assert "holds the CA's private key" in result.stderr, result.stderr


def test_a_real_leaf_name_as_a_clientcasecret_does_not_refuse(tmp_path: Path) -> None:
    """THE MUTATION CHECK'S GREEN HALF: any real leaf key renders a usable bundle.

    `iam-db-tls` is a different server's OWN serving leaf, not `iam`'s — which
    is the point: `_validate.tpl`'s comment states that any leaf's Secret
    carries the same CA's `ca.crt`, so this is not a coincidence the test
    should hide behind `iam`'s own leaf.
    """
    values = overlay(
        tmp_path / "a-real-leaf-as-client-ca.yaml",
        "iam:\n  tls:\n    clientCaSecret: iam-db-tls\n    clientCaSecretKey: ca.crt\n",
    )
    documents = render(str(CHART), *API_VERSIONS, "-f", str(ADOPTER_VALUES), "-f", str(values))
    assert documents


def test_platform_enabled_false_does_not_check_a_clientcasecret_against_the_leaf_map(tmp_path: Path) -> None:
    """B-U6 PART 1b's SKIP, mirroring PART 1's: `platform.enabled: false` empties `.Subcharts`."""
    values = overlay(
        tmp_path / "platform-off-with-a-dangerous-client-ca-secret.yaml",
        "platform:\n  enabled: false\niam:\n  tls:\n    clientCaSecret: yadgar-internal-ca\n    clientCaSecretKey: ca.crt\n",
    )
    documents = render(str(CHART), *API_VERSIONS, "-f", str(EXPLICIT_TLS), "-f", str(values))
    assert documents, "rendered nothing, so this case is not exercising a real install"


# THE OPPOSITE DIRECTION OF PART 1b (ADR-0885, ledger 1403): `$upstreamCaSecrets`
# gathers the bundle a CLIENT verifies the broker or the cache against —
# `gateway.nats.tls.caSecret`, `gateway.valkey.tls.caSecret` and
# `iam.nats.tls.caSecret` — checked against the same leaf map, with its own
# message naming what each one verifies rather than "a caller".
UPSTREAM_CLIENT_CA_SECRET_KEYS = [
    pytest.param(
        "gateway.nats.tls.caSecret",
        "gateway:\n  nats:\n    tls:\n      caSecret: a-typo-d-name\n",
        "verifies the broker against",
        id="gateway-nats",
    ),
    pytest.param(
        "gateway.valkey.tls.caSecret",
        "gateway:\n  valkey:\n    tls:\n      caSecret: a-typo-d-name\n",
        "verifies the cache against",
        id="gateway-valkey",
    ),
    pytest.param(
        "iam.nats.tls.caSecret",
        "iam:\n  nats:\n    tls:\n      caSecret: a-typo-d-name\n",
        "verifies the broker against",
        id="iam-nats",
    ),
    # audit P7: the broker's third client (audit AU6).
    pytest.param(
        "audit.nats.tls.caSecret",
        "audit:\n  nats:\n    tls:\n      caSecret: a-typo-d-name\n",
        "verifies the broker against",
        id="audit-nats",
    ),
]


@pytest.mark.parametrize(("key", "overlay_body", "verifies_substring"), UPSTREAM_CLIENT_CA_SECRET_KEYS)
def test_a_typo_in_an_upstream_ca_secret_name_refuses_against_the_leaf_map(
    tmp_path: Path, key: str, overlay_body: str, verifies_substring: str
) -> None:
    """B-U6 PART 1b's new, opposite-direction check: a mistyped upstream `caSecret` refuses.

    Unconditional on the dial's own `tls.enabled`, the same as `$clientCaSecrets`
    above: a named bundle is checked against the leaf map whether or not the
    hop that would use it is turned on.
    """
    values = overlay(tmp_path / "a-typo-d-upstream-ca-secret.yaml", overlay_body)
    result = helm("template", "yadgar", str(CHART), *API_VERSIONS, "-f", str(ADOPTER_VALUES), "-f", str(values))
    assert result.returncode != 0, result.stdout
    assert key in result.stderr, result.stderr
    assert '"a-typo-d-name"' in result.stderr, result.stderr
    assert "platform.certificates.leaves" in result.stderr, result.stderr
    assert verifies_substring in result.stderr, result.stderr


def test_the_real_nats_and_valkey_ca_secret_defaults_do_not_refuse(tmp_path: Path) -> None:
    """THE MUTATION CHECK'S GREEN HALF: the adopter render's own defaults are all real leaves.

    `gateway.nats.tls.caSecret` and `iam.nats.tls.caSecret` default to
    `nats-tls`; `gateway.valkey.tls.caSecret` defaults to `valkey-tls`. Both
    are keys of `platform.certificates.leaves` (B-L1), so the new check stays
    silent on the estate's own defaults with no overlay at all.
    """
    documents = adopter_render()
    assert documents


def test_a_bring_your_own_broker_names_its_own_ca_with_no_false_refusal(tmp_path: Path) -> None:
    """THE FALSE-POSITIVE THIS CHECK MUST NOT CREATE: `platform.nats.create: false` is bring-your-own.

    MEASURED BEFORE `.runs` EXISTED: `platform.nats.create: false` plus a
    `gateway.nats.tls.caSecret` naming the adopter's OWN external broker's CA
    — correctly NOT a key of `platform.certificates.leaves`, because this
    chart never issues it — rendered exit 1, refusing a correct
    configuration. `test_the_parent_refuses_a_renamed_iam_keys_secret`'s own
    docstring states why that is worse than no check: "a refusal that fires
    on a correct configuration is worse than none."
    """
    values = overlay(
        tmp_path / "bring-your-own-broker.yaml",
        "platform:\n  nats:\n    create: false\ngateway:\n  nats:\n    tls:\n      caSecret: my-broker-ca\n",
    )
    documents = render(str(CHART), *API_VERSIONS, "-f", str(ADOPTER_VALUES), "-f", str(values))
    assert documents


def test_the_internal_cas_own_secret_is_refused_by_name_as_an_upstream_ca_secret(tmp_path: Path) -> None:
    """THE DANGEROUS NAME, refused by its own sentence, same as PART 1b's `$clientCaSecrets` case.

    `yadgar-internal-ca` is `platform.internalCA.name` — the CA's OWN
    Certificate, which carries the CA's PRIVATE KEY — never a leaf, whichever
    direction the bundle verifies. Only `gateway.nats.tls.caSecret` here, as
    the representative case; the other two `$upstreamCaSecrets` entries share
    the same clause in `_validate.tpl`.
    """
    values = overlay(
        tmp_path / "upstream-ca-secret-is-the-ca-itself.yaml",
        "gateway:\n  nats:\n    tls:\n      caSecret: yadgar-internal-ca\n",
    )
    result = helm("template", "yadgar", str(CHART), *API_VERSIONS, "-f", str(ADOPTER_VALUES), "-f", str(values))
    assert result.returncode != 0, result.stdout
    assert "gateway.nats.tls.caSecret" in result.stderr, result.stderr
    assert '"yadgar-internal-ca"' in result.stderr, result.stderr
    assert "holds the CA's private key" in result.stderr, result.stderr
    assert "verifies the broker" in result.stderr, result.stderr
    # THE GENERIC MESSAGE DOES NOT ALSO FIRE — one problem, one sentence.
    assert "cert-manager never creates" not in result.stderr, result.stderr


def test_the_internal_cas_own_secret_refuses_as_an_upstream_ca_secret_even_with_certificates_create_false(
    tmp_path: Path,
) -> None:
    """THE SAME CARVE-OUT PART 1b's `$clientCaSecrets` CASE HAS: this check sits outside
    `platform.certificates.create` too, so it fires on the dangerous name alone.
    """
    values = overlay(
        tmp_path / "upstream-ca-secret-is-the-ca-itself-certs-create-false.yaml",
        "platform:\n  certificates:\n    create: false\n"
        "gateway:\n  nats:\n    tls:\n      caSecret: yadgar-internal-ca\n",
    )
    result = helm("template", "yadgar", str(CHART), *API_VERSIONS, "-f", str(ADOPTER_VALUES), "-f", str(values))
    assert result.returncode != 0, result.stdout
    assert "gateway.nats.tls.caSecret" in result.stderr, result.stderr
    assert '"yadgar-internal-ca"' in result.stderr, result.stderr
    assert "holds the CA's private key" in result.stderr, result.stderr


# ── B-U6 PART 3: NATS and valkey, whose TLS keys are `platform`-owned ────────

# NATS NEEDS NO VENDORED-LINE REWRITE SINCE `platform` B-N2 (ledger 925): platform
# renders the broker's TLS itself, so each NATS case below states a posture
# platform's OWN contract accepts — the platform switch plus the upstream keys
# that agree with it — and the parent's cross-check is the only refusal left.
NATS_UPSTREAM_TLS = (
    "    config:\n      nats:\n        tls:\n          enabled: true\n          secretName: nats-tls\n"
)
NATS_UPSTREAM_VERIFIED_TLS = (
    "    config:\n      nats:\n        tls:\n          enabled: true\n          secretName: nats-tls\n"
    "          merge:\n            verify: true\n            ca_file: /etc/nats-certs/nats/ca.crt\n"
)
# NO `$tlsUnrendered` REWRITE CONSTANTS LEFT (platform chart-followup for
# B-N2 + B-V2, ledger 925/1402): `platform` renders `nats.tls.clientAuth`,
# the `enabled`/`plaintext` switches, and `valkey.tls.clientAuth` for real
# now — none of those lines exist in `render-checks.yaml` to vendor-rewrite
# any more, and every test below that used to lift one renders the real
# pinned `platform` directly instead.


def test_nats_clientauth_required_with_a_client_not_presenting_refuses(tmp_path: Path) -> None:
    """NATS has no `optional` mode (ADR-0854): its only enforced value is `required`.

    `platform` B-N2's own contract accepts the posture below (TLS on, `verify`
    against the leaf's CA, no `allow_non_tls`), so the parent's refusal is the
    one that arrives — no vendored line is rewritten.
    """
    values = overlay(
        tmp_path / "nats-required-no-presenter.yaml",
        "platform:\n  nats:\n    tls:\n      enabled: true\n      clientAuth: required\n"
        + NATS_UPSTREAM_VERIFIED_TLS
        + "gateway:\n  nats:\n    tls:\n      enabled: false\n"
        "iam:\n  nats:\n    tls:\n      enabled: false\n",
    )
    result = helm("template", "yadgar", str(CHART), *API_VERSIONS, "-f", str(ADOPTER_VALUES), "-f", str(values))
    assert result.returncode != 0, result.stdout
    assert 'platform.nats.tls.clientAuth is "required"' in result.stderr, result.stderr
    assert "gateway.nats.tls.enabled is false" in result.stderr, result.stderr
    assert "iam.nats.tls.enabled is false" in result.stderr, result.stderr


def test_a_nats_client_auth_case_where_only_one_caller_presents(tmp_path: Path) -> None:
    """MUTANT-KILLER (coordinator review 2026-10-09): `or`, not `and`, between the two callers.

    Both false already reddens the test above; a mutant that narrowed the
    clause's `or (not $gatewayEnabled) (not $iamEnabled)` to `and` would still
    pass it, because both sides being false satisfies `and` too. Exactly one
    side false is the only input that tells the two operators apart.
    """
    # NO VENDORED EDIT (ledger 1402): `gateway` 0.11.x renders `nats.tls.enabled:
    # true` itself (B-N3), so its old self-refusal line is gone, and `platform`
    # B-N2 accepts this posture through its own contract.
    values = overlay(
        tmp_path / "nats-required-one-presenter.yaml",
        "platform:\n  nats:\n    tls:\n      enabled: true\n      clientAuth: required\n"
        + NATS_UPSTREAM_VERIFIED_TLS
        + "gateway:\n  nats:\n    tls:\n      enabled: true\n"
        "iam:\n  nats:\n    tls:\n      enabled: false\n",
    )
    result = helm("template", "yadgar", str(CHART), *API_VERSIONS, "-f", str(ADOPTER_VALUES), "-f", str(values))
    assert result.returncode != 0, result.stdout
    assert 'platform.nats.tls.clientAuth is "required"' in result.stderr, result.stderr
    assert "gateway.nats.tls.enabled is true" in result.stderr, result.stderr
    assert "iam.nats.tls.enabled is false" in result.stderr, result.stderr


def test_valkey_clientauth_with_its_one_client_not_presenting_refuses(tmp_path: Path) -> None:
    """valkey's `clientAuth` set is `off | optional | required`, unlike NATS's two-way one.

    NO VENDORED REWRITE ANY MORE (platform chart-followup, B-V2): `platform`
    renders `valkey.tls.clientAuth` for real, so this renders the real pinned
    `platform` directly and reaches B-U6 Part 3's own agreement check without
    lifting anything first.
    """
    values = overlay(
        tmp_path / "valkey-clientauth-no-presenter.yaml",
        "platform:\n  valkey:\n    tls:\n      clientAuth: optional\ngateway:\n  valkey:\n    tls:\n      enabled: false\n",
    )
    result = helm("template", "yadgar", str(CHART), *API_VERSIONS, "-f", str(ADOPTER_VALUES), "-f", str(values))
    assert result.returncode != 0, result.stdout
    assert 'platform.valkey.tls.clientAuth is "optional"' in result.stderr, result.stderr
    assert "gateway.valkey.tls.enabled is false" in result.stderr, result.stderr


def test_valkey_plaintext_false_with_its_one_client_still_in_cleartext_refuses(tmp_path: Path) -> None:
    """A TRANSPORT-COMPATIBILITY check rather than an identity one, grouped with PART 3's others.

    `platform.valkey.tls.plaintext: false` means the cache accepts TLS only;
    `gateway.valkey.tls.enabled: false` means its one client still dials
    cleartext. Nobody here presents a WRONG certificate — the connection would
    never reach the TLS handshake at all.
    """
    values = overlay(
        tmp_path / "valkey-plaintext-false-client-cleartext.yaml",
        # `enabled: true` IS NOW REQUIRED ALONGSIDE `plaintext: false` (platform
        # chart-followup, B-V2): `platform`'s own render-checks.yaml refuses
        # `enabled: false` + `plaintext: false` together as a listener-less
        # cache before this B-U6 Part 3 agreement check ever runs.
        "platform:\n  valkey:\n    tls:\n      enabled: true\n      plaintext: false\ngateway:\n  valkey:\n    tls:\n      enabled: false\n",
    )
    # NO VENDORED REWRITE ANY MORE (platform chart-followup, B-V2): `platform`
    # renders `valkey.tls.plaintext` for real, so this is the real pinned
    # `platform`, direct.
    result = helm("template", "yadgar", str(CHART), *API_VERSIONS, "-f", str(ADOPTER_VALUES), "-f", str(values))
    assert result.returncode != 0, result.stdout
    assert "platform.valkey.tls.plaintext is false" in result.stderr, result.stderr
    assert "gateway.valkey.tls.enabled is false" in result.stderr, result.stderr


def test_nats_enabled_with_no_allow_non_tls_and_a_client_in_cleartext_refuses(tmp_path: Path) -> None:
    """`platform.nats.config.merge.allow_non_tls` is the REAL upstream key (coordinator review 2026-10-09,
    plan-final.md B-N2), confirmed against the plan and against `platform.nats.tls`'s own CLOSED
    schema: `platform.nats.tls.allowNonTls` — this clause's first, assumed name — is refused by
    `platform`'s own schema before this template ever runs (`additional properties 'allowNonTls' not
    allowed`), so that spelling could never have been used even once B-N2 landed.
    """
    values = overlay(
        tmp_path / "nats-enabled-no-allow-non-tls.yaml",
        'platform:\n  nats:\n    tls:\n      enabled: true\n      clientAuth: "off"\n'
        + NATS_UPSTREAM_TLS
        + "gateway:\n  nats:\n    tls:\n      enabled: false\n"
        "iam:\n  nats:\n    tls:\n      enabled: false\n",
    )
    result = helm("template", "yadgar", str(CHART), *API_VERSIONS, "-f", str(ADOPTER_VALUES), "-f", str(values))
    assert result.returncode != 0, result.stdout
    assert "platform.nats.tls.enabled is true" in result.stderr, result.stderr
    assert "platform.nats.config.merge.allow_non_tls is not true" in result.stderr, result.stderr
    assert "gateway.nats.tls.enabled is false" in result.stderr, result.stderr
    assert "iam.nats.tls.enabled is false" in result.stderr, result.stderr


def test_nats_enabled_with_allow_non_tls_true_does_not_refuse(tmp_path: Path) -> None:
    """THE MUTATION CHECK'S GREEN HALF: the real escape, used correctly, renders.

    The same posture as the red case above — accepted by `platform` B-N2's own
    contract, no vendored line rewritten — with `platform.nats.config.merge.allow_non_tls: true`
    and BOTH clients still in cleartext. If this clause's `or` were a mutant
    that always refused, this would redden too; it does not.
    """
    values = overlay(
        tmp_path / "nats-enabled-allow-non-tls-true.yaml",
        'platform:\n  nats:\n    tls:\n      enabled: true\n      clientAuth: "off"\n'
        + NATS_UPSTREAM_TLS
        + "      merge:\n        allow_non_tls: true\n"
        "gateway:\n  nats:\n    tls:\n      enabled: false\n"
        "iam:\n  nats:\n    tls:\n      enabled: false\n",
    )
    documents = render(str(CHART), *API_VERSIONS, "-f", str(ADOPTER_VALUES), "-f", str(values))
    assert documents


# ADR-0885 (ledger 1403): "ENABLED" ALONE IS NOT "PRESENTS A CERTIFICATE" for
# NATS and valkey either — the same gap PART 2's `$callerSecret` closed for
# the six gRPC servers. Each case below turns BOTH `tls.enabled` flags on (so
# the two cases above's premise is satisfied) and empties one presenting
# client's own leaf-secret key instead.
NATS_CLIENTAUTH_EMPTY_SECRET_CASES = [
    pytest.param(
        # `gateway.clientCertificate.secret` stays at its default `""`;
        # `iam.nats.tls.clientCertSecret` stays at its default, real leaf.
        "platform:\n  nats:\n    tls:\n      enabled: true\n      clientAuth: required\n"
        + NATS_UPSTREAM_VERIFIED_TLS
        + "gateway:\n  nats:\n    tls:\n      enabled: true\n"
        "iam:\n  nats:\n    tls:\n      enabled: true\n",
        'gateway.clientCertificate.secret is ""',
        id="gateway-empty",
    ),
    pytest.param(
        # `gateway.clientCertificate.secret` named at a real leaf, nested under
        # the SAME top-level `gateway:` mapping as its `nats.tls.enabled`, and
        # likewise `iam.nats.tls.clientCertSecret` under the same `iam:`
        # mapping as its `enabled` — two top-level keys of the same name in
        # one YAML overlay would have the second clobber the first.
        "platform:\n  nats:\n    tls:\n      enabled: true\n      clientAuth: required\n"
        + NATS_UPSTREAM_VERIFIED_TLS
        + "gateway:\n  nats:\n    tls:\n      enabled: true\n"
        "  clientCertificate:\n    secret: gateway-client-tls\n"
        "iam:\n  nats:\n    tls:\n      enabled: true\n      clientCertSecret: \"\"\n",
        'iam.nats.tls.clientCertSecret is ""',
        id="iam-empty",
    ),
]


@pytest.mark.parametrize(("overlay_body", "empty_secret_substring"), NATS_CLIENTAUTH_EMPTY_SECRET_CASES)
def test_nats_clientauth_required_with_an_empty_presenting_secret_refuses(
    tmp_path: Path, overlay_body: str, empty_secret_substring: str
) -> None:
    """B-U6 PART 3's new secret-presence check: both NATS clients `tls.enabled`, one secret empty.

    With both `nats.tls.enabled` true the OLD half of this clause's `or` is
    false on both arms — this reaches the refusal on the NEW half alone.
    """
    values = overlay(tmp_path / "nats-required-empty-presenting-secret.yaml", overlay_body)
    result = helm(
        "template", "yadgar", str(CHART), *API_VERSIONS,
        "-f", str(ADOPTER_VALUES), "-f", str(gateway_presents_nothing(tmp_path)), "-f", str(values),
    )
    assert result.returncode != 0, result.stdout
    assert 'platform.nats.tls.clientAuth is "required"' in result.stderr, result.stderr
    assert "gateway.nats.tls.enabled is true" in result.stderr, result.stderr
    assert "iam.nats.tls.enabled is true" in result.stderr, result.stderr
    assert empty_secret_substring in result.stderr, result.stderr


def test_nats_clientauth_required_with_both_clients_presenting_does_not_refuse(tmp_path: Path) -> None:
    """THE MUTATION CHECK'S GREEN HALF: both clients enabled AND both secrets named.

    Same posture as the two red cases above, with `gateway.clientCertificate.secret`
    named at a real leaf and `iam.nats.tls.clientCertSecret` left at its own
    real default. If the new secret check's `or` arms were mutated to always
    fire, this would redden too; it does not.
    """
    values = overlay(
        tmp_path / "nats-required-both-present.yaml",
        "platform:\n  nats:\n    tls:\n      enabled: true\n      clientAuth: required\n"
        + NATS_UPSTREAM_VERIFIED_TLS
        + "gateway:\n  nats:\n    tls:\n      enabled: true\n"
        "  clientCertificate:\n    secret: gateway-client-tls\n"
        "iam:\n  nats:\n    tls:\n      enabled: true\n"
        + AUDIT_PRESENTS_TO_THE_BROKER,
    )
    documents = render(str(CHART), *API_VERSIONS, "-f", str(ADOPTER_VALUES), "-f", str(values))
    assert documents


# audit P7: `audit` IS THE BROKER'S THIRD CLIENT (audit AU6, ADR-1697). It presents
# one leaf on both its hops, `audit.auditDb.tls.clientCertSecret`
# (`audit-client-tls`, `platform` 0.3.2), and its chart ships no
# `nats.tls.caSecret` default, so a TLS broker dial names the broker's CA.
AUDIT_PRESENTS_TO_THE_BROKER = (
    "audit:\n  nats:\n    tls:\n      enabled: true\n      caSecret: nats-tls\n      caSecretKey: ca.crt\n"
    "  auditDb:\n    tls:\n      clientCertSecret: audit-client-tls\n"
)
NATS_REQUIRED_GATEWAY_AND_IAM_PRESENT = (
    "platform:\n  nats:\n    tls:\n      enabled: true\n      clientAuth: required\n"
    + NATS_UPSTREAM_VERIFIED_TLS
    + "gateway:\n  nats:\n    tls:\n      enabled: true\n"
    "  clientCertificate:\n    secret: gateway-client-tls\n"
    "iam:\n  nats:\n    tls:\n      enabled: true\n"
)
AUDIT_NATS_CLIENTAUTH_CASES = [
    pytest.param(
        # the adopter sources' own posture: `audit.nats.tls.enabled: false`.
        "",
        "audit.nats.tls.enabled is false",
        id="audit-cleartext",
    ),
    pytest.param(
        "audit:\n  nats:\n    tls:\n      enabled: true\n      caSecret: nats-tls\n      caSecretKey: ca.crt\n"
        '  auditDb:\n    tls:\n      clientCertSecret: ""\n',
        'audit.auditDb.tls.clientCertSecret is ""',
        id="audit-empty",
    ),
]


@pytest.mark.parametrize(("audit_body", "expected_substring"), AUDIT_NATS_CLIENTAUTH_CASES)
def test_nats_clientauth_required_with_audit_not_presenting_refuses(
    tmp_path: Path, audit_body: str, expected_substring: str
) -> None:
    """audit P7: gateway and iam both present, and `audit` does not.

    The gateway-and-iam clause stays silent here, so the refusal is the audit
    clause's alone: the posture argocd would hit if it pinned this parent
    without the audit values (yaadgaar #840 item 3).
    """
    values = overlay(tmp_path / "nats-required-audit-absent.yaml", NATS_REQUIRED_GATEWAY_AND_IAM_PRESENT + audit_body)
    result = helm("template", "yadgar", str(CHART), *API_VERSIONS, "-f", str(ADOPTER_VALUES), "-f", str(values))
    assert result.returncode != 0, result.stdout
    assert 'platform.nats.tls.clientAuth is "required"' in result.stderr, result.stderr
    assert "audit — the broker's third client" in result.stderr, result.stderr
    assert expected_substring in result.stderr, result.stderr
    assert "NATS's only two clients" not in result.stderr, result.stderr


def test_nats_tls_only_with_audit_in_cleartext_refuses(tmp_path: Path) -> None:
    """audit P7: the transport clause for the third client. gateway and iam dial TLS."""
    values = overlay(
        tmp_path / "nats-tls-only-audit-cleartext.yaml",
        'platform:\n  nats:\n    tls:\n      enabled: true\n      clientAuth: "off"\n'
        + NATS_UPSTREAM_TLS
        + "gateway:\n  nats:\n    tls:\n      enabled: true\n"
        "iam:\n  nats:\n    tls:\n      enabled: true\n",
    )
    result = helm("template", "yadgar", str(CHART), *API_VERSIONS, "-f", str(ADOPTER_VALUES), "-f", str(values))
    assert result.returncode != 0, result.stdout
    assert "audit.nats.tls.enabled is false" in result.stderr, result.stderr
    assert "platform.nats.config.merge.allow_non_tls is not true" in result.stderr, result.stderr
    assert "gateway.nats.tls.enabled is" not in result.stderr, result.stderr


def test_valkey_clientauth_with_an_empty_presenting_secret_refuses(tmp_path: Path) -> None:
    """THE SAME NEW CHECK FOR valkey: `tls.enabled` true, `clientCertificate.secret` empty.

    `gateway.clientCertificate.secret` stays at its default `""`, so the OLD
    half of this clause's `or` is false (enabled is true) and the refusal
    arrives on the NEW half alone.
    """
    values = overlay(
        tmp_path / "valkey-clientauth-empty-presenting-secret.yaml",
        "platform:\n  valkey:\n    tls:\n      clientAuth: optional\ngateway:\n  valkey:\n    tls:\n      enabled: true\n",
    )
    result = helm(
        "template", "yadgar", str(CHART), *API_VERSIONS,
        "-f", str(ADOPTER_VALUES), "-f", str(gateway_presents_nothing(tmp_path)), "-f", str(values),
    )
    assert result.returncode != 0, result.stdout
    assert 'platform.valkey.tls.clientAuth is "optional"' in result.stderr, result.stderr
    assert "gateway.valkey.tls.enabled is true" in result.stderr, result.stderr
    assert 'gateway.clientCertificate.secret is ""' in result.stderr, result.stderr


def test_valkey_clientauth_with_a_real_presenting_secret_does_not_refuse(tmp_path: Path) -> None:
    """THE MUTATION CHECK'S GREEN HALF: `tls.enabled` true AND a real leaf named."""
    values = overlay(
        tmp_path / "valkey-clientauth-real-presenting-secret.yaml",
        "platform:\n  valkey:\n    tls:\n      clientAuth: optional\n"
        "gateway:\n  valkey:\n    tls:\n      enabled: true\n"
        "  clientCertificate:\n    secret: gateway-client-tls\n",
    )
    documents = render(str(CHART), *API_VERSIONS, "-f", str(ADOPTER_VALUES), "-f", str(values))
    assert documents
