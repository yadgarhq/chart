"""yaadgaar #1307: the client-leaf tripwire test is itself tested.

`test_every_client_leaf_key_a_pinned_subchart_declares_is_gathered` (chart#152)
guards the day a module release adds a client-leaf key the parent does not
gather. Each case below feeds `client_leaf_tripwire` a SYNTHETIC values / schema /
template / archive that the first version of that test let through, so a hole
in the tripwire goes red here rather than being found by a later review.
"""

from __future__ import annotations

import io
import json
import tarfile
from pathlib import Path

import pytest
import yaml

import client_leaf_tripwire as tripwire

CHART = Path(__file__).resolve().parents[2] / "chart"


def leaf_entry(key: str, runs: str = "true", expect: str = "x-caller", extra: str = "") -> str:
    return (
        f'{{{{- $clientSecrets = append $clientSecrets (dict "key" "{key}" "name" $n '
        f'"runs" {runs} "expect" "{expect}" "gate" ""{extra}) -}}}}\n'
    )


def archive(files: dict[str, str]) -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as bundle:
        for name, text in files.items():
            raw = text.encode()
            info = tarfile.TarInfo(name)
            info.size = len(raw)
            bundle.addfile(info, io.BytesIO(raw))
    return buffer.getvalue()


# ── gap 1: the suffix match is too narrow ─────────────────────────────────────
@pytest.mark.parametrize(
    "values",
    [
        {"x": {"mtls": {"clientCertSecret": ""}}},
        {"tls": {"client": {"certSecret": ""}}},
        {"tls": {"clientSecret": ""}},
        {"clientCertificate": {"secretName": ""}},
        {"tls": {"clientCertSecretName": ""}},
    ],
    ids=["mtls-clientCertSecret", "client-certSecret", "clientSecret", "clientCertificate-secretName", "clientCertSecretName"],
)
def test_a_client_leaf_key_with_another_name_shape_is_declared(values: dict) -> None:
    assert tripwire.declared_from_documents("m", values, {}), values


@pytest.mark.parametrize("name", ["clientCaSecret", "clientCaSecretKey", "clientCertSecretKey", "clientKeySecretKey"])
def test_a_key_that_is_not_a_leaf_name_is_not_declared(name: str) -> None:
    assert tripwire.declared_from_documents("m", {"tls": {name: ""}}, {}) == []


@pytest.mark.parametrize("module", ["clientCache", "clientCa"])
def test_a_leaf_below_a_segment_that_merely_starts_like_the_ca_key_is_declared(module: str) -> None:
    """The CA exclusion matches the LAST segment only, anchored: `memory.clientCache.tls.clientCertSecret`
    and `memory.clientCa.tls.clientCertSecret` are leaves."""
    assert tripwire.declared_from_documents("memory", {module: {"tls": {"clientCertSecret": ""}}}, {})


@pytest.mark.parametrize("name", ["clientCache", "clientCaches"])
def test_a_last_segment_that_merely_starts_like_the_ca_key_is_declared(name: str) -> None:
    assert tripwire.declared_from_documents("memory", {"tls": {name + "Secret": ""}}, {})


def test_a_leaf_with_client_in_an_ancestor_segment_is_declared() -> None:
    """`x.client.tls.secretName`: `client` sits two levels above the last segment."""
    assert tripwire.declared_from_documents("x", {"client": {"tls": {"secretName": ""}}}, {})


def test_a_client_ca_ancestor_does_not_make_its_secret_a_leaf() -> None:
    assert tripwire.declared_from_documents("x", {"clientCa": {"tls": {"secretName": ""}}}, {}) == []


# ── gap 2: the schema walk reads only `properties` ────────────────────────────
LEAF = {"tls": {"type": "object", "properties": {"clientCertSecret": {"type": "string"}}}}
SCHEMAS = {
    "ref-defs": {"properties": {"a": {"$ref": "#/$defs/t"}}, "$defs": {"t": {"properties": LEAF}}},
    "ref-definitions": {"properties": {"a": {"$ref": "#/definitions/t"}}, "definitions": {"t": {"properties": LEAF}}},
    "items": {"properties": {"a": {"type": "array", "items": {"properties": LEAF}}}},
    "allOf": {"properties": {"a": {"allOf": [{"properties": LEAF}]}}},
    "anyOf": {"properties": {"a": {"anyOf": [{"properties": LEAF}]}}},
    "oneOf": {"properties": {"a": {"oneOf": [{"properties": LEAF}]}}},
    "patternProperties": {"properties": {"a": {"patternProperties": {"^x-": {"properties": LEAF}}}}},
    "additionalProperties": {"properties": {"a": {"additionalProperties": {"properties": LEAF}}}},
    "if-then-else": {"properties": {"a": {"if": {}, "then": {"properties": LEAF}, "else": {"properties": LEAF}}}},
    "top-level-allOf": {"allOf": [{"properties": {"a": {"properties": LEAF}}}]},
}


