# yadgar/chart

**The whole of yadgar as one thing you install.** This repository holds a single
parent Helm chart that declares every module as a dependency pinned to a released
version, so an adopter commits one Argo `Application` at one version rather than
standing up eight and keeping their versions in step by hand (D60, as amended by
ADR-0706; this repository is authorised by ADR-0723).

```yaml
# your GitOps repository, and this is the whole of it
source:
  repoURL: ghcr.io/yadgarhq/charts
  chart: yadgar
  targetRevision: X.Y.Z # the newest release; example/application.yaml pins it
  helm:
    valuesObject:
      global:
        hostname: yadgar.example.com # your hostname, once
      platform:
        edgeTLS:
          issuerRef: { name: letsencrypt-production, kind: ClusterIssuer } # your issuer
```

**The adopter minimum is two things: your hostname and your edge issuer.**
`example/application.yaml` is that file in full, with every line you may need to
edit marked: the pinned version, and an inline `valuesObject` holding only what the
chart cannot default. The suite pulls that pinned version from the registry and
renders it with that `valuesObject` on every commit. `example/values.yaml` restates every default with
a comment on each, for when you change more.

## What it contains, and what it deliberately does not

```
chart/Chart.yaml          the twenty-five pins, and nothing else of substance
chart/values.yaml         the whole-estate defaults, and why each key is stated here
chart/ci/api-versions.txt the five operator API versions the defaults need offline
chart/templates/          one partial that renders nothing, and it says why
example/application.yaml  what you commit to your own repository
example/operators-application.yaml  the five operators it needs; sync it first
example/kind/             the same install on a kind cluster: NodePort edge, kind config
example/values.yaml       how you set a module's knob from your own repository
bootstrap/kind-up.sh      one command from a clean Debian/Ubuntu host to a first admin on kind
```

`chart/charts/` and `chart/Chart.lock` are not in that list, and not in the
repository: per ADR-0725 the release pipeline resolves the twenty-five pins at
package time (`helm package chart -u`), so nothing here is ever committed.
`chart/charts/` is git-ignored the same way `yadgarhq/config`'s is.

**It renders no objects of its own.** Every one of the 194 objects a default
install produces comes from one of the module charts or the platform layer, each reviewed, gated
and released in its own repository. A parent that rendered a Deployment or a
ConfigMap of its own would be a ninth module nobody declared, and ADR-0723 names
that outcome in its own `revisit_trigger`. `chart/templates/` exists only because
`helm lint --strict` refuses a chart without it, and the one file in there is a
partial that defines nothing.

**It carries a `values.schema.json` that closes its own keys, not the children's.**
The parent's `values.schema.json` closes its root and `global` and declares each
child section open (ADR-0850). A typo at the root or under `global` is refused by
the parent, and a typo inside a child section is refused by that child's own closed
schema (ADR-0847).

## One machine, one command

`bootstrap/kind-up.sh` installs the whole estate on a kind cluster on the machine it
runs on, and creates the first administrator (ADR-0820). Fetch this repository at a
release tag — the published chart package does not carry `bootstrap/` or
`example/`. A fresh Debian cloud image has no git, so take the release tarball with
curl, and run the script as root:

```sh
curl -fsSL https://github.com/yadgarhq/chart/archive/refs/tags/v<version>.tar.gz | tar xz
sudo ./chart-<version>/bootstrap/kind-up.sh   # add --with-client to enrol this machine too
```

It needs a Debian or Ubuntu host with podman or docker. In order, it raises the
inotify and forwarding sysctls where they are lower than kind needs, installs kind,
kubectl and helm into `/opt/yadgar-bootstrap/bin` at the versions and sha256 sums in
`bootstrap/tools.lock`, creates the cluster from `example/kind/kind-config.yaml`,
installs Argo CD, applies `example/operators-application.yaml` and then
`example/kind/application.yaml`, waits for each to succeed on its first sync, adds
the gateway hostname to `/etc/hosts`, and checks the edge answers. Then it creates
the first admin and writes their enrolment token to `/root/yadgar-enrolment.token`
(0600).

