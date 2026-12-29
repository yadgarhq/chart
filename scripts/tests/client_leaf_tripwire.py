"""Helpers for the client-leaf tripwire (yaadgaar #1304, hardened by #1307).

THE TRIPWIRE. A module release that adds a dial adds a client-leaf key, and
nothing made the parent gather it: `memory.queue.tls.clientCertSecret` arrived
with memory 0.2.1 and neither PART 1 nor the CN check in `_validate.tpl` read
it. `test_client_leaf_tripwire.py` reads every client-leaf key out of the
packaged subcharts under `chart/charts/` and demands each be a `$clientSecrets`
entry in `_validate.tpl`.

Every function here is pure over its arguments, so the test file can hand it a
synthetic values / schema / template / archive and watch it go red.
"""

from __future__ import annotations

import fnmatch
import io
import json
import re
import tarfile

import yaml

# A key names a client leaf when its last segment mentions a certificate or a
# secret and that segment or an ancestor below the module prefix mentions `client`. That covers
# `tls.clientCertSecret`, `clientCertificate.secret`, `x.mtls.clientCertSecret`,
# `tls.client.certSecret`, `tls.clientSecret`, `clientCertificate.secretName`
# and `tls.clientCertSecretName`.
#
# A segment naming the server's own client-CA bundle (`clientCa`, `clientCaSecret`,
# `clientCaSecretKey`), not a leaf the module presents. Case-sensitive and anchored,
# so `clientCache` and `clientCaches` are NOT it. It excludes a key whose LAST segment
# is one, and an ancestor of that name never counts as the `client` marker.
CLIENT_CA_SEGMENT = re.compile(r"^clientCa(?![a-z])")

# NOT A LEAF, by the whole dotted path (fnmatch, case-insensitive; `*` spans
# dots). Every entry needs its reason: the loose match is only safe while each
# exclusion is explained.
NOT_A_LEAF = {
    "*secretkey": "the data key INSIDE a Secret (`clientCertSecretKey`, `clientKeySecretKey`), not the Secret's name",
    "gateway.clientcertificate": "the object that holds the leaf; its `secret` is the key and is matched on its own",
    "heat.clientcertificate": (
        "the object that holds heat's own opt-in Certificate (`create`, `secretName`, `issuerRef`), not a leaf name"
    ),
    "heat.clientcertificate.secretname": (
        "the Secret heat's OWN Certificate WRITES (heat 0.1.11 `templates/certificate.yaml`); heat never mounts it."
        " heat mounts only the two gathered keys, `heat.memory.tls.clientCertSecret` and"
        " `heat.heatDb.tls.clientCertSecret`, and `_validate.tpl` refuses `heat.clientCertificate.create: true`"
        " outright while `platform.certificates.leaves` is non-empty (review of chart#161, F1)."
        " Outside that guard it refuses a `secretName` equal to `platform.internalCA.name` or"
        " `platform.edgeTLS.name`, the two Secrets the platform writes without leaves (delta review of chart#161)"
    ),
    "platform.cert-manager.webhook.apiserverclientcertsubjects": "an upstream cert-manager webhook subject list, not a module dial",
}

# Gathered for PART 1, deliberately held to no CN. Every entry needs its reason.
CLIENT_LEAF_CN_EXEMPT = {
    "iam.nats.tls.clientCertSecret": (
        "the NATS broker authorizes by user and password (platform nats.config.merge.authorization), not by CN"
    ),
}

# The `"runs"` expression `_validate.tpl` must carry per key; every other key
# runs unconditionally (`true`). `tag.valkey` and `iam.nats` name a Secret the
# adopter owns when the platform does not create the cache or the broker, so
# a `true` there refuses a bring-your-own install falsely (mutation M5).
CLIENT_LEAF_RUNS = {
    "iam.nats.tls.clientCertSecret": "$natsRuns",
    "tag.valkey.tls.clientCertSecret": "$valkeyRuns",
}