@pytest.mark.parametrize("schema", SCHEMAS.values(), ids=SCHEMAS.keys())
def test_a_leaf_key_behind_a_schema_combinator_is_declared(schema: dict) -> None:
    keys = tripwire.declared_from_documents("m", {}, schema)
    assert any(key.endswith("tls.clientCertSecret") for key in keys), keys


def test_a_recursive_schema_reference_terminates() -> None:
    schema = {"$defs": {"n": {"properties": {"c": {"$ref": "#/$defs/n"}, **LEAF}}}, "properties": {"r": {"$ref": "#/$defs/n"}}}
    assert tripwire.declared_from_documents("m", {}, schema)


# ── helper mutations that survived the first review ───────────────────────────
def test_a_nested_tgz_sub_subchart_alias_comes_from_its_parents_chart_yaml() -> None:
    inner = archive({"inner/values.yaml": VALUES_WITH_LEAF})
    outer_chart = yaml.safe_dump({"dependencies": [{"name": "inner", "alias": "renamed"}]})
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as bundle:
        for name, raw in (
            ("outer/Chart.yaml", outer_chart.encode()),
            ("outer/values.yaml", b"{}"),
            ("outer/charts/inner-1.0.0.tgz", inner),
        ):
            info = tarfile.TarInfo(name)
            info.size = len(raw)
            bundle.addfile(info, io.BytesIO(raw))
    assert list(tripwire.collect_from_archive(buffer.getvalue())) == ["outer.renamed.tls.clientCertSecret"]


def test_an_exempt_key_that_carries_an_expect_cn_reddens_the_tripwire(monkeypatch: pytest.MonkeyPatch) -> None:
    key = "a.tls.clientCertSecret"
    monkeypatch.setitem(tripwire.CLIENT_LEAF_CN_EXEMPT, key, "reason")
    failures = tripwire.tripwire_failures([key], tripwire.gathered_entries(leaf_entry(key, expect="x-caller")))
    assert any("exempt but carries" in failure for failure in failures), failures


def test_a_gathered_key_with_no_expect_cn_and_no_exemption_reddens_the_tripwire() -> None:
    key = "a.tls.clientCertSecret"
    template = f'{{{{- $clientSecrets = append $clientSecrets (dict "key" "{key}" "name" $n "runs" true "gate" "") -}}}}'
    failures = tripwire.tripwire_failures([key], tripwire.gathered_entries(template))
    assert any('no "expect" CN' in failure for failure in failures), failures


# ── gap 3: the values walk does not descend lists ─────────────────────────────
def test_a_leaf_key_inside_a_values_list_is_declared() -> None:
    keys = tripwire.declared_from_documents("m", {"upstreams": [{"tls": {"clientCertSecret": ""}}]}, {})
    assert keys, keys


# ── gap 4: sub-subcharts and aliased dependencies ─────────────────────────────
VALUES_WITH_LEAF = yaml.safe_dump({"tls": {"clientCertSecret": ""}})


def test_a_sub_subchart_unpacked_in_the_archive_is_read() -> None:
    data = archive({"outer/values.yaml": "{}", "outer/charts/inner/values.yaml": VALUES_WITH_LEAF})
    assert "outer.inner.tls.clientCertSecret" in tripwire.collect_from_archive(data)


def test_a_sub_subchart_packed_as_a_nested_tgz_is_read() -> None:
    inner = archive({"inner/values.yaml": VALUES_WITH_LEAF})
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as bundle:
        info = tarfile.TarInfo("outer/charts/inner-1.0.0.tgz")
        info.size = len(inner)
        bundle.addfile(info, io.BytesIO(inner))
        values = tarfile.TarInfo("outer/values.yaml")
        values.size = 2
        bundle.addfile(values, io.BytesIO(b"{}"))
    assert "outer.inner.tls.clientCertSecret" in tripwire.collect_from_archive(buffer.getvalue())


def test_an_aliased_dependency_is_prefixed_by_its_alias() -> None:
    data = archive({"memory/values.yaml": VALUES_WITH_LEAF})
    found = tripwire.collect_from_archive(data, [{"name": "memory", "alias": "mem"}])
    assert list(found) == ["mem.tls.clientCertSecret"], found


def test_a_sub_subchart_alias_comes_from_its_parents_chart_yaml() -> None:
    chart = yaml.safe_dump({"dependencies": [{"name": "inner", "alias": "renamed"}]})
    data = archive(
        {"outer/Chart.yaml": chart, "outer/values.yaml": "{}", "outer/charts/inner/values.yaml": VALUES_WITH_LEAF}
    )
    assert "outer.renamed.tls.clientCertSecret" in tripwire.collect_from_archive(data)


