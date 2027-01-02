"""yaadgaar #1546: the parent turns `write`'s wiki sink off until wiki deploys.

WHAT THIS FILE PINS. `write` from 0.2.8 (yadgarhq/write#45) takes
`sinks.wiki.enabled`, a required bool that defaults to true. With false, the
write chart renders `SINKS_WIKI_ENABLED=false` and no `SINKS_WIKI_HOST`, and
`write` dials no `wiki`. The parent deploys no `wiki` Service until wiki P8
(#780), and while the sink is on, the dial crate logs an ERROR about every
5 s ("the upstream has never resolved"). So the parent's defaults and
`example/values.yaml` both set `write.sinks.wiki.enabled: false`. Wiki P8 sets
it back to true.

A `WIKI_CREATE` that `write` claims with the sink off settles RETRY
UNIMPLEMENTED and counts `yadgar_write_misconfigured_total`: it is loud, not
dropped. That behaviour is write's, and write's own suite pins it.

A FILE OF ITS OWN because `test_parent_chart.py` sits near the 512000-byte
limit of the `check-added-large-files` hook (yaadgaar #1529). The helpers come
from there.

Run: python3 -m pytest scripts/tests/test_write_wiki_sink.py -q
"""

from __future__ import annotations

import pytest

from test_parent_chart import API_VERSIONS, CHART, EXPLICIT_TLS, adopter_render, render
from test_queue_parent import env_of

WIKI_SINK = ("SINKS_WIKI_HOST", "SINKS_WIKI_PORT", "SINKS_WIKI_TIMEOUT")


@pytest.mark.parametrize(
    "documents",
    [
        # The parent's defaults, with only the explicit TLS switches of
        # `chart/ci/values.yaml`, which states no `write.sinks` key: this is
        # what the two deployable example Applications render.
        pytest.param(lambda: render(str(CHART), *API_VERSIONS, "-f", str(EXPLICIT_TLS)), id="parent-defaults"),
        pytest.param(adopter_render, id="example-values"),
    ],
)
def test_the_parent_renders_write_with_no_wiki_sink(documents) -> None:
    env = env_of(documents(), "write")
    assert env.get("SINKS_WIKI_ENABLED") == "false", env
    assert [name for name in WIKI_SINK if name in env] == [], env
    # The memory sink stays on: only the wiki sink waits for wiki P8 (#780).
    assert env.get("SINKS_MEMORY_HOST") == "memory", env