def is_client_leaf_key(path: list[str]) -> bool:
    last = path[-1].lower()
    dotted = ".".join(path).lower()
    if CLIENT_CA_SEGMENT.match(path[-1]):
        return False
    if any(fnmatch.fnmatchcase(dotted, pattern) for pattern in NOT_A_LEAF):
        return False
    # `client` may sit in the last segment or in any ancestor below the module prefix
    # (`x.client.tls.secretName`). The module prefix, `path[0]`, is not searched.
    ancestors = [seg.lower() for seg in path[1:-1] if not CLIENT_CA_SEGMENT.match(seg)]
    return ("cert" in last or "secret" in last) and ("client" in last or any("client" in seg for seg in ancestors))


# ── reading a values document and a schema document ──────────────────────────
def walk_values(node, path: list[str]):
    if isinstance(node, dict):
        for name, child in node.items():
            here = path + [str(name)]
            if is_client_leaf_key(here):
                yield ".".join(here)
            yield from walk_values(child, here)
    elif isinstance(node, list):
        for child in node:
            yield from walk_values(child, path + ["[]"])


def resolve_ref(root: dict, ref: str):
    node = root
    for part in ref.removeprefix("#").strip("/").split("/"):
        if not part:
            continue
        node = node.get(part.replace("~1", "/").replace("~0", "~")) if isinstance(node, dict) else None
        if node is None:
            return None
    return node


def walk_schema(node, path: list[str], root: dict, followed: tuple[str, ...] = ()):
    """Follow `properties` and every keyword that carries a sub-schema at the SAME path or one below."""
    if not isinstance(node, dict):
        return
    ref = node.get("$ref")
    if isinstance(ref, str) and ref not in followed:
        yield from walk_schema(resolve_ref(root, ref), path, root, followed + (ref,))
    for keyword in ("allOf", "anyOf", "oneOf"):
        for branch in node.get(keyword) or []:
            yield from walk_schema(branch, path, root, followed)
    for keyword in ("if", "then", "else", "not"):
        yield from walk_schema(node.get(keyword), path, root, followed)
    yield from walk_schema(node.get("items"), path + ["[]"], root, followed)
    for branch in node.get("prefixItems") or []:
        yield from walk_schema(branch, path + ["[]"], root, followed)
    for pattern, child in (node.get("patternProperties") or {}).items():
        yield from walk_schema(child, path + ["*"], root, followed)
    extra = node.get("additionalProperties")
    if isinstance(extra, dict):
        yield from walk_schema(extra, path + ["*"], root, followed)
    for name, child in (node.get("properties") or {}).items():
        here = path + [str(name)]
        if is_client_leaf_key(here):
            yield ".".join(here)
        yield from walk_schema(child, here, root, followed)


def declared_from_documents(prefix: str, values, schema) -> list[str]:
    keys = set(walk_values(values, [prefix])) | set(walk_schema(schema, [prefix], schema or {}))
    return sorted(keys)


# ── reading a packaged subchart, sub-subcharts included ──────────────────────
def chart_name_of_archive(member: str) -> str:
    return re.sub(r"-\d+\.\d+\.\d+.*\.tgz$", "", member.rsplit("/", 1)[-1])


def read_files(data: bytes) -> dict[str, bytes]:
    with tarfile.open(fileobj=io.BytesIO(data)) as bundle:
        return {m.name: bundle.extractfile(m).read() for m in bundle.getmembers() if m.isfile()}


def alias_map(dependencies) -> dict[str, str]:
    return {d["name"]: d.get("alias") or d["name"] for d in dependencies or []}


def collect_chart(files: dict[str, bytes], base: str, prefix: str, found: dict[str, str]) -> None:
    chart_yaml = files.get(f"{base}/Chart.yaml")
    aliases = alias_map((yaml.safe_load(chart_yaml) or {}).get("dependencies") if chart_yaml else [])
    for filename in ("values.yaml", "values.schema.json"):
        raw = files.get(f"{base}/{filename}")
        if raw is None:
            continue
        schema = filename.endswith(".json")
        document = json.loads(raw) if schema else (yaml.safe_load(raw) or {})
        keys = declared_from_documents(prefix, {} if schema else document, document if schema else {})
        for key in keys:
            found.setdefault(key, f"{base}/{filename}")
    children = sorted({name[len(base) + len("/charts/") :].split("/")[0] for name in files if name.startswith(f"{base}/charts/")})
    for child in children:
        path = f"{base}/charts/{child}"
        if child.endswith(".tgz"):
            nested = read_files(files[path])
            roots = sorted({name.split("/")[0] for name in nested})
            name = chart_name_of_archive(child)
            for root in roots:
                collect_chart(nested, root, f"{prefix}.{aliases.get(name, name)}", found)
        else:
            collect_chart(files, path, f"{prefix}.{aliases.get(child, child)}", found)


