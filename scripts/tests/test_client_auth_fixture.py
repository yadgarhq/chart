"""yaadgaar #1497 step 2 (ADR-1918 option B): `chart/ci/values.yaml` holds
`task`, `project` and `tag` at `tls.clientAuth: "required"`.

From task 0.8.70, project 0.6.20 and tag 0.2.4, each chart ignores
`tls.clientAuth` when its own `tls.enabled` is false and renders the constant
"off" (ADR-0975 parity with iam). The shared D80 gate (`d80_portability.py` in
`yadgarhq/actions`) merges `chart/ci/values.yaml` and then flips every boolean
`enabled` and `create` false, the callers' dials included. So the parent's
no-presenter clauses for these three servers are gated on the module's own
`tls.enabled`, as the iam clauses are (ADR-0974). Without that gate the parent
refuses `"required"` with "presents none" in the all-off render.

A FILE OF ITS OWN because `test_parent_chart.py` sits at the 500 KB limit of
the `check-added-large-files` hook. The helpers come from there, as in
`test_tag_wall.py` and `test_dial_agreement.py`.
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
    flip_every,
    helm,
    merged,
    overlay,
)


def test_the_task_project_and_tag_no_presenter_clauses_are_gated_on_their_own_tls_enabled() -> None:
    """SOURCE-LEVEL: all four clauses, tag's two callers (gateway and memory)
    included, open with the module's own `tls.enabled`."""
    text = (CHART / "templates" / "_validate.tpl").read_text()
    assert '{{- if and $taskTls.enabled (kindIs "string" $taskTls.clientAuth)' in text
    assert '{{- if and $projectTls.enabled (kindIs "string" $projectTls.clientAuth)' in text
    assert '{{- if and $tagTls.enabled (kindIs "string" $tagTls.clientAuth)' in text
    assert '{{- if and (hasKey .Subcharts "memory") $tagTls.enabled (kindIs "string" $tagTls.clientAuth)' in text


@pytest.mark.parametrize(
    ("overlay_body", "parent_sentence"),
    [
        (
            "task:\n  tls:\n    enabled: false\n    clientAuth: required\n"
            "gateway:\n  task:\n    tls:\n      enabled: false\n",
            'task.tls.clientAuth is "required"',
        ),
        (
            "project:\n  tls:\n    enabled: false\n    clientAuth: required\n"
            "gateway:\n  project:\n    tls:\n      enabled: false\n",
            'project.tls.clientAuth is "required"',
        ),
        (
            "tag:\n  tls:\n    enabled: false\n    clientAuth: required\n"
            "gateway:\n  tag:\n    tls:\n      enabled: false\n"
            "memory:\n  tag:\n    tls:\n      enabled: false\n",
            'tag.tls.clientAuth is "required"',
        ),
    ],
    ids=["task", "project", "tag"],
)
def test_the_no_presenter_refusal_skips_task_project_and_tag_with_their_own_tls_off(
    tmp_path: Path, overlay_body: str, parent_sentence: str
) -> None:
    """THE RENDER CASE: with the module's own `tls.enabled` false and its
    callers' dials off (D80's all-off shape), the parent says nothing about the
    module's `clientAuth`, and the pinned module renders the constant "off"."""
    values = overlay(tmp_path / "module-tls-off.yaml", overlay_body)
    result = helm("template", "yadgar", str(CHART), *API_VERSIONS, "-f", str(ADOPTER_VALUES), "-f", str(values))
    assert parent_sentence not in result.stderr, result.stderr
    assert result.returncode == 0, result.stderr


def test_the_ci_values_survive_d80s_all_off_render(tmp_path: Path) -> None:
    """The render the D80 gate makes, reproduced: `chart/ci/values.yaml` merged
    over `chart/values.yaml`, THEN every boolean `enabled` and `create` false,
    and no `--api-versions`. `test_every_crd_bearing_resource_can_be_switched_off`
    flips `chart/values.yaml` alone, so it never sees the ci file's
    `clientAuth` beside a TLS switch turned off. This test does."""
    values = merged(
        yaml.safe_load((CHART / "values.yaml").read_text()) or {},
        yaml.safe_load(EXPLICIT_TLS.read_text()),
    )
    flip_every(values, "enabled", False)
    flip_every(values, "create", False)
    off = tmp_path / "d80-all-off.yaml"
    off.write_text(yaml.safe_dump(values))
    result = helm("template", "d80-render", str(CHART), "-f", str(off))
    assert result.returncode == 0, result.stderr