The first admin is declared before install (flow F2, `plans/team-access.md` in
`yadgarhq/docs`). On its first run the script mints a uuidv7 into
`/var/lib/yadgar-bootstrap/first-admin-uuid` (0600) and reuses it on every later
run, also after `kind delete cluster`. It applies the estate as
`/var/lib/yadgar-bootstrap/application.yaml`, a render of
`example/kind/application.yaml` that declares that uuid as the only member of the
`administrators` team, grants `administrators` read-write on each root, and sets
`iam.adminFromTeam: true`. The committed example is never edited. The bootstrap
`create-user` then names that uuid, and the script checks that the answer echoes
it. An install that an older kind-up.sh made keeps its recorded admin: that user
is declared, and nothing is minted.

A rerun does not issue a new enrolment for a recorded admin: under ADR-0966 it
would succeed for an enrolled admin and reset their password. The one exception
is a first run that stopped after `create-user` and before its enrolment.
`--reissue-admin-enrolment` issues one on purpose, the break-glass path;
`--revoke-existing` beside it also revokes every credential the admin holds when
the new enrolment is redeemed. Each step checks before it acts, so running it again changes nothing and
resumes a run that stopped. The one exception is a failed Argo sync: Argo does not
retry it on its own, so the script prints the failed resources and the command that
starts one sync once the cause is fixed. It never forces a sync, it never prints a
secret, and it only addresses the kind cluster, through a kubeconfig of its own in
`/var/lib/yadgar-bootstrap`. The header of the script lists the environment
variables that change its defaults.

`--stop-before-admin` runs every step up to and including the edge probe, then
stops with exit 0 before the first admin. It sends no `create-user` and no
`issue-enrolment`, does not read the bootstrap token, and enrols no client. The
estate then declares the minted uuid in `administrators` while no such user
exists: the pre-admin state that the team-access VM gates observe. Run the
script again without the flag to create the admin. The rerun reuses the same
uuid, and every earlier step finds its work done. The flag refuses
`--with-client`, `--add-user` and `--reissue-admin-enrolment`, because each of
them acts on an admin.

With `--with-client` it also installs `yaadgaar` at the version in
`bootstrap/tools.lock` and enrols root as that admin. `enrol` stores the
credential, so no `login` follows. The redeemed token is renamed to
`.redeemed-<time>` and is never offered again. When Claude Code (`claude`) is
installed, it then runs `yaadgaar install`; otherwise it prints that command to
run later. After that, `kind-up.sh --add-user <username> [--display-name NAME]
[--out FILE] [--force]` creates one more ordinary user (never an admin). It acts
only with root's own client credential, which must be owned by root and mode
0600, and never with the bootstrap token. It writes the enrolment token to a new
0600 file, created exclusively without following a link anywhere in its path,
in a directory that root owns and no group or other user can write. `--force` replaces only an
existing regular file. It prints the commands that user runs. It does nothing
else. Running it again sends no second create-user, and it never re-issues a
lost token. The whole run uses root's own home from `getent passwd 0`, whatever
`HOME` or XDG directories `sudo -E` passes on, and only root's own `yaadgaar`.
It also drops `CURL_HOME`, `KUBECTL_EXTERNAL_DIFF`, every `HELM_*` variable,
and `YADGAR_CONFIG_DIR` and `YAADGAAR_CONFIG_DIR`.

`--add-user` reads root's credential from `/root/.config/yaadgaar/config.json`.
yaadgaar 0.1.5 and later keep their config in that directory. A host enrolled
by kind-up v0.24.20 or older holds the credential where yaadgaar 0.1.3 put it,
`/root/.config/yadgar/config.json`. When the new file is absent, `--add-user`
reads the old one where it is, with the same root-owned 0600 no-follow check,
and prints one note on stderr. It moves, copies and creates nothing.