def collect_from_archive(data: bytes, dependencies=()) -> dict[str, str]:
    """Every client-leaf key one packaged subchart declares, as key -> where it was read."""
    files = read_files(data)
    aliases = alias_map(dependencies)
    found: dict[str, str] = {}
    for root in sorted({name.split("/")[0] for name in files}):
        collect_chart(files, root, aliases.get(root, root), found)
    return found


def archive_gaps(dependencies, archive_names) -> list[str]:
    """One line per `Chart.yaml` dependency whose `<name>-<version>.tgz` is not vendored."""
    have = set(archive_names)
    return [
        f"{d['name']}-{d['version']}.tgz is not under chart/charts/"
        for d in dependencies
        if f"{d['name']}-{d['version']}.tgz" not in have
    ]


# ── reading `_validate.tpl` ──────────────────────────────────────────────────
COMMENT = re.compile(r"\{\{-?\s*/\*.*?\*/\s*-?\}\}", re.DOTALL)
ACTION = re.compile(r"\{\{-?\s*(.*?)\s*-?\}\}", re.DOTALL)
BLOCK_OPENERS = ("if", "range", "with", "define", "block")
DEAD_CONDITIONS = ("if false", "if 0", 'if ""')
ENTRY = re.compile(r"append \$clientSecrets \(dict(.*?)\)\s*-?\}\}", re.DOTALL)
TOKEN = re.compile(r'"(?:[^"\\]|\\.)*"|\((?:[^()]|\([^()]*\))*\)|[^\s()]+')


def live_text(template: str) -> str:
    """The template without comment blocks and without the body of an `if false` branch."""
    template = COMMENT.sub("", template)
    out, stack, position = [], [], 0
    for action in ACTION.finditer(template):
        text = action.group(1)
        if not any(stack):
            out.append(template[position : action.start()])
        position = action.end()
        word = text.split(None, 1)[0] if text else ""
        if word in BLOCK_OPENERS:
            stack.append(text in DEAD_CONDITIONS)
        elif word == "end" and stack:
            stack.pop()
        elif word in ("else", "else if") and stack and stack[-1]:
            stack[-1] = False
        if not any(stack):
            out.append(action.group(0))
    if not any(stack):
        out.append(template[position:])
    return "".join(out)


def gathered_entries(template: str) -> dict[str, dict[str, str]]:
    """`$clientSecrets` entries in `_validate.tpl`, as key -> {"expect": CN or "", "runs": expression}."""
    gathered = {}
    for body in ENTRY.findall(live_text(template)):
        tokens = TOKEN.findall(body)
        pairs = {tokens[i].strip('"'): tokens[i + 1] for i in range(0, len(tokens) - 1, 2)}
        if "key" not in pairs:
            continue
        gathered[pairs["key"].strip('"')] = {
            "expect": pairs.get("expect", "").strip('"'),
            "runs": pairs.get("runs", ""),
        }
    return gathered


def tripwire_failures(declared, gathered) -> list[str]:
    failures = []
    for key in declared:
        entry = gathered.get(key)
        if entry is None:
            failures.append(f"{key}: not gathered by PART 1 and the CN check in _validate.tpl")
            continue
        if not entry["expect"] and key not in CLIENT_LEAF_CN_EXEMPT:
            failures.append(f'{key}: gathered with no "expect" CN and no reason in CLIENT_LEAF_CN_EXEMPT')
        if entry["expect"] and key in CLIENT_LEAF_CN_EXEMPT:
            failures.append(f'{key}: exempt but carries an "expect" anyway')
        want = CLIENT_LEAF_RUNS.get(key, "true")
        if entry["runs"] != want:
            failures.append(f'{key}: "runs" is {entry["runs"]!r}, want {want!r}')
    return failures