# ── gap 5: commented-out and dead-branch entries count as gathered ────────────
@pytest.mark.parametrize(
    "template",
    [
        "{{/* " + leaf_entry("a.tls.clientCertSecret") + " */}}",
        "{{- /*\n" + leaf_entry("a.tls.clientCertSecret") + "*/ -}}",
        "{{- if false -}}\n" + leaf_entry("a.tls.clientCertSecret") + "{{- end -}}",
        "{{- if false -}}\n{{- if $x -}}\n{{- end -}}\n" + leaf_entry("a.tls.clientCertSecret") + "{{- end -}}",
    ],
    ids=["inline-comment", "multiline-comment", "if-false", "if-false-nested"],
)
def test_an_entry_in_a_comment_or_a_dead_branch_is_not_gathered(template: str) -> None:
    assert tripwire.gathered_entries(template) == {}


def test_a_live_entry_after_a_closed_dead_branch_is_gathered() -> None:
    template = "{{- if false -}}{{- end -}}\n" + leaf_entry("a.tls.clientCertSecret")
    assert list(tripwire.gathered_entries(template)) == ["a.tls.clientCertSecret"]


def test_an_entry_spread_over_several_lines_is_gathered() -> None:
    template = '{{- $clientSecrets = append $clientSecrets (dict\n  "key" "a.tls.clientCertSecret"\n  "name" $n\n  "runs" true\n  "expect" "x"\n) -}}'
    assert tripwire.gathered_entries(template) == {"a.tls.clientCertSecret": {"expect": "x", "runs": "true"}}


# ── gap 6: the `runs` condition is ignored (mutation M5) ──────────────────────
def test_gathered_entries_carry_the_runs_condition() -> None:
    entry = tripwire.gathered_entries(leaf_entry("a.tls.clientCertSecret", runs="$natsRuns"))
    assert entry["a.tls.clientCertSecret"]["runs"] == "$natsRuns"


def test_a_runs_condition_flipped_to_true_reddens_the_tripwire(monkeypatch: pytest.MonkeyPatch) -> None:
    """M5: `tag.valkey` must stay conditional on `$valkeyRuns`; `true` would false-refuse a bring-your-own cache."""
    monkeypatch.setitem(tripwire.CLIENT_LEAF_RUNS, "tag.valkey.tls.clientCertSecret", "$valkeyRuns")
    gathered = tripwire.gathered_entries(leaf_entry("tag.valkey.tls.clientCertSecret", runs="true"))
    failures = tripwire.tripwire_failures(["tag.valkey.tls.clientCertSecret"], gathered)
    assert any("runs" in failure and "tag.valkey.tls.clientCertSecret" in failure for failure in failures), failures


def test_a_runs_condition_that_is_not_true_on_an_unconditional_key_reddens_the_tripwire() -> None:
    gathered = tripwire.gathered_entries(leaf_entry("a.tls.clientCertSecret", runs="false"))
    failures = tripwire.tripwire_failures(["a.tls.clientCertSecret"], gathered)
    assert any("runs" in failure for failure in failures), failures


# ── gap 7: one missing tgz is not noticed ─────────────────────────────────────
DEPENDENCIES = [{"name": "a", "version": "1.0.0"}, {"name": "b", "version": "2.0.0", "alias": "bee"}]


def test_a_dependency_without_its_archive_is_reported() -> None:
    gaps = tripwire.archive_gaps(DEPENDENCIES, ["a-1.0.0.tgz"])
    assert any("b-2.0.0.tgz" in gap for gap in gaps), gaps


def test_an_archive_at_another_version_is_reported() -> None:
    gaps = tripwire.archive_gaps(DEPENDENCIES, ["a-1.0.1.tgz", "b-2.0.0.tgz"])
    assert any("a-1.0.0.tgz" in gap for gap in gaps), gaps


def test_every_dependency_with_its_archive_is_clean() -> None:
    assert tripwire.archive_gaps(DEPENDENCIES, ["a-1.0.0.tgz", "b-2.0.0.tgz"]) == []


# ── the real run ──────────────────────────────────────────────────────────────
def test_every_client_leaf_key_a_pinned_subchart_declares_is_gathered() -> None:
    """A subchart's client-leaf key the parent neither gathers nor exempts reddens here."""
    dependencies = yaml.safe_load((CHART / "Chart.yaml").read_text())["dependencies"]
    archives = sorted(path.name for path in (CHART / "charts").glob("*.tgz"))
    gaps = tripwire.archive_gaps(dependencies, archives)
    assert not gaps, f"{gaps}: is `helm dependency update chart` run?"
    declared: dict[str, str] = {}
    for name in archives:
        found = tripwire.collect_from_archive((CHART / "charts" / name).read_bytes(), dependencies)
        declared.update({key: f"{name}:{where}" for key, where in found.items() if key not in declared})
    assert declared, "no client-leaf key read at all"
    gathered = tripwire.gathered_entries((CHART / "templates" / "_validate.tpl").read_text())
    failures = tripwire.tripwire_failures(sorted(declared), gathered)
    assert not failures, f"{failures}; declared in {declared}"