A rerun with `--with-client` brings root's enrolled client to the version in
`bootstrap/tools.lock` (ledger 1554), with `pipx install --force`, only when
the installed client is older than that version and root's credential is
already at `/root/.config/yaadgaar/config.json`. A newer client is never
downgraded. It logs `upgraded root's client X→Y; credential stays at <path>`.
pipx deletes the client's venv when a forced install fails, so the pinned wheel
is fetched first with `pipx runpip yaadgaar download`. If that fetch fails, the
old client is kept and the run warns. If the forced install fails after it,
the run stops and names the command that puts a client back. When the credential
is at the old path, the client is kept and the kept version is logged. The
reason: yaadgaar 0.1.5 and later do not read the old directory, and `yaadgaar serve`,
which Claude Code starts with no environment, would find no credential. Such a
host stays on its client until a migration of the old credential is decided.
Neither case moves, copies or writes any config, and neither runs `login` or
`enrol`: a `login` into the empty new directory has no CA for the kind edge,
because only an enrolment token carries it, and the bootstrap token cannot
enrol an admin who already holds a credential (ADR-0655).

## What the defaults install

**The whole estate** (ADR-0803 step B6): every module, the platform layer
(`yadgarhq/platform` — internal CA and its leaves, the edge leaf, the Gateway
listener, Valkey, NATS and the bootstrap Jobs), autoscaling in twenty-one modules (`heat`
runs two replicas and a lease instead) and a database in each of the ten `-db`
modules. 194 objects with
`chart/ci/values.yaml`. `example/values.yaml` restates the same defaults, plus
`chart/ci/values.yaml`'s twelve `tls.enabled` switches (ruling 11, ADR-0845 — the
parent's own `values.yaml` states none of them) and its eight NATS/valkey TLS
keys at their off posture (B-P2, K-8's "fixture" step), so you can see every
choice, and the suite holds the two renders equal. Both also declare a
placeholder `seeder.registry` (root `acme`, project `acme/web`), which adds the
seeder's Job, ConfigMap and ServiceAccount; replace it with your own before the
first sync. `seeder.registry` is REQUIRED (`seeder` 0.2.0, ADR-0857): an install
that sets none refuses with "registry is required". The examples hold all six gRPC servers at `tls.clientAuth:
"required"`, with each server's client CA and each caller's client leaf named,
because `project` admits the seeder's sync only from a verified leaf (ADR-0936).
`chart/ci/values.yaml` keeps those six at `"off"`, because the D80 gate renders it
with every `enabled` key false and a verifying listener needs TLS on. The posture
moves no object. A running estate on the older `"off"` examples steps through
`"optional"` before `"required"` (ADR-0884).

**Five operators must already run in the cluster**: cert-manager, Envoy Gateway,
mariadb-operator, KEDA and CloudNativePG. The chart installs none of them by default
(`platform.operators.create` stays false). Each chart that uses one carries a
render check that refuses, naming the operator, rather than letting a sync fail
half-way. Argo and `helm install` read the API versions from the cluster. An
offline `helm template` knows only the built-in groups, so a bare render refuses;
pass the five declared in `chart/ci/api-versions.txt`, and `chart/ci/values.yaml`
too — it states the twelve `tls.enabled` switches ADR-0845/ADR-0857 are moving
from each child's own default to no default at all, module by module, plus the
eight NATS/valkey TLS keys B-L1/B-N3E/B-V3E declared with no default to begin
with, so a render naming only the API versions stops working the day the first
switch lands.
The `sed` drops `#` comments and blank lines, which the shared reader permits in
that file:

```
helm template yadgar chart -f chart/ci/values.yaml $(sed -e 's/#.*//' -e 's/[[:space:]]//g' -e '/^$/d' -e 's/^/--api-versions /' chart/ci/api-versions.txt)
```

The shared gates in `yadgarhq/actions` read the same file (ADR-0806).

**State your hostname once, in `global.hostname` (ADR-0808).** The five places
that carry it — `platform`'s listener hostname, the edge certificate's common name
and DNS names, `gateway`'s HTTPRoute and `iam`'s enrolment URL — derive from it,
so they cannot disagree. Left empty, the four `platform` and `gateway` sites
render `gateway.yadgar.internal`, and `iam`'s enrolment URL renders
`https://gateway.yadgar.internal:18443` — `iam`'s own built-in carries a port
the other four never had. Neither resolves for anybody. A per-chart key you
set still wins over the global.

- `iam`'s enrolment URL is derived as `https://<hostname>` with **no port**: it
  assumes the edge listener on 443. `iam` copies it into every enrolment token and
  the client dials it, so an edge on another port sets `iam.enrolment.gateway`
  itself.
- **To turn IssueEnrolment off, set `iam.enrolment.enabled: false`.** That renders
  `ENROLMENT_GATEWAY` empty whatever the other keys say; iam logs a warning at boot
  and only IssueEnrolment refuses. An empty `iam.enrolment.gateway` no longer does
  this — it now means "derive from `global.hostname`".

**Name your edge issuer.** `platform.edgeTLS.issuerRef` is empty by default, and
`platform` then issues the edge certificate from the internal CA — it goes Ready,
and no client outside the cluster trusts it.

**To run your own platform layer**, set `platform.enabled` false and clear
`gateway.adminBootstrap.tokenSecret` (ADR-0807):

```yaml
platform:
  enabled: false
gateway:
  adminBootstrap:
    tokenSecret: ""
```

`platform.enabled` false turns the whole layer off, whatever the `create` toggles
say — except `platform.operators.create`, which this chart refuses on every path
(ADR-0787), the opt-out included. It must stay unset or false. Clear the token unless you mint that Secret yourself: with the layer off
nothing mints it, and the gateway exits at boot on a named Secret it cannot read.
The chart does not refuse a forgotten clear — the render succeeds. Turn off
`autoscaling.enabled` and `database.create` in the modules whose KEDA or
mariadb-operator you do not run. With the last `autoscaling.enabled` off, also set
`platform.preflight.probes.keda` and `platform.preflight.probes.prometheus` false;
with the last `database.create` off, `platform.preflight.probes.mariadb` false.

**A Prometheus of your own at another address** needs the same URL in two places:
`platform.preflight.prometheus.address`, and `autoscaling.prometheusAddress` in
every one of the seven autoscaled modules. Either one alone leaves the preflight
probe and the ScaledObjects looking at different servers.

**Upgrading from a release before 0.3.11.** From 0.3.11 the preflight probes
Prometheus, and the preflight runs as a PreSync hook on every sync, so an estate
whose operators predate platform 0.1.21 fails its next sync on the probe. Sync
`example/operators-application.yaml` at platform 0.1.21 or later first, then the
estate; or set `platform.preflight.probes.prometheus` false.

## A refused render stops the whole render

Helm's `fail` ends the entire render, not only the subchart that raised it. Turn on
one module's `database.create` (or any toggle that needs an operator) on a cluster
that lacks the operator, and `helm template` or the sync emits no manifest for any
subchart. This is deliberate: a partial estate is worse than none. Each refusal
names its module and the API it needs, so you can tell which subchart asked for
what. Helm template names are global across the tree, so each subchart that ships a
`require-api` partial prefixes it with its own name; the suite asserts they stay
distinct.

## The subcharts are resolved at release time, not committed

`ci-release.yaml`'s `chart` job in `yadgarhq/actions` runs
`helm package chart -u --version ... --app-version ...` (ADR-0725). The `-u`
resolves this chart's ten dependencies from `oci://ghcr.io/yadgarhq/charts`
before packaging, so nothing here has to be committed for a release to
publish — `chart/charts/` stays git-ignored, exactly as `yadgarhq/config`'s is.

The first cut of this repository committed the resolved tarballs instead,
because `yadgarhq/actions` was out of scope at the time and a bare
`helm package chart` with no `-u` refuses a chart whose declared dependencies
are absent:

```
Error: found in Chart.yaml, but missing in charts/ directory:
config, gateway, iam, iam-db, project, project-db, task, task-db
```

ADR-0725 rules that out. A stale vendored subchart is silent on every tool
this estate runs — `helm package`, `helm lint --strict` and `helm template`
all exited 0 on a `Chart.yaml` pinning `gateway 0.9.49` while `chart/charts/`
still held `gateway-0.9.48.tgz`, on helm 3 and helm 4 alike, and the published
artifact shipped the old subchart under the new version number. Resolving at
release time removes that disagreement rather than adding a gate to detect it.

**What an adopter still gets is a self-contained package.** `helm install`
does not resolve dependencies — it expects the subcharts to be inside the
artifact — and `-u` expands OCI dependencies into the tarball as directories
(`yadgar/charts/<module>/Chart.yaml`), not nested archives, before the package
is written. So an install needs exactly one anonymous pull and touches no
other registry path; only the release job, not the adopter, ever resolves
anything.

## Every version here is the semver maximum, never the lexical one

A lexical sort of `gateway`'s 74 published tags answers `0.9.9`. The newest is
`0.9.48`. Lexical ordering is wrong for six of the eight pins today — `gateway`,
`iam`, `iam-db`, `project`, `task` and `task-db` — and ADR-0690 records the same
error producing nineteen downgrade pull requests in this estate. **Any automation
that writes a pin in `chart/Chart.yaml` must order semver numerically.** A lexical
maximum pins a downgrade and nothing downstream notices.

## How a change here is proven

`python3 -m pytest scripts/tests/ -q`, which the `pytest-scripts` pre-commit hook
runs on every commit. Run `helm dependency update chart` by hand first; CI does
that update in its own steps (the `precommit`, `pre_pin_parent` and
`tag_validation` jobs in `ci-pr.yaml`). The packaged-chart fixture runs
`helm package chart` WITHOUT `-u`, so it packages what `chart/charts/` holds,
including a candidate that `yadgarhq/actions`' `pre_pin_parent` vendored over
a pin. `ci-release.yaml` still releases with `-u`. The suite needs the registry
reachable for that update rather than running offline.

**Coordination with `yadgarhq/actions`.** `pre_pin_parent.py` deselects tests by
id: `LITERAL_COUNT_TESTS` are the tests that assert `ADOPTER_OBJECTS`,
`EXPECTED` or `ADOPTER_EXPECTED`, and a chart PR that adds or renames one must
update that dict in `yadgarhq/actions` in the same window. Otherwise every
chart-bearing consumer PR goes red with "no longer collects", which is
fail-closed by design. When `yadgarhq/actions` drops `PUBLISHED_PIN_TESTS`,
`test_the_packaged_chart_renders_the_whole_estate` and
`test_the_directory_and_the_package_render_the_same_objects` must move into
`LITERAL_COUNT_TESTS`.

| what                                                   | asserted as                                                                                                                                                                                                                               |
| ------------------------------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| the parent renders nothing of its own                  | an empty render with every subchart removed                                                                                                                                                                                               |
| a default install is the whole estate (K1)             | the defaults, with `chart/ci/values.yaml`'s twelve switches and eight NATS/valkey keys riding along, render the adopter values' 118-object set; every example leaf equals its default                                                     |
| the defaults refuse offline without the operators (K2) | a bare render refuses; dropping any one of the five declared API versions refuses, naming it                                                                                                                                              |
| one module's `create` toggle refuses the whole render  | with every toggle off, `<db>.database.create=true` and no `--api-versions` renders nothing and the refusal names the module and `k8s.mariadb.com/v1alpha1` (yaadgaar #386)                                                                |
| the `*.require-api` template names are distinct        | read off the vendored subcharts, no name is declared twice, because helm template names are global across the tree (yaadgaar #386)                                                                                                        |
| the modules alone are 35 objects                       | 4 ConfigMap, 7 Deployment, 1 Job, 7 Service, 8 ServiceAccount, 7 PodDisruptionBudget, 1 HTTPRoute                                                                                                                                         |
| the PACKAGED chart renders what the directory renders  | the same `(apiVersion, kind, name)` set from `helm package`'s output as from `chart/`                                                                                                                                                     |
| the package is self-contained                          | `yadgar/charts/<module>/Chart.yaml` present inside the `.tgz` for all eight                                                                                                                                                               |
| an adopter's value reaches a child (goal item 6)       | `config.shared.tlsRotation.pollSeconds: 45` renders `45` while `splayMaxSeconds` keeps the chart's 300                                                                                                                                    |
| a value for one child reaches no other                 | `config.…pollSeconds` and `gateway.toolsPoll.intervalSeconds` each land in their own ConfigMap only                                                                                                                                       |
| no knob is stated in two ConfigMaps                    | every leaf key path in every rendered ConfigMap, refused when two ConfigMaps state one path                                                                                                                                               |
| a tag cannot publish past a render refusal             | `tag_validation`'s own `if:` admits a tag push and refuses else; `release` `needs:` it                                                                                                                                                    |
| it installs on a bare cluster (D80)                    | every `enabled` and `create` false: no resource outside the built-in Kubernetes API groups                                                                                                                                                |
| Envoy closes an idle connection first (ADR-1016)       | with only a minimal `gateway` and `platform` below the parent, `platform.gatewayListener.upstreamIdleTimeoutSeconds` not below `gateway.server.limits.headerReadTimeoutSeconds` is refused, and so is a gateway bound with no Envoy value |
| the edge bounds a stalled request head (yaadgaar #218) | with only a minimal `gateway` and `platform` below the parent, `platform.gatewayListener.requestHeadersTimeoutSeconds` above `gateway.server.limits.headerReadTimeoutSeconds` is refused, and so is a gateway bound with no edge value    |
| the edge bounds a client that sends no byte (ADR-1022) | with only a minimal `gateway` and `platform` below the parent, a gateway bound with no `platform.gatewayListener.idleTimeoutSeconds` is refused, and so is that value below `platform.gatewayListener.requestHeadersTimeoutSeconds`       |

The object count is an equality rather than a ceiling on purpose. A module release
that adds or drops an object changes what an adopter of the parent receives, and
ADR-0722 removed the compatibility gate that used to sit in front of that. A bump
whose effect on the rendered set nobody looked at is exactly the state those
numbers exist to interrupt: update them in the same commit as the pin, and say in
the pull request which module moved them.

No test suite runs on `main` after a merge (ADR-1119): a test that runs after a
merge cannot stop it. The pull request is gated by `ci / passed`. ADR-0722's
`parent_bump.py` writes the eight pins straight to `main` over the Contents API,
which passes through no pull request, so a pin commit is checked by nothing at
the time it lands. Publishing fires on the TAG, not on that push, and the tag has
a wall of its own.

That tag's wall is `tag_validation`: the render assertions and
`helm lint --strict`, run against HEAD rather than the registry.
Its suite is a dedicated file, `scripts/tests/test_tag_wall.py`, not the whole
`scripts/tests/` directory: `yadgarhq/actions`'
`no-test-skips` hook (ledger 837) refuses any `pytest` invocation narrowed by
`-m`/`-k`/`--deselect`, in every repository, with no exemption — so the tests
this wall CAN carry are moved to their own file, and the ones it cannot (one
that pulls the parent's own published pin, not yet pullable while a release
is being cut; one that asserts an OBJECT-COUNT literal a module's pin moves —
`ADOPTER_OBJECTS`, `EXPECTED` and the like, never a refusal's own phrase or
which chart answered it) stay in `test_parent_chart.py`, rather than being
deselected by marker. Two render-refusal tests split on exactly that line:
each asserts a refusal's message AND, in a second, separately-named test, an
`ADOPTER_OBJECTS` green case — the refusal half moved, the count half stayed.
`test_tag_wall.py`'s own
`test_this_file_pulls_no_published_pin_and_asserts_no_count_literal` and
`test_no_test_in_this_file_requests_a_published_pin` keep that honest, the
second over pytest's own resolved fixture graph rather than this file's
source text. `ci.yaml`'s own `release` job, which calls `ci-release.yaml`, now
`needs: tag_validation`, so a red tag gate blocks the publish rather than
only reporting one.

## What lives elsewhere

- **The module charts.** Eight repositories, each with its own gates, its own
  release and its own pod specs. This repository asserts nothing about a
  Deployment; `chart-baseline` and `chart-network-policy` are adopted there, not
  here, because ADR-0584 forbids adopting a gate in a repository it hard-fails and
  this chart has no pod spec to check.
- **The reference installation.** `yadgarhq/argocd`'s `applications/yadgar.yaml`
  is how our own cluster runs — this example's own shape, with this
  organisation's values inlined as `valuesObject` and the S0 `syncPolicy`
  (ADR-0803, phase E3).
- **The development ApplicationSet.** D54's per-module discovery in
  `yadgarhq/argocd` stays as a development mechanism and is NOT shipped to an
  adopter. This chart is what an adopter gets.
- **Configuration defaults.** `yadgarhq/config`, reached through this parent as
  `config.<document>.<knob>`.
