{{/*
THE PARENT'S OWN REFUSALS, AND THE ONLY THING THIS CHART EVER EVALUATES.

ADR-0777 is the record for this file and for `validate.yaml` beside it. Read that
first: it rules that the parent renders NO OBJECT of its own and carries exactly
ONE values-validating template, which emits nothing.

WHY A PARTIAL AND A CALLER, RATHER THAN ONE FILE. helm never renders a file whose
name begins with `_`, so a `fail` that lived only here would never execute — a
partial defines a named template and runs when something includes it. The
definition is here; the CALL is in `validate.yaml`, which helm does render. Do not
tidy the two into one file, and do not move the call into `_no_objects_of_its_own.tpl`.

THE GUARD, AND WHY IT IS NOT `.Release.IsInstall`. That field is TRUE for
`helm template`, so it does not separate an install from a render and no
template-time discriminator between the two exists. An unconditional refusal here
fires on the render of an adopter who brings their own platform layer, which the
suite asserts as `MODULES_ONLY_VALUES` in `scripts/tests/test_parent_chart.py`.

SO THE GUARD KEYS ON THE `platform.*.create` TOGGLES: any one of them being true,
with `platform.enabled` not false (ADR-0807). ADR-0777 records the narrowing this
buys and the operator accepted it on 2026-09-22: an adopter who brings their own
platform layer — `platform.enabled` false, or every `create` false — is NOT
refused for an empty admin token.

THE DEFAULTS OPEN THE GUARD SINCE ADR-0803 STEP B6. `chart/values.yaml` now sets
every `create` true, so these refusals run on the DEFAULT path: an adopter who
empties `gateway.adminBootstrap.tokenSecret`, or renames one side of a minted
Secret, is refused at their first render with no other change. The defaults
themselves satisfy every refusal, and the suite asserts that they render.

THE TOGGLES ARE RANGED OVER, NEVER ENUMERATED. A literal list of the seven names
`platform` ships today goes stale in silence the day an eighth block arrives —
the new toggle would be true, this guard would not see it, and the refusals would
not run for the adopter who set it. Ranging asks the values for what is there:
every block under `platform` that is a map and carries `create: true`.
`platform.enabled` is a bool and falls out; `platform.preflight` carries `enabled`
rather than `create` and falls out too.

EVERY READ IS NIL-SAFE, THROUGH A `default` CHAIN AT EVERY LEVEL, and the case it
is written for is a real test rather than defensive habit.

IT IS A `default` CHAIN AND NOT `dig`, AND THAT IS FORCED. `dig` is typed
`map[string]interface{}` and helm hands a template a `chartutil.Values`, so
`dig "platform" dict .Values` fails on EVERY render, including the bare default
one, with `error calling dig: interface conversion`. ADR-0777 asks for `dig` OR an
equivalent default chain; this is the equivalent one.

THE CHAIN IS UNIFORM AT EVERY LEVEL, AND NIL-SAFETY ALONE DOES NOT NEED IT UNIFORM.
ONE missing key is tolerated — the lookup yields nil and nothing raises — but a
SECOND field access on that nil DOES raise, which is why
`.Values.gateway.adminBootstrap.tokenSecret` and
`$platform.bootstrap.adminToken.secretName` cannot be written directly. Both forms
were measured on 2026-09-24, on helm 3.18.4 and 4.3.0 alike: each aborts the render
with `nil pointer evaluating interface {}.<field>`.

WHAT RAISES IS AN UNBROKEN DOTTED CHAIN, NOT DEPTH, and that is the part this
comment used to leave a reader to guess at. A PARENTHESIS BREAKS THE CHAIN.
`((.Values.a).b).c` and `(.Values.a.b).c` both yield nil and raise nothing; so does
`((.Values.a).b).c.d`, because once the root of an access is a parenthesised
expression no number of further accesses raises. Every read here that goes more than
one level deep is parenthesised, so every one of them is already chain-broken —
measured by removing EVERY `default` from the four deep reads while KEEPING the
parentheses, where the guard still refuses correctly on all three overlays of
`test_the_refusals_are_nil_safe_with_every_subchart_removed`, on both helms.

SO THE `default`s COERCE THE VALUE, AND THEY ALSO CARRY THE PARENTHESES. Coercion
is what keeps `empty`, `eq` and `toString` predictable on an absent key. The break
is theirs too, and inseparably: `default dict .Values.gateway` cannot be written
without parentheses around it, so deleting the call deletes the break with it and
leaves `.Values.gateway.adminBootstrap.tokenSecret` behind — which raises. DO NOT
"SIMPLIFY" ONE AWAY. Applying the same `default` at every level rather than only at
the two that raise is what keeps the rule readable: a reader does not have to count
how deep a lookup is to know whether it is safe.

`test_the_refusals_are_nil_safe_with_every_subchart_removed` IS WHERE THIS IS HELD,
and what it catches is stated rather than assumed. It opens this guard over a tree
with no subchart values at all, which is the only render where every level is
genuinely empty. It REDDENS on the mutation a contributor would really make — a
`default` deleted together with its parentheses — and on a direct
`.Values.platform.bootstrap.create`, each measured, each caught by the `nil pointer`
assertion rather than by a changed refusal. It does NOT redden on the artificial
deletion that keeps the parentheses, because that one leaves the chain broken and
moves only the coercion.

`test_the_parent_declares_no_templates_of_its_own` strips `dependencies` from a
copy of `Chart.yaml` and renders, so `.Values.platform` is ABSENT: an unguarded
`.Values.platform.bootstrap.create` RAISES there rather than evaluating false.
`.Values.gateway` needs the same treatment for a different reason — it exists in
`chart/values.yaml`, and `.Values.gateway.adminBootstrap` does not.

THE REFUSALS ARE ACCUMULATED AND RAISED ONCE. `fail` aborts at the first call, so
three separate `fail`s would make refusals two and three unreachable from any
values file that also trips the first — and a refusal no red case can reach is a
refusal nobody has shown to work. Every violation is collected, then one `fail`
carries them all.

A `fail` HERE ABORTS THE WHOLE ESTATE'S RENDER, exit 1 with ZERO objects, which is
the point: the install does not half-happen.
*/}}
{{- define "yadgar.validate" -}}
{{- $platform := default dict .Values.platform -}}
{{- $refusals := list -}}

{{/*
ADR-0787, AND THE ONE REFUSAL IN THIS FILE THAT SITS OUTSIDE THE `$creating`
GUARD. ADR-0787 rules that `platform` MAY install the third-party operators
— cert-manager, KEDA, mariadb-operator, CloudNativePG, Envoy Gateway, Argo CD and Prometheus — cluster-wide
behind `operators.create`, DEFAULT FALSE, in a release of its own. It is not a
path this parent chart offers, and this clause is what says so at render time
instead of letting an adopter find out half-way through an apply.

WHY A SINGLE RELEASE CANNOT DO BOTH. An operator's CRDs and the objects that need
them land in one apply, so a release that installs cert-manager and renders a
Certificate applies the Certificate against a CRD that does not exist yet. That is
the same failure `yadgarhq/platform`'s own mixed-release refusal names one level
down; this is the parent's half of it.

IT IS OUTSIDE THE `$creating` GUARD, AND THAT IS THE WHOLE POINT. The guard opens
only when some `platform.<name>.create` is true. `platform.operators.certManager.create`
true with `operators.create` absent leaves `$creating` EMPTY — `platform.operators`
is a map whose own `create` key is missing — so a refusal written inside the guard
would never run for the values file that most needs it. Measured on `main` before
this clause existed, helm 4.3.0:
`helm template yadgar chart/ --set platform.operators.certManager.create=true`
rendered exit 0 and 32 objects.

THE SUB-KEYS ARE SUFFICIENT ON THEIR OWN, WHICH IS WHY EACH ONE IS NAMED. Every
operator dependency in `platform` is declared
`condition: operators.<op>.create,operators.create`, and helm evaluates the FIRST
valid path and stops. So `operators.certManager.create: true` installs cert-manager
while `operators.create` is false. A refusal reading the top-level key alone is
therefore FALSE in that shape, and the hole is the one this comment opens with.

THE TOP-LEVEL KEY ALREADY REACHED A REFUSAL BEFORE THIS CLAUSE, BY ACCIDENT, and
that is recorded so nobody reads the top-level case as this clause's proof.
`platform.operators` is a map carrying `create: true`, so the `$creating` range
below picks it up and the admin-token and `platform.enabled` refusals fire on a
bare `--set platform.operators.create=true` — measured exit 1 on `main`. With
`platform.enabled` true and `gateway.adminBootstrap.tokenSecret` set, the same key
rendered exit 0 and 32 objects. THAT is the case this clause closes, and the test
sets both so the message it reads is unambiguously this clause's.

THE OVERLAP WITH `$creating` IS LEFT ALONE, DELIBERATELY. `platform.operators.create`
is not a toggle that renders a platform-layer object, so the admin-token refusal's
"this install renders the platform layer (platform.operators.create)" reads a little
wide when both fire. Excluding `operators` by name would be an enumeration in the
one block this file keeps free of them, and it would change a shipped refusal for a
render that aborts either way. The refusals are accumulated, so this one is in the
same message.

THE OPERATOR BLOCKS ARE RANGED OVER, NEVER ENUMERATED, for the reason the
`$creating` block below gives: a literal list goes stale in silence the day `platform`
adds an operator. Ranging also means the message names the key the ADOPTER wrote,
so it cannot name a key that does not exist. ONE NAME IS EXCLUDED, `create`, and
it is not an operator: it is the register key that sits in the same block. A
present entry other than `create` that is not a mapping is refused by name
(yaadgaar #334), because `platform` skips such an entry in silence and the
register key then decides, so `certManager: true` with `create: false` installs
nothing and tells nobody.

THE SEVEN NAMES ARE `certManager`, `keda`, `mariadbOperator`, `envoyGateway`, `argoCd`,
`prometheus` (joined the other five at `platform` 0.1.21) and `cloudnativePg` (joined
at `platform` 0.2.34, memory P10a), AND THEY
ARE READ OFF THE PIN. `platform` 0.2.18 — the version `Chart.yaml` pins today —
declares one `condition: operators.<name>.create,operators.create` per operator in
its own `Chart.yaml`, and `test_the_operator_sub_keys_are_the_ones_the_pinned_platform_declares`
reads that set off the vendored tarball and holds `THE_OPERATOR_SUB_KEYS` equal to
it. Its `values.yaml` declares `operators.create: false` and NO per-operator block,
so an adopter's `platform.operators.certManager: null` is not deleted the way the
null arm below describes: it reaches this range, and `invalid` is reported as `null`.
The names are carried by the TEST rather than by this template, which ranges: the
assertion therefore reads `platform`'s list and not a copy of this file's.

A PRESENT NON-MAP `platform.operators` IS REFUSED RATHER THAN READ, and the type
is tested on the RAW value because testing it after a `default` covers only half
the shapes. `default` substitutes on an EMPTY value, so `default dict true` is
`true` and `default dict false` is `dict` — an arm reading `kindIs "map"` off the
COERCED value therefore sees `false`, `null`, `0`, `""` and `[]` as the key being
ABSENT and permits every one of them. Measured on helm 4.3.0, with
`platform.enabled` true and the admin token set so no other refusal fires: at the
commit that first carried this clause, `true`, `yes` and `[a]` refused while
`false`, `null`, `0`, `""` and `[]` rendered exit 0. `[]` permitting while `[a]`
refused is the incoherence that found it.

`false` IS THE LOAD-BEARING ROW, not `true`. It is what an adopter writes who read
"default false" and wanted to be explicit, and helm leaves a dependency ENABLED
when NO path of a multi-path `condition:` resolves — so a permitted
`platform.operators: false` turns the whole operator set on one layer down. It did
not ship a mixed release only because `platform`'s own guard then aborted with
`can't evaluate field create in type bool`, which is the stack trace this clause
exists to replace with a key name. Measured before the raw-value arm: that same
trace for `--set platform.operators=true`, and `--set platform.operators=yes` too.

THE PRESENCE TEST IS `hasKey` AND IT HAS TO BE. `kindOf` reports `invalid` for an
explicit `operators: null` and for no `operators` key at all, so nothing reading
the value alone can tell them apart — measured on helm 4.3.0: `hasKey` is true for
the first and false for the second. An explicit null is a key the adopter wrote,
so it is refused, and `invalid` is reported to them as `null`.

AND THAT NULL ARM REACHES LESS THAN IT READS, WHICH IS A PIN'S DOING RATHER THAN
THIS CLAUSE'S. Helm DELETES a key whose value is null when a chart in the tree
DECLARES that key, and it does not put the declared default back — so once
`platform` began shipping `operators.create: false` at 0.1.9, an adopter's
`platform.operators: null` is gone before any template runs and the `hasKey` above
reads FALSE. That is indistinguishable here from an adopter who never wrote the
key, which is every other adopter, so this clause going quiet on that one shape is
correct. `platform` 0.1.11 refuses it from the one place the information survives —
arm one of its own `templates/render-checks.yaml`, naming the key as DELETED — and
`test_the_parent_refuses_a_platform_operators_key_that_is_not_a_mapping` records
which chart answers which shape. The arm below is NOT dead: with no subchart
declaring the key nothing triggers the deletion, and over
`chart_without_its_dependencies` this clause refuses `operators: null` by name on
helm 3.20.2 and 4.3.0 alike, measured 2026-09-26.

DO NOT MAKE THIS "NIL-SAFE" BY WIDENING THE `default`. Applying `default dict` to
`platform`'s sibling guard was measured to convert a crash into a SILENT mixed
release — exit 0 and no refusal from either guard. Refuse a present non-map; never
coerce it and read it.

IT IS A REAL TYPO RATHER THAN A HYPOTHETICAL, and refusing it is not the same
choice the `$creating` block below makes. That block SKIPS a non-map, which is
right there: it is looking for blocks and a scalar is simply not one. Here the key
itself is the thing the parent does not offer, so a scalar under that name is an
adopter asking for the operators path in a shape no key can be read out of. What
`platform` does with a bool where it expects a mapping is `platform`'s to say, and
0.2.18 says it by name in its own `templates/render-checks.yaml`. The refusal here
says what is wrong and claims nothing about that.
*/}}
{{- $operatorKeys := list -}}
{{- $operatorsShape := "" -}}
{{- if kindIs "map" $platform -}}
{{- if hasKey $platform "operators" -}}
{{- if not (kindIs "map" $platform.operators) -}}
{{- $operatorsShape = kindOf $platform.operators -}}
{{- if eq $operatorsShape "invalid" -}}
{{- $operatorsShape = "null" -}}
{{- end -}}
{{- end -}}
{{- end -}}
{{- end -}}
{{- if $operatorsShape -}}
{{- $refusals = append $refusals (printf (join "" (list
      "platform.operators is a %s rather than a mapping, so no operators key can be read out of it. "
      "This parent chart offers no operators path at all: ADR-0787 rules that `platform` installs "
      "cert-manager, KEDA, mariadb-operator, CloudNativePG, Envoy Gateway, Argo CD and Prometheus behind "
      "operators.create, "
      "default false, in a release of its own. Remove platform.operators from this values file."))
      $operatorsShape) -}}
{{- else -}}
{{- $operators := default dict $platform.operators -}}
{{- if kindIs "bool" $operators.create -}}
{{- if $operators.create -}}
{{- $operatorKeys = append $operatorKeys "platform.operators.create" -}}
{{- end -}}
{{- end -}}
{{- range $name, $block := $operators -}}
{{- if kindIs "map" $block -}}
{{- if kindIs "bool" $block.create -}}
{{- if $block.create -}}
{{- $operatorKeys = append $operatorKeys (printf "platform.operators.%s.create" $name) -}}
{{- end -}}
{{- else if hasKey $block "create" -}}
{{- $createShape := kindOf $block.create -}}
{{- if eq $createShape "invalid" -}}
{{- $createShape = "null" -}}
{{- end -}}
{{- $refusals = append $refusals (printf (join "" (list
      "platform.operators.%s.create is a %s rather than a boolean, so this chart cannot read it as a "
      "toggle. helm compares a toggle against a bool, and a value of any other type aborts the whole "
      "render on an incompatible-types comparison where a key name is what you need. Write true or "
      "false unquoted, or remove the key."))
      $name $createShape) -}}
{{- end -}}
{{- else if ne $name "create" -}}
{{- $blockShape := kindOf $block -}}
{{- if eq $blockShape "invalid" -}}
{{- $blockShape = "null" -}}
{{- end -}}
{{- $refusals = append $refusals (printf (join "" (list
      "platform.operators.%s is a %s rather than a mapping, so no create key can be read out of it. "
      "Write platform.operators.%s as a mapping with a create key, or remove it. `create` alone is "
      "the register key and is not an operator block; every other entry under platform.operators "
      "is one, and `platform` skips a block that is not a mapping without a word."))
      $name $blockShape $name) -}}
{{- end -}}
{{- end -}}
{{- end -}}
{{- if $operatorKeys -}}
{{- $operatorsAsked := join ", " $operatorKeys -}}
{{- $refusals = append $refusals (printf (join "" (list
      "%s asks this parent chart to install third-party operators, and the parent offers no such "
      "path. ADR-0787 rules that `platform` MAY install cert-manager, KEDA, mariadb-operator, CloudNativePG, Envoy "
      "Gateway, Argo CD and Prometheus cluster-wide behind operators.create, default false, in a RELEASE OF ITS "
      "OWN installed before this one. One release cannot do both: an operator's CRDs and the objects "
      "that need them land in a single apply, so the objects are applied against definitions that do "
      "not exist yet and the install fails half-way. Set %s false here, and install the operators "
      "from `platform` on its own."))
      $operatorsAsked $operatorsAsked) -}}
{{- end -}}

{{/*
Every `platform.<name>.create` that is true, by name, in key order.

THE TYPE ARM IS HERE AND NOT ONLY IN THE OPERATORS CLAUSE ABOVE, because the
refusals are ACCUMULATED and the one `fail` runs last: a `platform.operators.create`
the clause above declined to read still reaches this range, and
`eq (default false $block.create) true` aborts the render on it before that `fail`
is ever reached. Measured on helm 4.3.0 — `platform.operators.create: 1` raised
`incompatible types for comparison: float64 and bool` at this line, both on `main`
and at the commit that first carried the operators clause. Refusing here names the
key for every `platform.<name>.create`, the operators one included, and names it
exactly once.

`default false` IS NIL-SAFE AND NEVER TYPE-SAFE. It substitutes on an EMPTY value,
so it turns an absent key into `false` and hands a present `"true"` or `1` straight
to `eq`.

A PRESENT NIL `create` USED TO BE LEFT ALONE HERE, ON A REASON THAT IS FALSE FOR
THE ONE BLOCK THAT MATTERS, `nats`. The argument was that a nil never raised — `default
false nil` is `false`, that comparison is legal — so it could be read as false
"exactly as before". It is read as false HERE. Helm's dependency resolver does not
read it as false at all: `platform` declares `nats` under `condition: nats.create`,
and helm leaves a dependency ENABLED when the path its condition names does not
resolve. MEASURED 2026-09-26 against `platform` 0.1.12 on helm 3.20.2 and 4.3.0
alike: `platform.nats.create:` with nothing after it rendered EXIT 0 with 37
objects against the 32 of the bare default, the broker's five documents among them
and its `nats-ingress` NetworkPolicy NOT among them — the broker installed, with
nothing in front of it, out of a key this clause had just read as false.

SO ANY PRESENT `create` THAT IS NOT A BOOL IS REFUSED, AND `invalid` IS REPORTED AS
`null`. `hasKey` is what separates a present nil from an ABSENT key, because
`kindOf` answers `invalid` to both and cannot tell them apart (ADR-0794) — and an
absent `create` is what `cert-manager`, `keda`, `mariadb-operator`, `prometheus`,
`global` and `preflight` all have in a default render, so refusing on the kind
alone would refuse every render in the estate.

IT IS REFUSED FOR EVERY BLOCK RATHER THAN FOR THE DEPENDENCIES BY NAME, and
that is the ranging discipline this file already states rather than a widening
nobody asked for. Nothing in the VALUES says which `platform.<name>` blocks are
chart dependencies; `platform`'s own `Chart.yaml` does, and this chart does not
read it. An enumeration here would be a list to keep in step by attention, and the
day `platform` puts a further top-level block behind a `condition:` the list
would be wrong and silent. At `platform` 0.2.19 the only top-level block behind a
`condition:` is `nats`. The six operator conditions sit under `operators`, which
the operators clause above covers. For a block that is NOT a dependency the
refusal costs an adopter a values file that rendered nothing from a toggle they
did write, which is not a configuration anyone wants either.

`platform.operators.create` IS NOT REACHED BY THIS ARM AND DOES NOT NEED TO BE.
Helm DELETES that key when it is nulled, because `platform` declares it, so the
parent sees `hasKey` FALSE and cannot tell it from the adopter who never wrote it.
`platform` 0.1.12 refuses that one itself, from the one place the information
survives. `nats.create` nulls differently — the `nats` SUBCHART's own values are
coalesced into `platform.nats`, so the key comes back PRESENT and nil rather than
deleted — which is why this arm sees it and that one it does not.

A NIL OPERATOR SUB-KEY WAS OUT OF SCOPE AND IS NOW REFUSED (yaadgaar #532). `platform.
operators.certManager.create:` with nothing after it rendered 32 objects at exit 0 on
both helm lines: the condition's FIRST path is unreadable, so helm falls through to
`operators.create`. That fall-through made it harmless, and it also means the
line decides nothing: the adopter wrote a toggle and `operators.create` answers
for it. `platform` declares no per-operator block, so helm keeps the nested nil
and this chart can see it. The sub-key range below therefore refuses a present nil
`create` as it refuses any other non-bool, reported as `null`, and the two ranges
now agree.
*/}}
{{- $creating := list -}}
{{- if kindIs "map" $platform -}}
{{- range $name, $block := $platform -}}
{{- if kindIs "map" $block -}}
{{- if kindIs "bool" $block.create -}}
{{- if $block.create -}}
{{- $creating = append $creating (printf "platform.%s.create" $name) -}}
{{- end -}}
{{- else if hasKey $block "create" -}}
{{- $wrote := kindOf $block.create -}}
{{- if eq $wrote "invalid" -}}{{- $wrote = "null" -}}{{- end -}}
{{- $refusals = append $refusals (printf (join "" (list
      "platform.%s.create is a %s rather than a boolean, so this chart cannot read it as a toggle. "
      "helm compares a toggle against a bool, and a value of any other type aborts the whole render "
      "on an incompatible-types comparison where a key name is what you need. A null is worse than "
      "an abort: `platform` declares nats under `condition: nats.create`, and helm leaves a "
      "dependency ENABLED when the path its condition names does not resolve — so a nulled toggle "
      "on a block that is a chart dependency installs it rather than leaving it out. Write true or "
      "false unquoted, or remove the key."))
      $name $wrote) -}}
{{- end -}}
{{- end -}}
{{- end -}}
{{- end -}}

{{/*
ADR-0807: `platform.enabled` FALSE TURNS THE WHOLE PLATFORM LAYER OFF, whatever the
`create` toggles say. `platform` is declared under `condition: platform.enabled`,
so helm leaves the subchart out and none of its objects render. The `create`
toggles are then inert, and the guard below is shut by emptying `$creating`: the
admin-token and `iam-keys` refusals are about Secrets the bootstrap Job mints, and
with the layer off it mints nothing.

ADR-0777's REFUSAL 3 IS RETIRED BY THE SAME RULING. It refused a `create` left true
with `platform.enabled` false, to catch an adopter who forgot `enabled: true`. The
defaults now set `enabled` true (ADR-0803 step B6), so it fired almost only on a
deliberate opt-out, which then took about ten keys. The opt-out is now two:
`platform.enabled: false` and `gateway.adminBootstrap.tokenSecret: ""`.

THE SECOND KEY IS DOCUMENTED, NOT REFUSED, and that is measured rather than
chosen. With the layer off nothing mints the admin token, and the gateway exits at
boot on a named Secret it cannot read — so a refusal naming a forgotten
`tokenSecret` clear looked right. It cannot be told apart from D80's all-off
render, which sets every `enabled` false and leaves that string alone: the refusal
failed `d80_portability.py`'s all-off pass, and this suite's copy of it, on
2026-09-27. ADR-0807 records the requirement in the README and the example.

ONLY A BOOL `false` IS "OFF". An absent or non-bool `platform.enabled` leaves the
dependency ENABLED in helm, and the shape refusal further down names it whatever
the `create` toggles say — it sits outside the guard for that reason.
*/}}
{{- $tokenSecret := default "" (default dict (default dict .Values.gateway).adminBootstrap).tokenSecret -}}
{{- if and (kindIs "bool" $platform.enabled) (not $platform.enabled) -}}
{{- $creating = list -}}
{{- end -}}

{{- if $creating -}}
{{- $asked := join ", " $creating -}}

{{/*
RULING 5. `gateway.adminBootstrap.tokenSecret` defaults EMPTY, which renders no
token file, no mount and no volume — the administrative bootstrap path disabled,
every other route serving, and the estate answering 503 to the one request that
creates the first user. An install of the whole estate with no admin token is an
estate nobody can create a user in, and the parent refuses it at render rather
than shipping it.
*/}}
{{- if empty $tokenSecret -}}
{{- $refusals = append $refusals (printf (join "" (list
      "gateway.adminBootstrap.tokenSecret is empty, and this install renders the platform layer (%s). "
      "An empty value renders no token file, no mount and no volume: the administrative bootstrap route "
      "is disabled and the estate answers 503 to the one request that creates the first administrator. "
      "Set gateway.adminBootstrap.tokenSecret to the name of the Secret the bootstrap Job mints."))
      $asked) -}}
{{- end -}}

{{/*
THE TWO NAMES ARE ONE NAME. The bootstrap Job MINTS a Secret under
`platform.bootstrap.adminToken.secretName`, and the gateway MOUNTS a Secret under
`gateway.adminBootstrap.tokenSecret`. Two values that disagree is an install in
which the token exists and nothing reads it, and the symptom is the same 503 the
refusal above is about — reached by a different route, which is why it is its own
refusal rather than a clause of that one.
*/}}
{{- $bootstrap := default dict $platform.bootstrap -}}
{{- if eq (default false $bootstrap.create) true -}}
{{- $minted := default "" (default dict $bootstrap.adminToken).secretName -}}
{{- if ne (toString $minted) (toString $tokenSecret) -}}
{{- $refusals = append $refusals (printf (join "" (list
      "platform.bootstrap.adminToken.secretName is %q and gateway.adminBootstrap.tokenSecret is %q, "
      "and platform.bootstrap.create is true. The bootstrap Job mints the first name and the gateway "
      "mounts the second, so two different names leave the token minted and unread. Set the two keys "
      "to one value."))
      (toString $minted) (toString $tokenSecret)) -}}
{{- end -}}

{{/*
THE SAME SHAPE FOR `iam-keys`, AND THE ONE DIFFERENCE IS THAT ONLY ONE SIDE IS A
KEY. `platform.bootstrap.iamKeys.create` mints a Secret whose name is a LITERAL
in the Job's script — `mint iam-keys 32` and `create iam-keys`, with
`"metadata":{"name":"iam-keys"}` in the body it POSTs. `iam` mounts its keys under
`iam.keysSecret`, which IS a value and defaults to that same name. So an adopter
who renames the value while the toggle is on gets a Job minting one name and a
Deployment mounting another, and the volume is NOT optional: the pod sticks in
`ContainerCreating` on a Secret nothing ever created. Measured 2026-09-25 on helm
3.18.4 and 4.3.0 alike, before this clause existed: `example/values.yaml` plus
`iam.keysSecret: my-own-iam-keys` rendered exit 0 and 81 objects, the Job carrying
`"metadata":{"name":"iam-keys"}` and the `iam` Deployment `secretName:
my-own-iam-keys`.

IT IS NESTED UNDER `bootstrap.create` BECAUSE THE JOB IS. `platform`'s
`templates/bootstrap-secrets.yaml` opens `{{ if .Values.bootstrap.create }}` at
the top of the file and `{{ if $bootstrap.iamKeys.create }}` inside it, so
`iamKeys.create` true with `bootstrap.create` false mints NOTHING. Keyed on
`iamKeys.create` alone this would refuse a configuration that is not broken.

THE COMPARISON IS EXACT, NOT A PREFIX AND NOT A SUBSTRING, and the distinction is
load-bearing rather than pedantic: `my-own-iam-keys` and `iam-keys-2` both CONTAIN
`iam-keys` and both name a Secret the Job never mints.
`test_the_parent_refuses_a_renamed_iam_keys_secret` builds the superset case as
well as the disjoint one, so an implementation that matched loosely would go red.

THIS CLAUSE ASSUMES THE MINTED NAME IS A LITERAL, AND THAT MUST BE REVISITED IF IT
STOPS BEING ONE. `platform.bootstrap.iamKeys` carries `create` and nothing else
today — re-verified 2026-11-02 at `platform` 0.2.19, where that chart's own `values.yaml` argues
the omission under "WHY THE THREE NAMES ARE NOT KEYS HERE". Should `platform` ever
gain a key for the minted name, an adopter could rename BOTH sides coherently, and
a refusal keyed only on `iam.keysSecret` would then fire on a correct setup: the
comparison has to become minted-versus-mounted, like the admin token's above.
`test_the_minted_iam_keys_name_is_the_literal_this_refusal_assumes` reads the
rendered Job and reddens if the minted name stops being this literal.
*/}}
{{- if eq (default false (default dict $bootstrap.iamKeys).create) true -}}
{{- $keysSecret := default "" (default dict .Values.iam).keysSecret -}}
{{- if ne (toString $keysSecret) "iam-keys" -}}
{{- $refusals = append $refusals (printf (join "" (list
      "platform.bootstrap.iamKeys.create is true, so the bootstrap Job mints a Secret named exactly "
      "iam-keys, and iam.keysSecret is %q. The Job mints the first name and the iam Deployment mounts "
      "the second as a volume that is not optional, so two different names leave the keys minted, "
      "unread, and the iam pod stuck in ContainerCreating on a Secret nothing created. Set "
      "iam.keysSecret to iam-keys, or set platform.bootstrap.iamKeys.create false and bring the "
      "Secret yourself."))
      (toString $keysSecret)) -}}
{{- end -}}
{{- end -}}
{{- end -}}

{{/*
A `platform.enabled` HELM CANNOT READ, refused by name. ADR-0777's refusal 3 used
to sit here too — a `create` left true with `platform.enabled` false — and ADR-0807
retired it: `false` now turns the whole layer off, and the block above shuts this
guard for it. What remains is the state helm gets WRONG.

`platform` is declared under `condition: platform.enabled`, and helm leaves a
dependency ENABLED when the path its condition names does not resolve. Measured
2026-09-26 on helm 3.20.2 and 4.3.0 alike, with this clause's own `fail` neutered
so the render could be counted:

  platform.enabled: false, platform.valkey.create: true  -> 32 objects, 0 valkey documents
  platform.enabled: <null>, the same toggle              -> 35 objects, 2 valkey documents

So a null is the platform layer GOING IN out of a key the values file never said
to install. The only thing helm says about it is `Condition path
'platform.enabled' for chart platform returned non-bool value`, on stderr, beside
whatever else is being printed.

AND THE STRING SHAPES DID NOT REACH A MESSAGE AT ALL. `ne` compares a string to a
bool by raising: measured at the same time, `platform.enabled: "yes"` aborted with
`error calling ne: incompatible types for comparison: string and bool` at this
line — a stack trace where ADR-0794 requires a key name. Testing the KIND before
comparing is what removes that, and it is the same `kindIs "bool"` discipline the
`create` toggles above now use.

`enabled: yes` UNQUOTED IS A YAML 1.1 BOOL AND STAYS GREEN, measured: 35 objects,
exit 0, no refusal. Only the quoted form is a string.

NO `hasKey` IS NEEDED HERE, unlike the `create` arm above, and the difference is
worth stating because the two look like they should match. An ABSENT
`platform.enabled` and a present non-bool one both leave helm unable to resolve
the condition, so both belong in the same message — there is nothing for `hasKey`
to separate. Above, an absent `create` is the DEFAULT STATE of five blocks and had
to be told apart from a nulled one.
*/}}
{{- end -}}

{{/*
THE SHAPE REFUSAL SITS OUTSIDE THE `$creating` GUARD, AND IT USED TO SIT INSIDE IT.
Inside, it waited for a `create` toggle to open the guard, and a `platform.enabled`
helm cannot read needs none: helm leaves the dependency enabled whatever the
toggles say, and `platform`'s preflight Job renders on its own. Measured
2026-09-27 on helm 3.18.4 and 4.3.0: `platform.enabled:` null with all seven
`create` false rendered exit 0, no refusal, and four `platform` objects — the
preflight Job, its ServiceAccount, Role and RoleBinding. The toggles that asked,
if any, are still named.

D80's all-off pass is unaffected: it writes `platform.enabled` as a bool false.
*/}}
{{- if not (kindIs "bool" $platform.enabled) -}}
{{- $enabledShape := kindOf $platform.enabled -}}
{{- if eq $enabledShape "invalid" -}}{{- $enabledShape = "null" -}}{{- end -}}
{{- $askedBy := "" -}}
{{- if $creating -}}{{- $askedBy = printf ", and %s asks for the platform layer" (join ", " $creating) -}}{{- end -}}
{{- $refusals = append $refusals (printf (join "" (list
      "platform.enabled is a %s rather than true or false%s. "
      "`platform` is declared under `condition: platform.enabled`, and helm leaves a dependency "
      "ENABLED when the path its condition names does not resolve — so this does NOT leave the "
      "platform layer out, it installs it out of a key that says nothing, and the only warning is a "
      "`returned non-bool value` line on stderr. Write platform.enabled true or false unquoted."))
      $enabledShape $askedBy) -}}
{{- end -}}

{{/*
B-U6, PART 1 (ledger 925/770): EVERY CLIENT SECRET A MODULE NAMES MUST BE A KEY
OF `platform.certificates.leaves`.

FIVE KEYS NAME A CLIENT SECRET TODAY, VERIFIED AGAINST EACH CHART'S OWN
VALUES AND SCHEMA RATHER THAN ASSUMED: `gateway.clientCertificate.secret`
(one leaf shared across gateway's three upstream dials — iam, task and
project, each gated by that dial's own `tls.enabled`), `iam.iamDb.tls.clientCertSecret`,
`task.taskDb.tls.clientCertSecret` and `project.projectDb.tls.clientCertSecret`
— measured at the pinned `gateway` 0.10.2, `iam` 0.10.0, `task` 0.7.0 and
`project` 0.3.0. Each is the Secret a caller mounts to PRESENT its own client
certificate, the opposite direction from `<dial>.tls.caSecret`, which VERIFIES
the server and is a different key this clause says nothing about.

TAG P6 ADDS `tag.tagDb.tls.clientCertSecret`, the leaf `tag` presents to
`tag-db` (`tag-client-tls`, CN `tag-caller`), read the same way at the pinned
`tag` 0.1.0.

A FIFTH KEY NOW JOINS THEM (ADR-0885): `iam.nats.tls.clientCertSecret`, iam's
own client leaf for the broker hop — measured at the pinned `iam` 0.11.0
schema, `nats.tls` now declares `clientCertSecret` alongside `enabled` and
`caSecret`. `gateway`'s NATS and valkey hops present no SEPARATE key: measured
at the pinned `gateway` 0.12.0, `nats.tls` and `valkey.tls` each still declare
only `enabled`/`caSecret`, and `templates/deployment.yaml` mounts the SAME
`clientCertificate.secret` already in `$clientSecrets` below for every one of
gateway's five dials (`$presentsIdentity`). So gateway's NATS/valkey hops are
already covered by the `gateway.clientCertificate.secret` entry; only iam's
new key is added here.

THE OPPOSITE-DIRECTION `<dial>.tls.caSecret` KEYS NOW HAVE A NATS/VALKEY
CROSS-CHECK TOO, in `$upstreamCaSecrets` gathered beside `$clientCaSecrets`
below: `gateway.nats.tls.caSecret`, `gateway.valkey.tls.caSecret` and
`iam.nats.tls.caSecret` are each the bundle a CLIENT verifies the broker or
the cache against, not a server verifying a caller — a different clause from
the one `$clientCaSecrets` gathers, but the same underlying invariant: every
leaf's Secret carries the issuing CA's `ca.crt`, so the name must still be a
key of `platform.certificates.leaves` — WHEN `platform` RUNS THAT BROKER OR
CACHE AT ALL (`.runs`, at the gather site below): a bring-your-own broker or
cache names its own, different CA on purpose, and this clause has nothing to
say about it. The gRPC dials' own `<dial>.tls.caSecret` keys (`iamDb.tls.caSecret`
and so on) remain outside every clause here.

SKIPPED WHEN `platform` IS NOT A KEY OF `.Subcharts` — `platform.enabled:
false`, or helm would not have resolved the dependency, so `leaves` does not
exist to check against (gate [I]; measured 2026-10-08 on helm 3.18.4 and
4.3.0: `(default dict (default dict .Subcharts.platform).Values).enabled` raises `nil pointer evaluating
interface {}.Values` once `platform.enabled` is false and the pin carries
`chart/ci/values.yaml`'s twelve switches). SKIPPED AGAIN WHEN
`platform.certificates.create` is not exactly `true`, for the reason
`certificates.yaml` itself skips: an adopter running their own CA mints these
Secrets under a name this chart never sees.

A SECRET NAME LEFT EMPTY IS NOT CHECKED. Four of the five keys default to
`""`, meaning "present no client certificate on this hop" — a valid
configuration this clause has nothing to say about; `iam.nats.tls.clientCertSecret`
is the exception, DEFAULT NON-EMPTY (`iam-client-tls`, ADR-0885) because iam
already held that leaf for a different mount before this key existed. Only
a NAMED secret is
checked against the leaf map, and the comparison is exact: `hasKey`, never a
prefix or a substring, for the reason `test_the_parent_refuses_a_renamed_iam_keys_secret`
already states for the admin-token pair above.
*/}}
{{- if hasKey .Subcharts "platform" -}}
{{- $platformValues := (default dict .Subcharts.platform).Values -}}

{{/*
B-U6, PART 1b (ruling R7, coordinator update 2026-10-08): THE SIX SERVERS' OWN
`tls.clientCaSecret` — the bundle each verifies a CALLER against — gets the
same "is a key of platform.certificates.leaves" check, now that all six B-U5
contracts are merged and the key renders (B-U5E convention item 4).

A LEAF'S SECRET CARRIES THE ISSUING CA'S BUNDLE TOO, which is why any leaf
name satisfies a `clientCaSecret`. cert-manager writes `ca.crt` — the full
certificate of the issuer that signed the leaf — into EVERY Certificate's
target Secret, not only `tls.crt`/`tls.key`; every leaf in this estate is
signed by the one internal CA (`platform.certificates.issuerRef`), so every
leaf's `ca.crt` is the SAME bundle. The convention of a server naming its OWN
serving leaf (`iam-db.tls.clientCaSecret: iam-db-tls`) is a locality
convention, not a requirement this clause enforces — any leaf key renders a
usable bundle.

`platform.internalCA.name` IS REFUSED BY NAME, EXPLICITLY, RATHER THAN LEFT TO
THE GENERIC "not a key of platform.certificates.leaves" CHECK BELOW. That
Secret is NOT a leaf — it is the CA's OWN Certificate, and cert-manager writes
the CA's PRIVATE KEY into it (`tls.key`), not only a public bundle. Mounting
it as a client-CA bundle hands the pod the authority to SIGN new certificates,
a materially different risk from a typo'd name, so it gets its own sentence
rather than sharing the generic one.

THIS CHECK SITS OUTSIDE `certificates.create`, DELIBERATELY (coordinator
review 2026-10-09): the danger is `platform.internalCA.create` minting that
Secret at all, which is independent of whether THIS chart also issues the
leaves under `certificates.leaves` — an adopter running `internalCA.create:
true` with `certificates.create: false` (their own CA, somebody else's
leaves) still must not point a `clientCaSecret` at the one Secret that holds
the CA's private key. The GENERIC not-a-leaf check, below, still needs
`certificates.leaves` to exist and stays inside that guard; this one does not
read `leaves` at all, so it does not need it.
*/}}
{{- $internalCaName := default "yadgar-internal-ca" (default dict $platformValues.internalCA).name -}}
{{/*
HEAT'S OWN CERTIFICATE MAY NOT WRITE A SECRET THE PLATFORM MINTS OUTSIDE ITS
LEAVES (delta review of chart#161). This sits OUTSIDE `certificates.create`, by
the convention stated just above: `platform.certificates.create: false` with
`internalCA.create` still true is a legitimate posture, and heat's own
`values.yaml` says its opt-in Certificate exists for an install with no
platform leaf for heat. So `heat.clientCertificate.create: true` is allowed
here, and only two names are refused: `platform.internalCA.name` (two
Certificates would write the CA's own Secret, private key included, and every
leaf would break) and `platform.edgeTLS.name`, the edge leaf's Secret (heat's
`heat-caller` leaf would replace the certificate the edge serves). Both names
are read from the platform values, never as literals. Inside
`certificates.create` the clause further down refuses the toggle outright.
*/}}
{{- $heatOwnCreateRaw := (default dict (default dict (default dict .Subcharts.heat).Values).clientCertificate).create -}}
{{- if and (kindIs "bool" $heatOwnCreateRaw) $heatOwnCreateRaw -}}
{{- $heatOwnName := default "" (default dict (default dict (default dict .Subcharts.heat).Values).clientCertificate).secretName -}}
{{- $edgeTlsName := default "" (default dict $platformValues.edgeTLS).name -}}
{{- if and $heatOwnName (or (eq $heatOwnName $internalCaName) (and $edgeTlsName (eq $heatOwnName $edgeTlsName))) -}}
{{- $refusals = append $refusals (printf (join "" (list
      "heat.clientCertificate.secretName is %q, a Secret the platform layer already writes: "
      "platform.internalCA.name is %q and platform.edgeTLS.name is %q. heat's own Certificate "
      "(heat.clientCertificate.create true) would write its heat-caller leaf into that Secret, "
      "breaking the internal CA or replacing the edge certificate. Name a Secret of heat's own, "
      "such as the chart default heat-caller-tls."))
      $heatOwnName $internalCaName $edgeTlsName) -}}
{{- end -}}
{{/*
A SECRET A BOOTSTRAP JOB OR A DATABASE OPERATOR MINTS (yaadgaar #1333, residual of
the chart#161 third-pass review, ADR-1877). Outside `certificates.create` as well,
for the same reason as above: the Job and the operators run whatever the leaves
do, and a leaf written over a credential Secret leaves its service without that
credential. Sources:
 - `valkey-password`, `nats-auth`, `nats-auth-gateway`, `nats-auth-audit` and
   `iam-keys`: LITERALS in `platform`'s Job script (`mint valkey-password`,
   `"metadata":{"name":"..."}`). `platform.valkey.passwordSecret.name` only names
   the Secret the valkey pod mounts, so that value is read too (harmless) but
   does not replace the literal. The consumer keys (`iam.nats.passwordSecret`
   and the like) are the mounting side and may be renamed. This list is the one
   literal set here, and
   `test_the_parents_refused_list_covers_every_secret_the_bootstrap_job_posts`
   renders every name the Job posts and requires the refusal for each.
 - `platform.bootstrap.adminToken.secretName`, a platform value.
 - every `<module>-db` subchart, found by walking `.Subcharts`:
   `database.passwordSecret` and `database.instance.rootPasswordSecret`
   (mariadb-operator generates both, `generate: true` on the MariaDB CR),
   `database.appPasswordSecret` (the `app-password-hook` Job, behind
   `createAppAccount`), and for a CloudNativePG cluster (memory-db, host
   `<cluster>-rw`) the `<cluster>-ca`, `<cluster>-server` and
   `<cluster>-replication` Secrets, with `<cluster>-app` being its
   `database.passwordSecret`. For every non-empty host (a MariaDB CR is named
   `database.host`, and the render checks allow a host that ends `-rw`, so this
   is not an else of the CloudNativePG branch) mariadb-operator mints `<host>-ca` (it holds `ca.key`),
   `<host>-server-cert`, `<host>-client-cert` and `<host>-ca-bundle`, because the
   CR renders `spec.tls` with no server or client CA or cert Secret reference;
   they are listed whatever `tls.enabled` says. A missing key reads as empty.
*/}}
{{- $minted := list "valkey-password" "nats-auth" "nats-auth-gateway" "nats-auth-audit" "iam-keys" -}}
{{- $minted = append $minted (default "" (default dict (default dict $platformValues.valkey).passwordSecret).name) -}}
{{- $minted = append $minted (default "" (default dict (default dict $platformValues.bootstrap).adminToken).secretName) -}}
{{- range $subName, $sub := .Subcharts -}}
{{- if hasSuffix "-db" $subName -}}
{{- $db := default dict (default dict $sub.Values).database -}}
{{- $minted = append $minted (default "" $db.passwordSecret) -}}
{{- $minted = append $minted (default "" $db.appPasswordSecret) -}}
{{- $minted = append $minted (default "" (default dict $db.instance).rootPasswordSecret) -}}
{{- $host := toString (default "" $db.host) -}}
{{- if $host -}}
{{- $minted = concat $minted (list (printf "%s-ca" $host) (printf "%s-server-cert" $host) (printf "%s-client-cert" $host) (printf "%s-ca-bundle" $host)) -}}
{{- end -}}
{{- if hasSuffix "-rw" $host -}}
{{- $cluster := trimSuffix "-rw" $host -}}
{{- $minted = concat $minted (list (printf "%s-ca" $cluster) (printf "%s-server" $cluster) (printf "%s-replication" $cluster)) -}}
{{- end -}}
{{- end -}}
{{- end -}}
{{- if and $heatOwnName (has $heatOwnName $minted) -}}
{{- $refusals = append $refusals (printf (join "" (list
      "heat.clientCertificate.secretName is %q, a Secret a bootstrap Job or a database operator (mariadb-operator, "
      "CloudNativePG) mints at run time: a platform valkey, admin-token, nats-auth or iam-keys Secret, or a "
      "database password, root-password or CA Secret. heat's own Certificate (heat.clientCertificate.create true) "
      "would write its heat-caller leaf over that credential, and the service that mounts it would lose it. "
      "Name a Secret of heat's own, such as the chart default heat-caller-tls."))
      $heatOwnName) -}}
{{- end -}}
{{- end -}}
{{- $clientCaSecrets := list -}}
{{- $iamClientCa := default "" (default dict (default dict (default dict .Subcharts.iam).Values).tls).clientCaSecret -}}
{{- if $iamClientCa -}}
{{- $clientCaSecrets = append $clientCaSecrets (dict "key" "iam.tls.clientCaSecret" "name" $iamClientCa) -}}
{{- end -}}
{{- $taskClientCa := default "" (default dict (default dict (default dict .Subcharts.task).Values).tls).clientCaSecret -}}
{{- if $taskClientCa -}}
{{- $clientCaSecrets = append $clientCaSecrets (dict "key" "task.tls.clientCaSecret" "name" $taskClientCa) -}}
{{- end -}}
{{- $projectClientCa := default "" (default dict (default dict (default dict .Subcharts.project).Values).tls).clientCaSecret -}}
{{- if $projectClientCa -}}
{{- $clientCaSecrets = append $clientCaSecrets (dict "key" "project.tls.clientCaSecret" "name" $projectClientCa) -}}
{{- end -}}
{{- $iamDbClientCa := default "" (default dict (default dict (default dict (index .Subcharts "iam-db")).Values).tls).clientCaSecret -}}
{{- if $iamDbClientCa -}}
{{- $clientCaSecrets = append $clientCaSecrets (dict "key" "iam-db.tls.clientCaSecret" "name" $iamDbClientCa) -}}
{{- end -}}
{{- $taskDbClientCa := default "" (default dict (default dict (default dict (index .Subcharts "task-db")).Values).tls).clientCaSecret -}}
{{- if $taskDbClientCa -}}
{{- $clientCaSecrets = append $clientCaSecrets (dict "key" "task-db.tls.clientCaSecret" "name" $taskDbClientCa) -}}
{{- end -}}
{{- $projectDbClientCa := default "" (default dict (default dict (default dict (index .Subcharts "project-db")).Values).tls).clientCaSecret -}}
{{- if $projectDbClientCa -}}
{{- $clientCaSecrets = append $clientCaSecrets (dict "key" "project-db.tls.clientCaSecret" "name" $projectDbClientCa) -}}
{{- end -}}
{{- $tagClientCa := default "" (default dict (default dict (default dict .Subcharts.tag).Values).tls).clientCaSecret -}}
{{- if $tagClientCa -}}
{{- $clientCaSecrets = append $clientCaSecrets (dict "key" "tag.tls.clientCaSecret" "name" $tagClientCa) -}}
{{- end -}}
{{- $tagDbClientCa := default "" (default dict (default dict (default dict (index .Subcharts "tag-db")).Values).tls).clientCaSecret -}}
{{- if $tagDbClientCa -}}
{{- $clientCaSecrets = append $clientCaSecrets (dict "key" "tag-db.tls.clientCaSecret" "name" $tagDbClientCa) -}}
{{- end -}}
{{- $memoryClientCa := default "" (default dict (default dict (default dict .Subcharts.memory).Values).tls).clientCaSecret -}}
{{- if $memoryClientCa -}}
{{- $clientCaSecrets = append $clientCaSecrets (dict "key" "memory.tls.clientCaSecret" "name" $memoryClientCa) -}}
{{- end -}}
{{- $memoryDbClientCa := default "" (default dict (default dict (default dict (index .Subcharts "memory-db")).Values).tls).clientCaSecret -}}
{{- if $memoryDbClientCa -}}
{{- $clientCaSecrets = append $clientCaSecrets (dict "key" "memory-db.tls.clientCaSecret" "name" $memoryDbClientCa) -}}
{{- end -}}
{{- $agentPromptClientCa := default "" (default dict (default dict (default dict (index .Subcharts "agent-prompt")).Values).tls).clientCaSecret -}}
{{- if $agentPromptClientCa -}}
{{- $clientCaSecrets = append $clientCaSecrets (dict "key" "agent-prompt.tls.clientCaSecret" "name" $agentPromptClientCa) -}}
{{- end -}}
{{- $agentPromptDbClientCa := default "" (default dict (default dict (default dict (index .Subcharts "agent-prompt-db")).Values).tls).clientCaSecret -}}
{{- if $agentPromptDbClientCa -}}
{{- $clientCaSecrets = append $clientCaSecrets (dict "key" "agent-prompt-db.tls.clientCaSecret" "name" $agentPromptDbClientCa) -}}
{{- end -}}
{{- $blockClientCa := default "" (default dict (default dict (default dict (index .Subcharts "block")).Values).tls).clientCaSecret -}}
{{- if $blockClientCa -}}
{{- $clientCaSecrets = append $clientCaSecrets (dict "key" "block.tls.clientCaSecret" "name" $blockClientCa) -}}
{{- end -}}
{{- $blockDbClientCa := default "" (default dict (default dict (default dict (index .Subcharts "block-db")).Values).tls).clientCaSecret -}}
{{- if $blockDbClientCa -}}
{{- $clientCaSecrets = append $clientCaSecrets (dict "key" "block-db.tls.clientCaSecret" "name" $blockDbClientCa) -}}
{{- end -}}
{{- $auditClientCa := default "" (default dict (default dict (default dict .Subcharts.audit).Values).tls).clientCaSecret -}}
{{- if $auditClientCa -}}
{{- $clientCaSecrets = append $clientCaSecrets (dict "key" "audit.tls.clientCaSecret" "name" $auditClientCa) -}}
{{- end -}}
{{- $auditDbClientCa := default "" (default dict (default dict (default dict (index .Subcharts "audit-db")).Values).tls).clientCaSecret -}}
{{- if $auditDbClientCa -}}
{{- $clientCaSecrets = append $clientCaSecrets (dict "key" "audit-db.tls.clientCaSecret" "name" $auditDbClientCa) -}}
{{- end -}}
{{- $heatClientCa := default "" (default dict (default dict (default dict .Subcharts.heat).Values).tls).clientCaSecret -}}
{{- if $heatClientCa -}}
{{- $clientCaSecrets = append $clientCaSecrets (dict "key" "heat.tls.clientCaSecret" "name" $heatClientCa) -}}
{{- end -}}
{{- $heatDbClientCa := default "" (default dict (default dict (default dict (index .Subcharts "heat-db")).Values).tls).clientCaSecret -}}
{{- if $heatDbClientCa -}}
{{- $clientCaSecrets = append $clientCaSecrets (dict "key" "heat-db.tls.clientCaSecret" "name" $heatDbClientCa) -}}
{{- end -}}
{{/* queue P7 (yaadgaar #855): the three queue servers join the client-CA leaf-map check; recall (yaadgaar #1565) joins them. */}}
{{- range $module := list "queue-db" "queue" "write" "recall" -}}
{{- $queueClientCa := default "" (default dict (default dict (default dict (index $.Subcharts $module)).Values).tls).clientCaSecret -}}
{{- if $queueClientCa -}}
{{- $clientCaSecrets = append $clientCaSecrets (dict "key" (printf "%s.tls.clientCaSecret" $module) "name" $queueClientCa) -}}
{{- end -}}
{{- end -}}
{{- range $clientCaSecrets -}}
{{- if eq .name $internalCaName -}}
{{- $refusals = append $refusals (printf (join "" (list
      "%s names %q, the Secret platform.internalCA mints for the CA ITSELF, which holds the CA's "
      "private key. Mounting it as a client-CA bundle would hand this pod the authority to sign "
      "new certificates, not just read one. Name a leaf's Secret instead: cert-manager writes the "
      "issuing CA's ca.crt into every Certificate's target Secret, so any key of "
      "platform.certificates.leaves carries the same bundle this one does."))
      .key .name) -}}
{{- end -}}
{{- end -}}

{{/*
THE OPPOSITE DIRECTION (ADR-0885): these three keys are the bundle a CLIENT
verifies the broker or the cache against, not a server verifying a caller,
so they are gathered separately from `$clientCaSecrets` rather than folded
into it — the two clauses share the invariant, not the direction, and
`$clientCaSecrets`'s own entries and message stay exactly as they were.
Gathered here, beside `$clientCaSecrets`, rather than inside the
`$certsCreate` guard below, for the same reason `platform.internalCA.name`'s
OWN check above sits outside it: the danger is `platform.internalCA.create`
minting that Secret at all, independent of whether this chart also issues
the leaves under `certificates.create`.

EACH ENTRY ALSO CARRIES `runs`, UNLIKE `$clientCaSecrets`'s six — the six
gRPC/-db servers are always module charts THIS parent deploys, but NATS and
valkey are not: `platform.nats.create`/`platform.valkey.create` (defaulted
`true` by THIS chart's own `values.yaml`, `false` by `platform`'s) toggle
whether `platform` runs the broker or the cache at all. An adopter who sets
either `false` brings their OWN broker or cache, with its OWN serving
certificate from a DIFFERENT CA — `gateway.nats.tls.caSecret` then correctly
names a Secret this chart's leaves never heard of, and the not-a-leaf check
below must stay silent on it (measured: `platform.nats.create: false` plus a
real external CA name there otherwise refused as a typo). The internal-CA
loop right below needs no such gate: `platform.internalCA.name`'s Secret is
dangerous whoever runs the broker.
*/}}
{{/*
`kindIs "bool"` GUARDS BOTH READS BEFORE ANY COMPARISON (the same convention
PART 3 below states for `clientAuth`): `platform.nats.create`/`valkey.create`
are not schema-typed, so a quoted "yes" reaching a bare `eq ... true` would
panic the WHOLE render with a raw Go type-mismatch error — aborting before
`platform`'s own named refusal for that malformed value is ever reached,
exactly the outcome `test_tag_wall.py`'s `THE_REGISTER_KEY_SHAPES` table
exists to catch (measured: it did, on the first version of this line).
*/}}
{{- $natsCreateRaw := default false (default dict $platformValues.nats).create -}}
{{- $natsRuns := and (kindIs "bool" $natsCreateRaw) $natsCreateRaw -}}
{{- $valkeyCreateRaw := default false (default dict $platformValues.valkey).create -}}
{{- $valkeyRuns := and (kindIs "bool" $valkeyCreateRaw) $valkeyCreateRaw -}}
{{- $upstreamCaSecrets := list -}}
{{- $gatewayNatsCa := default "" (default dict (default dict (default dict (default dict .Subcharts.gateway).Values).nats).tls).caSecret -}}
{{- if $gatewayNatsCa -}}
{{- $upstreamCaSecrets = append $upstreamCaSecrets (dict "key" "gateway.nats.tls.caSecret" "name" $gatewayNatsCa "verifies" "the broker" "runs" $natsRuns) -}}
{{- end -}}
{{- $gatewayValkeyCa := default "" (default dict (default dict (default dict (default dict .Subcharts.gateway).Values).valkey).tls).caSecret -}}
{{- if $gatewayValkeyCa -}}
{{- $upstreamCaSecrets = append $upstreamCaSecrets (dict "key" "gateway.valkey.tls.caSecret" "name" $gatewayValkeyCa "verifies" "the cache" "runs" $valkeyRuns) -}}
{{- end -}}
{{- $iamNatsCa := default "" (default dict (default dict (default dict (default dict .Subcharts.iam).Values).nats).tls).caSecret -}}
{{- if $iamNatsCa -}}
{{- $upstreamCaSecrets = append $upstreamCaSecrets (dict "key" "iam.nats.tls.caSecret" "name" $iamNatsCa "verifies" "the broker" "runs" $natsRuns) -}}
{{- end -}}
{{/*
audit P7: `audit` is the broker's third client (audit AU6, ADR-1697). Its chart
ships no `nats.tls.caSecret` default; when an adopter names one, it is the
bundle `audit` verifies the broker against, read the same way.
*/}}
{{- $auditNatsCa := default "" (default dict (default dict (default dict (default dict .Subcharts.audit).Values).nats).tls).caSecret -}}
{{- if $auditNatsCa -}}
{{- $upstreamCaSecrets = append $upstreamCaSecrets (dict "key" "audit.nats.tls.caSecret" "name" $auditNatsCa "verifies" "the broker" "runs" $natsRuns) -}}
{{- end -}}
{{- range $upstreamCaSecrets -}}
{{- if eq .name $internalCaName -}}
{{- $refusals = append $refusals (printf (join "" (list
      "%s names %q, the Secret platform.internalCA mints for the CA ITSELF, which holds the CA's "
      "private key. Mounting it as the bundle that verifies %s would hand this pod the authority "
      "to sign new certificates, not just read one. Name a leaf's Secret instead: cert-manager "
      "writes the issuing CA's ca.crt into every Certificate's target Secret, so any key of "
      "platform.certificates.leaves carries the same bundle this one does."))
      .key .name .verifies) -}}
{{- end -}}
{{- end -}}

{{/*
`platform.certificates.create` IS READ RAW BEFORE THE COMPARISON, THE SAME
`kindIs "bool"` DISCIPLINE PART 3 USES. `default false` is nil-safe and never
type-safe: it substitutes on an EMPTY value, so a present non-bool such as a
quoted `"yes"` reaches a bare `eq ... true` unchanged and aborts the WHOLE
render on a Go type-mismatch — `error calling eq: incompatible types for
comparison: string and bool` — before the `$creating` range above, which
already names this exact shape for every `platform.<name>.create` including
this one, is ever reached. Typing the raw value first turns the malformed
shape into `false` here, so execution reaches the bottom `fail` carrying that
range's OWN refusal instead of panicking on this line.
*/}}
{{- $certsCreateRaw := default false (default dict $platformValues.certificates).create -}}
{{- $certsCreate := and (kindIs "bool" $certsCreateRaw) $certsCreateRaw -}}
{{- if $certsCreate -}}
{{- $leaves := default dict (default dict $platformValues.certificates).leaves -}}
{{- $clientSecrets := list -}}
{{- $gatewayCallerSecret := default "" (default dict (default dict (default dict .Subcharts.gateway).Values).clientCertificate).secret -}}
{{- if $gatewayCallerSecret -}}
{{- $clientSecrets = append $clientSecrets (dict "key" "gateway.clientCertificate.secret" "name" $gatewayCallerSecret "runs" true "expect" "gateway-caller" "gate" "iam (GATEWAY_CALLER), project (GATEWAY_CALLER, LIST_CALLER), memory (GATEWAY_CALLER on SubmitMemory) and audit (CALLER) each admit only that name and refuse every other leaf PERMISSION_DENIED") -}}
{{- end -}}
{{- $iamCallerSecret := default "" (default dict (default dict (default dict (default dict .Subcharts.iam).Values).iamDb).tls).clientCertSecret -}}
{{- if $iamCallerSecret -}}
{{- $clientSecrets = append $clientSecrets (dict "key" "iam.iamDb.tls.clientCertSecret" "name" $iamCallerSecret "runs" true "expect" "iam-caller" "gate" "iam-db's caller gate (IAM_CALLER) admits only that name and refuses every other leaf PERMISSION_DENIED") -}}
{{- end -}}
{{/*
`iam.nats.tls.clientCertSecret` CARRIES `"runs" $natsRuns`, UNLIKE THE OTHER
FOUR KEYS IN THIS LIST, mirroring PART 1b's `$upstreamCaSecrets` (ADR-0885,
measured 2026-10-11). The other four name a client certificate for a server
this parent ALWAYS deploys as a module chart; this one names the client
identity for the BROKER, which `platform.nats.create` may turn off for a
bring-your-own broker. An adopter in that shape mints their own leaf under a
name this chart never issues, which is correctly NOT a key of
`platform.certificates.leaves` — checking it anyway refused a correct
configuration, the same false positive `.runs` already closes below for
`$upstreamCaSecrets`.
*/}}
{{- $iamNatsCallerSecret := default "" (default dict (default dict (default dict (default dict .Subcharts.iam).Values).nats).tls).clientCertSecret -}}
{{- if $iamNatsCallerSecret -}}
{{- $clientSecrets = append $clientSecrets (dict "key" "iam.nats.tls.clientCertSecret" "name" $iamNatsCallerSecret "runs" $natsRuns) -}}
{{- end -}}
{{- $taskCallerSecret := default "" (default dict (default dict (default dict (default dict .Subcharts.task).Values).taskDb).tls).clientCertSecret -}}
{{- if $taskCallerSecret -}}
{{- $clientSecrets = append $clientSecrets (dict "key" "task.taskDb.tls.clientCertSecret" "name" $taskCallerSecret "runs" true "expect" "task-caller" "gate" "") -}}
{{- end -}}
{{- $projectCallerSecret := default "" (default dict (default dict (default dict (default dict .Subcharts.project).Values).projectDb).tls).clientCertSecret -}}
{{- if $projectCallerSecret -}}
{{- $clientSecrets = append $clientSecrets (dict "key" "project.projectDb.tls.clientCertSecret" "name" $projectCallerSecret "runs" true "expect" "project-caller" "gate" "project-db's caller gate (SYNC_CALLER, REGISTER_CALLER) admits only that name and refuses every other leaf PERMISSION_DENIED") -}}
{{- end -}}
{{- $tagCallerSecret := default "" (default dict (default dict (default dict (default dict .Subcharts.tag).Values).tagDb).tls).clientCertSecret -}}
{{- if $tagCallerSecret -}}
{{- $clientSecrets = append $clientSecrets (dict "key" "tag.tagDb.tls.clientCertSecret" "name" $tagCallerSecret "runs" true "expect" "tag-caller" "gate" "") -}}
{{- end -}}
{{/*
`tag.valkey.tls.clientCertSecret` (tag 0.1.6 schema; no default, so only the
schema declares it): the leaf `tag` presents to Valkey. `"runs" $valkeyRuns`,
as `iam.nats` carries `$natsRuns`: a bring-your-own cache mints its own leaf
under a name this chart never issues. Valkey's `--tls-auth-clients` verifies
only the CA, so `tag-caller` is the identity rule, not a runtime gate.
*/}}
{{- $tagValkeyCallerSecret := default "" (default dict (default dict (default dict (default dict .Subcharts.tag).Values).valkey).tls).clientCertSecret -}}
{{- if $tagValkeyCallerSecret -}}
{{- $clientSecrets = append $clientSecrets (dict "key" "tag.valkey.tls.clientCertSecret" "name" $tagValkeyCallerSecret "runs" $valkeyRuns "expect" "tag-caller" "gate" "") -}}
{{- end -}}
{{/*
MEMORY P8 ADDS `memory.memoryDb.tls.clientCertSecret` and
`memory.tag.tls.clientCertSecret`, the leaf `memory` presents on its two dials
(`memory-client-tls`, CN `memory-caller`), read the same way at the pinned
`memory` 0.1.1.
*/}}
{{- $memoryDbCallerSecret := default "" (default dict (default dict (default dict (default dict .Subcharts.memory).Values).memoryDb).tls).clientCertSecret -}}
{{- if $memoryDbCallerSecret -}}
{{- $clientSecrets = append $clientSecrets (dict "key" "memory.memoryDb.tls.clientCertSecret" "name" $memoryDbCallerSecret "runs" true "expect" "memory-caller" "gate" "memory-db's caller gate (MEMORY_CALLER) admits only that name on its cross-owner verbs and refuses every other leaf PERMISSION_DENIED") -}}
{{- end -}}
{{- $memoryTagCallerSecret := default "" (default dict (default dict (default dict (default dict .Subcharts.memory).Values).tag).tls).clientCertSecret -}}
{{- if $memoryTagCallerSecret -}}
{{- $clientSecrets = append $clientSecrets (dict "key" "memory.tag.tls.clientCertSecret" "name" $memoryTagCallerSecret "runs" true "expect" "memory-caller" "gate" "") -}}
{{- end -}}
{{/*
memory 0.2.1's THIRD DIAL (review of chart#152): `memory.queue.tls.clientCertSecret`,
the leaf `memory` presents to `queue`. `queue` admits only `memory-caller` on
EnqueueWrite (`src/service/caller.rs` `MEMORY`), so the same leaf as memory's
other two dials. `"runs" true` like them: a name memory mounts is checked
whether or not the hop's `tls.enabled` is on.
*/}}
{{- $memoryQueueCallerSecret := default "" (default dict (default dict (default dict (default dict .Subcharts.memory).Values).queue).tls).clientCertSecret -}}
{{- if $memoryQueueCallerSecret -}}
{{- $clientSecrets = append $clientSecrets (dict "key" "memory.queue.tls.clientCertSecret" "name" $memoryQueueCallerSecret "runs" true "expect" "memory-caller" "gate" "queue's caller gate (MEMORY on EnqueueWrite) admits only that name and refuses every other leaf PERMISSION_DENIED") -}}
{{- end -}}
{{/*
memory M19's FOURTH dial (yaadgaar #1434): `memory.embed.tls.clientCertSecret`,
the leaf `memory` presents to `embed`. `embed` admits `memory-caller`, the same
leaf as memory's other dials. The parent gathers the key BEFORE the memory
release declares it (the tripwire, chart#152), so the read goes through
`default dict` and a memory without the key reads empty and adds nothing.
`"runs" true` like the other memory dials. `"gate" ""` like `memory.tag`: the
embed server's own caller gate is not asserted from here.
*/}}
{{- $memoryEmbedCallerSecret := default "" (default dict (default dict (default dict (default dict .Subcharts.memory).Values).embed).tls).clientCertSecret -}}
{{- if $memoryEmbedCallerSecret -}}
{{- $clientSecrets = append $clientSecrets (dict "key" "memory.embed.tls.clientCertSecret" "name" $memoryEmbedCallerSecret "runs" true "expect" "memory-caller" "gate" "") -}}
{{- end -}}
{{/*
P7 ADDS `agent-prompt.agentPromptDb.tls.clientCertSecret` and
`block.blockDb.tls.clientCertSecret`, the leaves `agent-prompt` and `block`
present to their `-db` modules (`agent-prompt-client-tls`, CN
`agent-prompt-caller`; `block-client-tls`, CN `block-caller`; `platform` 0.3.1),
read the same way at the pinned `agent-prompt` 0.1.2 and `block` 0.1.2.
*/}}
{{- $agentPromptDbCallerSecret := default "" (default dict (default dict (default dict (default dict (index .Subcharts "agent-prompt")).Values).agentPromptDb).tls).clientCertSecret -}}
{{- if $agentPromptDbCallerSecret -}}
{{- $clientSecrets = append $clientSecrets (dict "key" "agent-prompt.agentPromptDb.tls.clientCertSecret" "name" $agentPromptDbCallerSecret "runs" true "expect" "agent-prompt-caller" "gate" "") -}}
{{- end -}}
{{- $blockDbCallerSecret := default "" (default dict (default dict (default dict (default dict (index .Subcharts "block")).Values).blockDb).tls).clientCertSecret -}}
{{- if $blockDbCallerSecret -}}
{{- $clientSecrets = append $clientSecrets (dict "key" "block.blockDb.tls.clientCertSecret" "name" $blockDbCallerSecret "runs" true "expect" "block-caller" "gate" "") -}}
{{- end -}}
{{/*
audit P7 ADDS `audit.auditDb.tls.clientCertSecret`, the leaf `audit` presents
to `audit-db` (`audit-client-tls`, CN `audit-caller`; `platform` 0.3.2), read at
the pinned `audit` 0.1.1. `audit` presents the SAME leaf to the broker (as
gateway presents one leaf on every hop), so it has no separate NATS key.
`"runs" true`: `audit-db` is a module this parent always deploys.
*/}}
{{- $auditDbCallerSecret := default "" (default dict (default dict (default dict (default dict .Subcharts.audit).Values).auditDb).tls).clientCertSecret -}}
{{- if $auditDbCallerSecret -}}
{{- $clientSecrets = append $clientSecrets (dict "key" "audit.auditDb.tls.clientCertSecret" "name" $auditDbCallerSecret "runs" true "expect" "audit-caller" "gate" "audit-db's caller gate (CALLER) admits only that name and refuses every other leaf PERMISSION_DENIED") -}}
{{- end -}}
{{/*
background P13 ADDS `heat.memory.tls.clientCertSecret` and
`heat.heatDb.tls.clientCertSecret`, the ONE leaf `heat` presents on both its
dials (`heat-client-tls`, CN `heat-caller`; `platform` 0.3.4), read at the
pinned `heat` 0.1.11, whose chart defaults both keys to that Secret. Both
servers gate on that name: memory admits only `heat-caller` on `AdjustHeat` and
`ListHeatTargets` (memory 0.2.1 `src/service/caller.rs` `HEAT_CALLER`,
ADR-1834), and heat-db admits only `heat-caller` on every verb (heat-db 0.1.4
`src/service.rs` `HEAT_CALLER`). `"runs" true`, as for every gRPC caller above:
`memory` and `heat-db` are modules this parent always deploys, and a name heat
would mount is checked whether or not the hop's `tls.enabled` is on.
*/}}
{{- $heatMemoryCallerSecret := default "" (default dict (default dict (default dict (default dict .Subcharts.heat).Values).memory).tls).clientCertSecret -}}
{{- if $heatMemoryCallerSecret -}}
{{- $clientSecrets = append $clientSecrets (dict "key" "heat.memory.tls.clientCertSecret" "name" $heatMemoryCallerSecret "runs" true "expect" "heat-caller" "gate" "memory's caller gate (HEAT_CALLER on AdjustHeat and ListHeatTargets) admits only that name and refuses every other leaf PERMISSION_DENIED") -}}
{{- end -}}
{{- $heatDbCallerSecret := default "" (default dict (default dict (default dict (default dict .Subcharts.heat).Values).heatDb).tls).clientCertSecret -}}
{{- if $heatDbCallerSecret -}}
{{- $clientSecrets = append $clientSecrets (dict "key" "heat.heatDb.tls.clientCertSecret" "name" $heatDbCallerSecret "runs" true "expect" "heat-caller" "gate" "heat-db's caller gate (HEAT_CALLER) admits only that name and refuses every other leaf PERMISSION_DENIED") -}}
{{- end -}}
{{/*
queue P7 (yaadgaar #855) ADDS `queue.queueDb.tls.clientCertSecret` and
`write.queue.tls.clientCertSecret`, read at the pinned queue 0.1.13 and write
0.2.7, whose charts default both to "". queue-db 0.2.0 admits only
`queue-caller` (`src/service.rs` `CALLER`). `write` presents its ONE leaf to
`queue` and to its sinks (QU6): queue 0.1.13 admits only `write-caller` on
ClaimWrites and SettleWrites (`src/service/caller.rs` `WRITE`), and memory
admits only `write-caller` on ApplyQueuedWrite (QU7). All three servers are
modules this parent always deploys.
*/}}
{{- $queueDbCallerSecret := default "" (default dict (default dict (default dict (default dict .Subcharts.queue).Values).queueDb).tls).clientCertSecret -}}
{{- if $queueDbCallerSecret -}}
{{- $clientSecrets = append $clientSecrets (dict "key" "queue.queueDb.tls.clientCertSecret" "name" $queueDbCallerSecret "runs" true "expect" "queue-caller" "gate" "queue-db's caller gate (CALLER) admits only that name and refuses every other leaf PERMISSION_DENIED") -}}
{{- end -}}
{{- $writeCallerSecret := default "" (default dict (default dict (default dict (default dict .Subcharts.write).Values).queue).tls).clientCertSecret -}}
{{- if $writeCallerSecret -}}
{{- $clientSecrets = append $clientSecrets (dict "key" "write.queue.tls.clientCertSecret" "name" $writeCallerSecret "runs" true "expect" "write-caller" "gate" "queue's caller gate (WRITE on ClaimWrites and SettleWrites) and memory's (ApplyQueuedWrite) admit only that name and refuse every other leaf PERMISSION_DENIED") -}}
{{- end -}}
{{/*
recall (yaadgaar #1565) ADDS ITS FIVE CLIENT-LEAF KEYS, read at the pinned recall
0.3.6, whose chart defaults every one to "": `providers.<name>` (one per
provider; `memory` is the chart's and this parent's one provider), `tag`,
`rank` and `embed`. recall presents ONE leaf, `recall-client-tls` (CN
`recall-caller`, `platform` 0.4.13), on each of them. `"gate" ""`: memory and
tag verify only the estate CA for recall's calls at their pins (memory#67),
and no `rank` or `embed` is deployed yet (#1409). `"runs" true` like every
dial: a name recall mounts is checked whether or not the hop's `tls.enabled`
is on.

`providers.*` IS A MAP THE ADOPTER NAMES, so a provider other than `memory`
is gathered by a range under the key `recall.providers.*.tls.clientCertSecret`,
with `provider` set; the refusals below print the key with `*` replaced by the
provider's name. `memory` keeps its own literal key.
*/}}
{{- $recallValues := default dict (default dict .Subcharts.recall).Values -}}
{{- $recallProviders := default dict $recallValues.providers -}}
{{- $recallMemorySecret := default "" (default dict (default dict (default dict $recallProviders.memory).tls)).clientCertSecret -}}
{{- if $recallMemorySecret -}}
{{- $clientSecrets = append $clientSecrets (dict "key" "recall.providers.memory.tls.clientCertSecret" "name" $recallMemorySecret "runs" true "expect" "recall-caller" "gate" "") -}}
{{- end -}}
{{- range $provider, $block := $recallProviders -}}
{{- if and (ne $provider "memory") (kindIs "map" $block) -}}
{{- $recallProviderSecret := default "" (default dict (default dict $block.tls)).clientCertSecret -}}
{{- if $recallProviderSecret -}}
{{- $clientSecrets = append $clientSecrets (dict "key" "recall.providers.*.tls.clientCertSecret" "provider" $provider "name" $recallProviderSecret "runs" true "expect" "recall-caller" "gate" "") -}}
{{- end -}}
{{- end -}}
{{- end -}}
{{- $recallTagSecret := default "" (default dict (default dict $recallValues.tag).tls).clientCertSecret -}}
{{- if $recallTagSecret -}}
{{- $clientSecrets = append $clientSecrets (dict "key" "recall.tag.tls.clientCertSecret" "name" $recallTagSecret "runs" true "expect" "recall-caller" "gate" "") -}}
{{- end -}}
{{- $recallRankSecret := default "" (default dict (default dict $recallValues.rank).tls).clientCertSecret -}}
{{- if $recallRankSecret -}}
{{- $clientSecrets = append $clientSecrets (dict "key" "recall.rank.tls.clientCertSecret" "name" $recallRankSecret "runs" true "expect" "recall-caller" "gate" "") -}}
{{- end -}}
{{- $recallEmbedSecret := default "" (default dict (default dict $recallValues.embed).tls).clientCertSecret -}}
{{- if $recallEmbedSecret -}}
{{- $clientSecrets = append $clientSecrets (dict "key" "recall.embed.tls.clientCertSecret" "name" $recallEmbedSecret "runs" true "expect" "recall-caller" "gate" "") -}}
{{- end -}}
{{/*
HEAT'S OWN OPT-IN CERTIFICATE IS REFUSED WHILE THE PLATFORM ISSUES LEAVES (review
of chart#161, F1). `heat.clientCertificate.create: true` makes heat 0.1.11
render a cert-manager Certificate for `heat-caller` whose target Secret is
`heat.clientCertificate.secretName`, a name heat writes and never mounts. Under
this parent that Secret can only be dead or a collision:
  - dead, when it is a name of its own (the default `heat-caller-tls`): the two
    keys heat mounts, `heat.memory.tls.clientCertSecret` and
    `heat.heatDb.tls.clientCertSecret`, must name a key of
    `platform.certificates.leaves` (PART 1 above), so nothing can point at it;
  - a collision, when it names a Secret the platform already writes: a leaf
    (`gateway-client-tls` would make the internet-facing gateway present
    `heat-caller`; `heat-client-tls` would give that leaf two writers), or the
    internal CA's own Secret (every leaf would break). The chart renders all of
    these at exit 0.
The platform already mints heat's leaf, `heat-client-tls`. So the parent refuses
the toggle outright whenever `platform.certificates.leaves` is non-empty, before
any name is compared. It is read raw: only a boolean `true` counts.
*/}}
{{- $heatOwnCertificateRaw := (default dict (default dict (default dict .Subcharts.heat).Values).clientCertificate).create -}}
{{- if and (kindIs "bool" $heatOwnCertificateRaw) $heatOwnCertificateRaw (gt (len $leaves) 0) -}}
{{- $heatOwnSecret := default "" (default dict (default dict (default dict .Subcharts.heat).Values).clientCertificate).secretName -}}
{{- $refusals = append $refusals (printf (join "" (list
      "heat.clientCertificate.create is true while platform.certificates.leaves issues the estate's leaves. "
      "The platform already mints heat's leaf, heat-client-tls (common name heat-caller), and heat mounts "
      "only the Secrets heat.memory.tls.clientCertSecret and heat.heatDb.tls.clientCertSecret name, which "
      "must be keys of platform.certificates.leaves. So heat's own Certificate, writing the Secret %q, "
      "would either collide with a Secret the platform writes (a leaf or the internal CA) or be a Secret "
      "nothing mounts. Set heat.clientCertificate.create false."))
      $heatOwnSecret) -}}
{{- end -}}
{{/*
THE SEEDER'S CLIENT LEAF (plans/the-d35-seeder.md stage 6): the Secret its Job
presents to `project`, defaulted by this parent's `values.yaml` to
`seeder-client-tls`, which `platform` 0.2.6 issues. `"runs" true` like the gRPC
callers above: `project` is a module this parent always deploys. `seeder.registry`
is required from `seeder` 0.2.0, so the Job always renders on an install that
passes the seeder's schema. This check stays: it is not tied to the registry and
it names a typo in the Secret key in this parent's own words.
*/}}
{{- $seederCallerSecret := default "" (default dict (default dict (default dict (default dict .Subcharts.seeder).Values).project).tls).clientCertSecret -}}
{{- if $seederCallerSecret -}}
{{- $clientSecrets = append $clientSecrets (dict "key" "seeder.project.tls.clientCertSecret" "name" $seederCallerSecret "runs" true "expect" "seeder-caller" "gate" "project (SYNC_CALLER on SyncProjects) and iam (SEEDER_CALLER on SyncTeams) each admit only that name and refuse every other leaf PERMISSION_DENIED") -}}
{{- end -}}
{{- range $clientSecrets -}}
{{/* recall's `providers.*` entries (above) carry `provider`: the message names it. */}}
{{- $key := .key -}}
{{- if .provider -}}{{- $key = replace "*" .provider .key -}}{{- end -}}
{{- if and .runs (not (hasKey $leaves .name)) -}}
{{- $refusals = append $refusals (printf (join "" (list
      "%s names the Secret %q as the client certificate it presents, and %q is not a key of "
      "platform.certificates.leaves. The parent issues every client leaf this estate mounts under "
      "platform.certificates.leaves (ledger 925), so a name that is not one of its keys is a Secret "
      "cert-manager never creates: the pod mounting it sticks in ContainerCreating. Check the name "
      "against platform.certificates.leaves for a typo in %s."))
      $key .name .name $key) -}}
{{- end -}}
{{/*
yaadgaar #1304: A NAMED LEAF MUST CARRY THE COMMON NAME ITS SERVER ADMITS. The
check above proves the Secret exists; it does not prove it is THIS caller's.
Every leaf verifies against the one internal CA, so another module's leaf
handshakes, and a server with a caller gate then refuses every call
PERMISSION_DENIED at runtime (measured: `audit.auditDb.tls.clientCertSecret:
iam-client-tls` rendered exit 0, and `audit-db` v0.1.3 admits only
`audit-caller`).

THE CN IS READ FROM THE LEAF MAP, NOT DERIVED FROM THE SECRET NAME. `platform`'s
`certificates.yaml` writes `commonName: $leaf.commonName` verbatim, so
`platform.certificates.leaves.<name>.commonName` IS the name cert-manager mints,
an adopter's override included. No `<caller>-client-tls` naming convention is
assumed.

`.expect` IS THE PARENT'S TABLE, set at each gather site above, each value read
from the server's own constant at the pin (`.gate` names it). Nine keys have a
runtime gate: gateway's leaf (iam, project, memory, audit), iam-db, project-db,
memory-db, queue (from memory), audit-db, heat's two (memory, heat-db), and the
seeder's (project, iam). Six
have none at their pins — task-db, tag-db, tag (from memory), agent-prompt-db,
block-db and Valkey (from tag) verify only the CA — and carry `.expect` anyway,
as an identity rule: `platform`
documents the `-caller` CN as the caller's identity, so a leaf naming another
module is a mistake the day such a gate lands, and its message says no gate
refuses it today. `iam.nats.tls.clientCertSecret` carries no `.expect`: the broker
authorizes by user and password, not by CN.
`test_every_client_leaf_key_a_pinned_subchart_declares_is_gathered` reddens on a
pinned subchart's client-leaf key that is neither gathered here nor exempt.

SKIPPED WHEN THE NAME IS NOT A LEAF (the refusal above already names it, once),
and when the leaf's `commonName` is not a string (`platform`'s own render check
names that shape; reading it here would panic on the comparison instead).
*/}}
{{- if and .runs .expect (hasKey $leaves .name) -}}
{{- $leaf := index $leaves .name -}}
{{- $carried := "" -}}
{{- if kindIs "map" $leaf -}}{{- $carried = index $leaf "commonName" -}}{{- end -}}
{{- if and (kindIs "string" $carried) (ne $carried .expect) -}}
{{- $why := .gate -}}
{{- if not $why -}}
{{- $why = printf "no server gate refuses it at this pin (the server verifies only the CA), but the leaf's common name is the caller's identity, and %s names a leaf that is not %q's" $key .expect -}}
{{- end -}}
{{- $refusals = append $refusals (printf (join "" (list
      "%s names the Secret %q, and that leaf carries the common name %q in "
      "platform.certificates.leaves, not %q: %s. Name the key of platform.certificates.leaves "
      "whose commonName is %q."))
      $key .name $carried .expect $why .expect) -}}
{{- end -}}
{{- end -}}
{{- end -}}

{{/*
THE GENERIC not-a-leaf CHECK FOR `clientCaSecret`, NOW REUSING `$clientCaSecrets`
GATHERED ABOVE. Every entry already matched against `$internalCaName`; an
entry that WAS that name already carries its own refusal and is skipped here
(`ne .name $internalCaName`) so a values file naming it gets one sentence,
not two.
*/}}
{{- range $clientCaSecrets -}}
{{- if and (ne .name $internalCaName) (not (hasKey $leaves .name)) -}}
{{- $refusals = append $refusals (printf (join "" (list
      "%s names the Secret %q as the bundle it verifies a caller against, and %q is not a key of "
      "platform.certificates.leaves. Every leaf's Secret carries the issuing CA's ca.crt, so any "
      "leaf name renders a usable bundle; a name that is not one of platform.certificates.leaves's "
      "keys is a Secret cert-manager never creates. Check the name against "
      "platform.certificates.leaves for a typo in %s."))
      .key .name .name .key) -}}
{{- end -}}
{{- end -}}

{{/*
THE SAME not-a-leaf CHECK FOR `$upstreamCaSecrets`, GATHERED ABOVE beside
`$clientCaSecrets`. Every entry already matched against `$internalCaName`;
an entry that WAS that name already carries its own refusal and is skipped
here (`ne .name $internalCaName`), the same convention as the loop above for
`$clientCaSecrets`. `.runs` IS THE DIFFERENCE FROM THAT LOOP: an entry whose
broker or cache `platform` does not run (`platform.nats.create`/`valkey.create`
false, bring-your-own) is skipped here too — its CA name is correctly NOT
one of this chart's leaves, and checking it anyway would refuse a correct
bring-your-own configuration, exactly what this suite's own convention (see
`test_the_parent_refuses_a_renamed_iam_keys_secret`) says is worse than no
check at all.
*/}}
{{- range $upstreamCaSecrets -}}
{{- if and .runs (ne .name $internalCaName) (not (hasKey $leaves .name)) -}}
{{- $refusals = append $refusals (printf (join "" (list
      "%s names the Secret %q as the bundle it verifies %s against, and %q is not a key of "
      "platform.certificates.leaves. Every leaf's Secret carries the issuing CA's ca.crt, so any "
      "leaf name renders a usable bundle; a name that is not one of platform.certificates.leaves's "
      "keys is a Secret cert-manager never creates. Check the name against "
      "platform.certificates.leaves for a typo in %s."))
      .key .name .verifies .name .key) -}}
{{- end -}}
{{- end -}}
{{- end -}}
{{- end -}}

{{/*
B-U6, PART 2 (ledger 925/770, M-reaudit-B RS-5, M-reaudit3-B): A SERVER MAY NOT
ENFORCE A HANDSHAKE ITS ONLY CALLER NEVER PRESENTS.

EACH OF THE SIX gRPC SERVERS HAS EXACTLY ONE CALLER IN THIS ESTATE, VERIFIED
AGAINST EACH CHART'S OWN DIAL CONFIG: `gateway` 0.10.2 dials `iam`, `task` and
`project` (one `clientCertificate` shared across all three, gated per-dial by
that dial's own `tls.enabled`); `iam` 0.10.0 dials `iam-db`; `task` 0.7.0 dials
`task-db`; `project` 0.3.0 dials `project-db`. A server whose `tls.clientAuth`
is `optional` or `required` while its one caller is not wired to present
anything is an install that looks protected and is not: the server VERIFIES a
certificate its caller never sends, which either refuses every call
(`required`) or quietly accepts none (`optional`).

"PRESENTS NOTHING" IS TWO INDEPENDENT WAYS TO FAIL, so both are checked. The
dial's own `tls.enabled` false means the hop runs in cleartext, so no
certificate of any kind crosses it. The dial's own `tls.enabled` true with its
client-certificate Secret left empty means the hop is encrypted but the
client leg presents no identity — the Secret that would carry it was never
named.

`kindIs "string"` GUARDS EVERY `clientAuth` READ BEFORE ANY COMPARISON
(B-U5E convention item 1): the server's own schema deliberately never types
this key (ruling R1, ADR-0847 — an `enum`/`type` would pre-empt the render
check's own named refusal for a bare, unquoted `off`), so a bare
`off`/`optional`/`required` read unquoted is a bool here and `has`/`eq`
against a bool rather than a string would abort the whole render on an
incompatible-types panic instead of reaching that server's own named
refusal first.

EACH SERVER'S OWN `clientAuth` RENDER CHECK USED TO REFUSE `optional` AND
`required` UNCONDITIONALLY, until its own B-U5 contract lifted that refusal
(B-U5E convention) — all six landed during this unit's own work (iam#95,
iam-db#86, task#74, task-db#87, project#30, project-db#56), and the parent's
pin was bumped to match before this file's test suite was finished. So
`test_parent_chart.py` exercises each of these six clauses against the real,
unmodified pin: `--set iam.tls.clientAuth=required` now reaches THIS
template, not `iam`'s own `templates/render-checks.yaml`, measured
2026-10-08. Each server's own contract ALSO now requires `tls.clientCaSecret`
whenever `clientAuth` is `optional`/`required` — a check of its OWN, about
which authority it verifies a caller against, not about whether a caller
presents one — so a red case for this clause names a real leaf there too, or
the server's own refusal fires first and names nothing this clause is about.
*/}}
{{- $iamTls := default dict (default dict (default dict .Subcharts.iam).Values).tls -}}
{{/*
ADR-0974: `iam` AND `iam-db` DO NOT VALIDATE `tls.clientAuth` WITH THEIR OWN
`tls.enabled` FALSE (a cleartext listener sees no caller name and refuses every
call, ADR-0972), so this clause is skipped there too. It is what lets the D80
all-off render, which flips every `enabled` key, render these two servers.
*/}}
{{- if and $iamTls.enabled (kindIs "string" $iamTls.clientAuth) (has $iamTls.clientAuth (list "optional" "required")) -}}
{{- $callerEnabled := default false (default dict (default dict (default dict (default dict .Subcharts.gateway).Values).iam).tls).enabled -}}
{{- $callerSecret := default "" (default dict (default dict (default dict .Subcharts.gateway).Values).clientCertificate).secret -}}
{{- if or (not $callerEnabled) (not $callerSecret) -}}
{{- $refusals = append $refusals (printf (join "" (list
      "iam.tls.clientAuth is %q, which verifies a client certificate on every call, and gateway — "
      "iam's only caller in this estate — presents none: gateway.iam.tls.enabled is %t and "
      "gateway.clientCertificate.secret is %q. Set gateway.iam.tls.enabled true and name "
      "gateway.clientCertificate.secret, so that gateway presents a client certificate to iam. "
      "iam.tls.clientAuth \"off\" is no way out: iam refuses it (ADR-0972)."))
      $iamTls.clientAuth $callerEnabled $callerSecret) -}}
{{- end -}}
{{- end -}}

{{- $taskTls := default dict (default dict (default dict .Subcharts.task).Values).tls -}}
{{/*
yaadgaar #1497 step 2 (ADR-1918 option B, ADR-0974 parity): `task`, `project`
and `tag` gate this clause on their own `tls.enabled` too. From task 0.8.70,
project 0.6.20 and tag 0.2.4 each module ignores `tls.clientAuth` with its own
TLS off and renders the constant "off", so no caller certificate is verified
and there is nothing to present. D80's all-off render flips every `enabled`,
the callers' dials included, over `chart/ci/values.yaml`'s `"required"`.
*/}}
{{- if and $taskTls.enabled (kindIs "string" $taskTls.clientAuth) (has $taskTls.clientAuth (list "optional" "required")) -}}
{{- $callerEnabled := default false (default dict (default dict (default dict (default dict .Subcharts.gateway).Values).task).tls).enabled -}}
{{- $callerSecret := default "" (default dict (default dict (default dict .Subcharts.gateway).Values).clientCertificate).secret -}}
{{- if or (not $callerEnabled) (not $callerSecret) -}}
{{- $refusals = append $refusals (printf (join "" (list
      "task.tls.clientAuth is %q, which verifies a client certificate on every call, and gateway — "
      "task's only caller in this estate — presents none: gateway.task.tls.enabled is %t and "
      "gateway.clientCertificate.secret is %q. Set gateway.task.tls.enabled true and name "
      "gateway.clientCertificate.secret, or set task.tls.clientAuth to \"off\" with "
      "task.networkPolicy.enabled true (yaadgaar 1497)."))
      $taskTls.clientAuth $callerEnabled $callerSecret) -}}
{{- end -}}
{{- end -}}

{{- $projectTls := default dict (default dict (default dict .Subcharts.project).Values).tls -}}
{{- if and $projectTls.enabled (kindIs "string" $projectTls.clientAuth) (has $projectTls.clientAuth (list "optional" "required")) -}}
{{- $callerEnabled := default false (default dict (default dict (default dict (default dict .Subcharts.gateway).Values).project).tls).enabled -}}
{{- $callerSecret := default "" (default dict (default dict (default dict .Subcharts.gateway).Values).clientCertificate).secret -}}
{{- if or (not $callerEnabled) (not $callerSecret) -}}
{{- $refusals = append $refusals (printf (join "" (list
      "project.tls.clientAuth is %q, which verifies a client certificate on every call, and "
      "gateway — project's only caller in this estate — presents none: gateway.project.tls.enabled "
      "is %t and gateway.clientCertificate.secret is %q. Set gateway.project.tls.enabled true and "
      "name gateway.clientCertificate.secret, or set project.tls.clientAuth to \"off\" with "
      "project.networkPolicy.enabled true and its callers in project.networkPolicy.clients "
      "(yaadgaar 1497)."))
      $projectTls.clientAuth $callerEnabled $callerSecret) -}}
{{- end -}}
{{- end -}}

{{- $iamDbTls := default dict (default dict (default dict (index .Subcharts "iam-db")).Values).tls -}}
{{- if and $iamDbTls.enabled (kindIs "string" $iamDbTls.clientAuth) (has $iamDbTls.clientAuth (list "optional" "required")) -}}
{{- $callerEnabled := default false (default dict (default dict (default dict (default dict .Subcharts.iam).Values).iamDb).tls).enabled -}}
{{- $callerSecret := default "" (default dict (default dict (default dict (default dict .Subcharts.iam).Values).iamDb).tls).clientCertSecret -}}
{{- if or (not $callerEnabled) (not $callerSecret) -}}
{{- $refusals = append $refusals (printf (join "" (list
      "iam-db.tls.clientAuth is %q, which verifies a client certificate on every call, and iam — "
      "iam-db's only caller in this estate — presents none: iam.iamDb.tls.enabled is %t and "
      "iam.iamDb.tls.clientCertSecret is %q. Set iam.iamDb.tls.enabled true and name "
      "iam.iamDb.tls.clientCertSecret, so that iam presents a client certificate to iam-db. "
      "iam-db.tls.clientAuth \"off\" is no way out: iam-db refuses it (ADR-0972)."))
      $iamDbTls.clientAuth $callerEnabled $callerSecret) -}}
{{- end -}}
{{- end -}}

{{- $taskDbTls := default dict (default dict (default dict (index .Subcharts "task-db")).Values).tls -}}
{{- if and (kindIs "string" $taskDbTls.clientAuth) (has $taskDbTls.clientAuth (list "optional" "required")) -}}
{{- $callerEnabled := default false (default dict (default dict (default dict (default dict .Subcharts.task).Values).taskDb).tls).enabled -}}
{{- $callerSecret := default "" (default dict (default dict (default dict (default dict .Subcharts.task).Values).taskDb).tls).clientCertSecret -}}
{{- if or (not $callerEnabled) (not $callerSecret) -}}
{{- $refusals = append $refusals (printf (join "" (list
      "task-db.tls.clientAuth is %q, which verifies a client certificate on every call, and task — "
      "task-db's only caller in this estate — presents none: task.taskDb.tls.enabled is %t and "
      "task.taskDb.tls.clientCertSecret is %q. Set task.taskDb.tls.enabled true and name "
      "task.taskDb.tls.clientCertSecret, or set task-db.tls.clientAuth back to \"off\"."))
      $taskDbTls.clientAuth $callerEnabled $callerSecret) -}}
{{- end -}}
{{- end -}}

{{- $projectDbTls := default dict (default dict (default dict (index .Subcharts "project-db")).Values).tls -}}
{{- if and (kindIs "string" $projectDbTls.clientAuth) (has $projectDbTls.clientAuth (list "optional" "required")) -}}
{{- $callerEnabled := default false (default dict (default dict (default dict (default dict .Subcharts.project).Values).projectDb).tls).enabled -}}
{{- $callerSecret := default "" (default dict (default dict (default dict (default dict .Subcharts.project).Values).projectDb).tls).clientCertSecret -}}
{{- if or (not $callerEnabled) (not $callerSecret) -}}
{{- $refusals = append $refusals (printf (join "" (list
      "project-db.tls.clientAuth is %q, which verifies a client certificate on every call, and "
      "project — project-db's only caller in this estate — presents none: "
      "project.projectDb.tls.enabled is %t and project.projectDb.tls.clientCertSecret is %q. Set "
      "project.projectDb.tls.enabled true and name project.projectDb.tls.clientCertSecret, or set "
      "project-db.tls.clientAuth back to \"off\"."))
      $projectDbTls.clientAuth $callerEnabled $callerSecret) -}}
{{- end -}}
{{- end -}}

{{/*
THE TAG PAIR (tag P6, yadgarhq/docs plans/the-tag-module.md), THE SAME TWO
CLAUSES AS THE PROJECT PAIR ABOVE. `tag`'s caller in this estate today is
`gateway`, which presents `gateway.clientCertificate.secret` on its `tag` dial
(gateway tag S8); `tag-db`'s only caller is `tag`, which presents
`tag.tagDb.tls.clientCertSecret` (`tag-client-tls`, CN `tag-caller`).
*/}}
{{- $tagTls := default dict (default dict (default dict .Subcharts.tag).Values).tls -}}
{{- if and $tagTls.enabled (kindIs "string" $tagTls.clientAuth) (has $tagTls.clientAuth (list "optional" "required")) -}}
{{- $callerEnabled := default false (default dict (default dict (default dict (default dict .Subcharts.gateway).Values).tag).tls).enabled -}}
{{- $callerSecret := default "" (default dict (default dict (default dict .Subcharts.gateway).Values).clientCertificate).secret -}}
{{- if or (not $callerEnabled) (not $callerSecret) -}}
{{- $refusals = append $refusals (printf (join "" (list
      "tag.tls.clientAuth is %q, which verifies a client certificate on every call, and "
      "gateway — tag's caller in this estate — presents none: gateway.tag.tls.enabled "
      "is %t and gateway.clientCertificate.secret is %q. Set gateway.tag.tls.enabled true and "
      "name gateway.clientCertificate.secret, or set tag.tls.clientAuth to \"off\" with "
      "tag.networkPolicy.enabled true (yaadgaar 1497)."))
      $tagTls.clientAuth $callerEnabled $callerSecret) -}}
{{- end -}}
{{- end -}}

{{- $tagDbTls := default dict (default dict (default dict (index .Subcharts "tag-db")).Values).tls -}}
{{- if and (kindIs "string" $tagDbTls.clientAuth) (has $tagDbTls.clientAuth (list "optional" "required")) -}}
{{- $callerEnabled := default false (default dict (default dict (default dict (default dict .Subcharts.tag).Values).tagDb).tls).enabled -}}
{{- $callerSecret := default "" (default dict (default dict (default dict (default dict .Subcharts.tag).Values).tagDb).tls).clientCertSecret -}}
{{- if or (not $callerEnabled) (not $callerSecret) -}}
{{- $refusals = append $refusals (printf (join "" (list
      "tag-db.tls.clientAuth is %q, which verifies a client certificate on every call, and "
      "tag — tag-db's only caller in this estate — presents none: "
      "tag.tagDb.tls.enabled is %t and tag.tagDb.tls.clientCertSecret is %q. Set "
      "tag.tagDb.tls.enabled true and name tag.tagDb.tls.clientCertSecret, or set "
      "tag-db.tls.clientAuth back to \"off\"."))
      $tagDbTls.clientAuth $callerEnabled $callerSecret) -}}
{{- end -}}
{{- end -}}

{{/*
THE MEMORY PAIR (memory P8, yadgarhq/docs plans/the-memory-module.md). Two
presenter clauses, the shapes of the tag pair's. `memory-db`'s only caller is
`memory`, which presents `memory.memoryDb.tls.clientCertSecret`
(`memory-client-tls`, CN `memory-caller`). `memory` is also a caller of `tag`,
so a verifying `tag.tls.clientAuth` needs `memory.tag.tls.clientCertSecret`
too. A third clause covers `memory`'s own `tls.clientAuth` (K-8's contract
step): its caller is the gateway, which presents `gateway.clientCertificate.secret`
on its `memory` dial (gateway 0.19.0, memory M6).
*/}}
{{- $memoryTls := default dict (default dict (default dict .Subcharts.memory).Values).tls -}}
{{- if and (kindIs "string" $memoryTls.clientAuth) (has $memoryTls.clientAuth (list "optional" "required")) -}}
{{- $callerEnabled := default false (default dict (default dict (default dict (default dict .Subcharts.gateway).Values).memory).tls).enabled -}}
{{- $callerSecret := default "" (default dict (default dict (default dict .Subcharts.gateway).Values).clientCertificate).secret -}}
{{- if or (not $callerEnabled) (not $callerSecret) -}}
{{- $refusals = append $refusals (printf (join "" (list
      "memory.tls.clientAuth is %q, which verifies a client certificate on every call, and "
      "gateway — memory's caller in this estate — presents none: gateway.memory.tls.enabled "
      "is %t and gateway.clientCertificate.secret is %q. Set gateway.memory.tls.enabled true and "
      "name gateway.clientCertificate.secret, or set memory.tls.clientAuth back to \"off\"."))
      $memoryTls.clientAuth $callerEnabled $callerSecret) -}}
{{- end -}}
{{- end -}}

{{- $memoryDbTls := default dict (default dict (default dict (index .Subcharts "memory-db")).Values).tls -}}
{{- if and (kindIs "string" $memoryDbTls.clientAuth) (has $memoryDbTls.clientAuth (list "optional" "required")) -}}
{{- $callerEnabled := default false (default dict (default dict (default dict (default dict .Subcharts.memory).Values).memoryDb).tls).enabled -}}
{{- $callerSecret := default "" (default dict (default dict (default dict (default dict .Subcharts.memory).Values).memoryDb).tls).clientCertSecret -}}
{{- if or (not $callerEnabled) (not $callerSecret) -}}
{{- $refusals = append $refusals (printf (join "" (list
      "memory-db.tls.clientAuth is %q, which verifies a client certificate on every call, and "
      "memory — memory-db's only caller in this estate — presents none: "
      "memory.memoryDb.tls.enabled is %t and memory.memoryDb.tls.clientCertSecret is %q. Set "
      "memory.memoryDb.tls.enabled true and name memory.memoryDb.tls.clientCertSecret, or set "
      "memory-db.tls.clientAuth back to \"off\"."))
      $memoryDbTls.clientAuth $callerEnabled $callerSecret) -}}
{{- end -}}
{{- end -}}

{{- if and (hasKey .Subcharts "memory") $tagTls.enabled (kindIs "string" $tagTls.clientAuth) (has $tagTls.clientAuth (list "optional" "required")) -}}
{{- $callerEnabled := default false (default dict (default dict (default dict (default dict .Subcharts.memory).Values).tag).tls).enabled -}}
{{- $callerSecret := default "" (default dict (default dict (default dict (default dict .Subcharts.memory).Values).tag).tls).clientCertSecret -}}
{{- if or (not $callerEnabled) (not $callerSecret) -}}
{{- $refusals = append $refusals (printf (join "" (list
      "tag.tls.clientAuth is %q, which verifies a client certificate on every call, and "
      "memory — a caller of tag — presents none: memory.tag.tls.enabled is %t and "
      "memory.tag.tls.clientCertSecret is %q. Set memory.tag.tls.enabled true and name "
      "memory.tag.tls.clientCertSecret, or set tag.tls.clientAuth to \"off\" with "
      "tag.networkPolicy.enabled true (yaadgaar 1497)."))
      $tagTls.clientAuth $callerEnabled $callerSecret) -}}
{{- end -}}
{{- end -}}

{{/*
THE AGENT-PROMPT AND BLOCK PAIRS (P7, yadgarhq/docs plans/the-agent-prompt-module.md
and plans/the-block-module.md). Three presenter clauses, the shapes of the tag
pair's. `block`'s caller in this estate is `gateway`, which presents
`gateway.clientCertificate.secret` on its `block` dial (gateway block B6).
`agent-prompt-db`'s only caller is `agent-prompt`, which presents
`agent-prompt.agentPromptDb.tls.clientCertSecret`; `block-db`'s only caller is
`block`, which presents `block.blockDb.tls.clientCertSecret`. No clause covers
`agent-prompt`'s own `tls.clientAuth` yet: its caller is the gateway, and the
pinned gateway has no `agentPrompt` dial until AP6, which adds the clause.
*/}}
{{- $blockTls := default dict (default dict (default dict .Subcharts.block).Values).tls -}}
{{- if and (kindIs "string" $blockTls.clientAuth) (has $blockTls.clientAuth (list "optional" "required")) -}}
{{- $callerEnabled := default false (default dict (default dict (default dict (default dict .Subcharts.gateway).Values).block).tls).enabled -}}
{{- $callerSecret := default "" (default dict (default dict (default dict .Subcharts.gateway).Values).clientCertificate).secret -}}
{{- if or (not $callerEnabled) (not $callerSecret) -}}
{{- $refusals = append $refusals (printf (join "" (list
      "block.tls.clientAuth is %q, which verifies a client certificate on every call, and "
      "gateway — block's caller in this estate — presents none: gateway.block.tls.enabled "
      "is %t and gateway.clientCertificate.secret is %q. Set gateway.block.tls.enabled true and "
      "name gateway.clientCertificate.secret, or set block.tls.clientAuth back to \"off\"."))
      $blockTls.clientAuth $callerEnabled $callerSecret) -}}
{{- end -}}
{{- end -}}

{{- $agentPromptDbTls := default dict (default dict (default dict (index .Subcharts "agent-prompt-db")).Values).tls -}}
{{- if and (kindIs "string" $agentPromptDbTls.clientAuth) (has $agentPromptDbTls.clientAuth (list "optional" "required")) -}}
{{- $callerEnabled := default false (default dict (default dict (default dict (default dict (index .Subcharts "agent-prompt")).Values).agentPromptDb).tls).enabled -}}
{{- $callerSecret := default "" (default dict (default dict (default dict (default dict (index .Subcharts "agent-prompt")).Values).agentPromptDb).tls).clientCertSecret -}}
{{- if or (not $callerEnabled) (not $callerSecret) -}}
{{- $refusals = append $refusals (printf (join "" (list
      "agent-prompt-db.tls.clientAuth is %q, which verifies a client certificate on every call, and "
      "agent-prompt — agent-prompt-db's only caller in this estate — presents none: "
      "agent-prompt.agentPromptDb.tls.enabled is %t and agent-prompt.agentPromptDb.tls.clientCertSecret is %q. Set "
      "agent-prompt.agentPromptDb.tls.enabled true and name agent-prompt.agentPromptDb.tls.clientCertSecret, or set "
      "agent-prompt-db.tls.clientAuth back to \"off\"."))
      $agentPromptDbTls.clientAuth $callerEnabled $callerSecret) -}}
{{- end -}}
{{- end -}}

{{- $blockDbTls := default dict (default dict (default dict (index .Subcharts "block-db")).Values).tls -}}
{{- if and (kindIs "string" $blockDbTls.clientAuth) (has $blockDbTls.clientAuth (list "optional" "required")) -}}
{{- $callerEnabled := default false (default dict (default dict (default dict (default dict (index .Subcharts "block")).Values).blockDb).tls).enabled -}}
{{- $callerSecret := default "" (default dict (default dict (default dict (default dict (index .Subcharts "block")).Values).blockDb).tls).clientCertSecret -}}
{{- if or (not $callerEnabled) (not $callerSecret) -}}
{{- $refusals = append $refusals (printf (join "" (list
      "block-db.tls.clientAuth is %q, which verifies a client certificate on every call, and "
      "block — block-db's only caller in this estate — presents none: "
      "block.blockDb.tls.enabled is %t and block.blockDb.tls.clientCertSecret is %q. Set "
      "block.blockDb.tls.enabled true and name block.blockDb.tls.clientCertSecret, or set "
      "block-db.tls.clientAuth back to \"off\"."))
      $blockDbTls.clientAuth $callerEnabled $callerSecret) -}}
{{- end -}}
{{- end -}}

{{/*
THE AUDIT PAIR (audit P7, yadgarhq/docs plans/the-audit-module.md). One presenter
clause, the shape of the block pair's: `audit-db`'s only caller is `audit`, which
presents `audit.auditDb.tls.clientCertSecret`. No clause covers `audit`'s own
`tls.clientAuth`: nothing in this estate calls `audit` over gRPC (`iam` reaches
it through the broker, and the pinned gateway has no audit upstream).
*/}}
{{- $auditDbTls := default dict (default dict (default dict (index .Subcharts "audit-db")).Values).tls -}}
{{- if and (kindIs "string" $auditDbTls.clientAuth) (has $auditDbTls.clientAuth (list "optional" "required")) -}}
{{- $callerEnabled := default false (default dict (default dict (default dict (default dict .Subcharts.audit).Values).auditDb).tls).enabled -}}
{{- $callerSecret := default "" (default dict (default dict (default dict (default dict .Subcharts.audit).Values).auditDb).tls).clientCertSecret -}}
{{- if or (not $callerEnabled) (not $callerSecret) -}}
{{- $refusals = append $refusals (printf (join "" (list
      "audit-db.tls.clientAuth is %q, which verifies a client certificate on every call, and "
      "audit — audit-db's only caller in this estate — presents none: "
      "audit.auditDb.tls.enabled is %t and audit.auditDb.tls.clientCertSecret is %q. Set "
      "audit.auditDb.tls.enabled true and name audit.auditDb.tls.clientCertSecret, or set "
      "audit-db.tls.clientAuth back to \"off\"."))
      $auditDbTls.clientAuth $callerEnabled $callerSecret) -}}
{{- end -}}
{{- end -}}

{{/*
THE HEAT PAIR (background P13, yadgarhq/docs plans/the-background-modules.md).
Two presenter clauses. `heat-db`'s only caller is `heat`, which presents
`heat.heatDb.tls.clientCertSecret`, and only while `heat.heatDb.enabled` is
true: with the lease store off heat never dials `heat-db`, so nothing presents
and nothing needs to. `heat` is also a caller of `memory` (ADR-1834), so a
verifying `memory.tls.clientAuth` needs `heat.memory.tls.clientCertSecret` too,
the shape of the tag-from-memory clause. No clause covers `heat`'s own
`tls.clientAuth`: `heat` renders no Service and nothing calls it.
*/}}
{{- $heatDbTls := default dict (default dict (default dict (index .Subcharts "heat-db")).Values).tls -}}
{{- if and (kindIs "string" $heatDbTls.clientAuth) (has $heatDbTls.clientAuth (list "optional" "required")) -}}
{{- $heatDbDialled := default false (default dict (default dict (default dict .Subcharts.heat).Values).heatDb).enabled -}}
{{- $callerEnabled := default false (default dict (default dict (default dict (default dict .Subcharts.heat).Values).heatDb).tls).enabled -}}
{{- $callerSecret := default "" (default dict (default dict (default dict (default dict .Subcharts.heat).Values).heatDb).tls).clientCertSecret -}}
{{- if and (kindIs "bool" $heatDbDialled) $heatDbDialled (or (not $callerEnabled) (not $callerSecret)) -}}
{{- $refusals = append $refusals (printf (join "" (list
      "heat-db.tls.clientAuth is %q, which verifies a client certificate on every call, and "
      "heat — heat-db's only caller in this estate — presents none: "
      "heat.heatDb.tls.enabled is %t and heat.heatDb.tls.clientCertSecret is %q. Set "
      "heat.heatDb.tls.enabled true and name heat.heatDb.tls.clientCertSecret, or set "
      "heat-db.tls.clientAuth back to \"off\"."))
      $heatDbTls.clientAuth $callerEnabled $callerSecret) -}}
{{- end -}}
{{- end -}}

{{- if and (hasKey .Subcharts "heat") (kindIs "string" $memoryTls.clientAuth) (has $memoryTls.clientAuth (list "optional" "required")) -}}
{{- $callerEnabled := default false (default dict (default dict (default dict (default dict .Subcharts.heat).Values).memory).tls).enabled -}}
{{- $callerSecret := default "" (default dict (default dict (default dict (default dict .Subcharts.heat).Values).memory).tls).clientCertSecret -}}
{{- if or (not $callerEnabled) (not $callerSecret) -}}
{{- $refusals = append $refusals (printf (join "" (list
      "memory.tls.clientAuth is %q, which verifies a client certificate on every call, and "
      "heat — a caller of memory — presents none: heat.memory.tls.enabled is %t and "
      "heat.memory.tls.clientCertSecret is %q. Set heat.memory.tls.enabled true and name "
      "heat.memory.tls.clientCertSecret, or set memory.tls.clientAuth back to \"off\"."))
      $memoryTls.clientAuth $callerEnabled $callerSecret) -}}
{{- end -}}
{{- end -}}

{{/*
THE QUEUE MODULES (queue P7, yaadgaar #855). Three presenter clauses, the shape
of the heat pair's. `queue-db`'s only caller is `queue`, which presents
`queue.queueDb.tls.clientCertSecret`. `queue`'s callers are `write`
(`write.queue.tls.*`, always) and `memory` (`memory.queue.tls.*`, only while
`memory.queue.host` is set: memory renders no queue hop without it); the
gateway's notice fetch waits for QU8 and no pinned gateway dials `queue`.
`write` is also a caller of `memory` (ApplyQueuedWrite, QU7), and it presents
the same leaf there, so a verifying `memory.tls.clientAuth` needs
`write.queue.tls.*` too. No clause covers `write`'s own `tls.clientAuth`:
nothing in this estate calls `write` over gRPC.
*/}}
{{- $queueDbTls := default dict (default dict (default dict (index .Subcharts "queue-db")).Values).tls -}}
{{- if and (kindIs "string" $queueDbTls.clientAuth) (has $queueDbTls.clientAuth (list "optional" "required")) -}}
{{- $callerEnabled := default false (default dict (default dict (default dict (default dict .Subcharts.queue).Values).queueDb).tls).enabled -}}
{{- $callerSecret := default "" (default dict (default dict (default dict (default dict .Subcharts.queue).Values).queueDb).tls).clientCertSecret -}}
{{- if or (not $callerEnabled) (not $callerSecret) -}}
{{- $refusals = append $refusals (printf (join "" (list
      "queue-db.tls.clientAuth is %q, which verifies a client certificate on every call, and "
      "queue — queue-db's only caller in this estate — presents none: "
      "queue.queueDb.tls.enabled is %t and queue.queueDb.tls.clientCertSecret is %q. Set "
      "queue.queueDb.tls.enabled true and name queue.queueDb.tls.clientCertSecret, or set "
      "queue-db.tls.clientAuth back to \"off\"."))
      $queueDbTls.clientAuth $callerEnabled $callerSecret) -}}
{{- end -}}
{{- end -}}

{{- $writeQueueTls := default dict (default dict (default dict (default dict .Subcharts.write).Values).queue).tls -}}
{{- $writeEnabled := default false $writeQueueTls.enabled -}}
{{- $writeSecret := default "" $writeQueueTls.clientCertSecret -}}
{{- $queueTls := default dict (default dict (default dict .Subcharts.queue).Values).tls -}}
{{- if and (kindIs "string" $queueTls.clientAuth) (has $queueTls.clientAuth (list "optional" "required")) -}}
{{- if or (not $writeEnabled) (not $writeSecret) -}}
{{- $refusals = append $refusals (printf (join "" (list
      "queue.tls.clientAuth is %q, which verifies a client certificate on every call, and "
      "write — a caller of queue — presents none: write.queue.tls.enabled is %t and "
      "write.queue.tls.clientCertSecret is %q. Set write.queue.tls.enabled true and name "
      "write.queue.tls.clientCertSecret, or set queue.tls.clientAuth back to \"off\"."))
      $queueTls.clientAuth $writeEnabled $writeSecret) -}}
{{- end -}}
{{- $memoryQueue := default dict (default dict (default dict .Subcharts.memory).Values).queue -}}
{{- $memoryQueueEnabled := default false (default dict $memoryQueue.tls).enabled -}}
{{- $memoryQueueSecret := default "" (default dict $memoryQueue.tls).clientCertSecret -}}
{{- if and $memoryQueue.host (or (not $memoryQueueEnabled) (not $memoryQueueSecret)) -}}
{{- $refusals = append $refusals (printf (join "" (list
      "queue.tls.clientAuth is %q, which verifies a client certificate on every call, and "
      "memory — a caller of queue while memory.queue.host is set — presents none: "
      "memory.queue.tls.enabled is %t and memory.queue.tls.clientCertSecret is %q. Set "
      "memory.queue.tls.enabled true and name memory.queue.tls.clientCertSecret, or set "
      "queue.tls.clientAuth back to \"off\"."))
      $queueTls.clientAuth $memoryQueueEnabled $memoryQueueSecret) -}}
{{- end -}}
{{- end -}}

{{- if and (kindIs "string" $memoryTls.clientAuth) (has $memoryTls.clientAuth (list "optional" "required")) (or (not $writeEnabled) (not $writeSecret)) -}}
{{- $refusals = append $refusals (printf (join "" (list
      "memory.tls.clientAuth is %q, which verifies a client certificate on every call, and "
      "write — a caller of memory (ApplyQueuedWrite) — presents none: write.queue.tls.enabled "
      "is %t and write.queue.tls.clientCertSecret is %q. write presents its one leaf to queue "
      "and to its sinks. Set write.queue.tls.enabled true and name write.queue.tls.clientCertSecret, "
      "or set memory.tls.clientAuth back to \"off\"."))
      $memoryTls.clientAuth $writeEnabled $writeSecret) -}}
{{- end -}}

{{/*
RECALL (yaadgaar #1565). Two presenter clauses, the shape of heat's `memory`
clause and memory's `tag` clause. recall is a caller of `memory` (its memory
provider, while `memory` is in `recall.providerOrder`) and of `tag` (always:
recall 0.3.6 renders the `TAG_*` dial unconditionally), and presents
`recall.providers.memory.tls.*` and `recall.tag.tls.*` there. A verifying
`memory.tls.clientAuth` or `tag.tls.clientAuth` therefore needs recall's leaf
too (a gate may only tighten, ADR-1898). No clause covers `recall`'s own
`tls.clientAuth`: the parent states "off" until the contract step.
*/}}
{{- if hasKey .Subcharts "recall" -}}
{{- $recallValues := default dict .Subcharts.recall.Values -}}
{{- $recallProviders := default dict $recallValues.providers -}}
{{- $recallOrder := $recallValues.providerOrder -}}
{{- if and (kindIs "slice" $recallOrder) (has "memory" $recallOrder) (kindIs "string" $memoryTls.clientAuth) (has $memoryTls.clientAuth (list "optional" "required")) -}}
{{- $recallMemoryTls := default dict (default dict $recallProviders.memory).tls -}}
{{- $callerEnabled := default false $recallMemoryTls.enabled -}}
{{- $callerSecret := default "" $recallMemoryTls.clientCertSecret -}}
{{- if or (not $callerEnabled) (not $callerSecret) -}}
{{- $refusals = append $refusals (printf (join "" (list
      "memory.tls.clientAuth is %q, which verifies a client certificate on every call, and "
      "recall — a caller of memory — presents none: recall.providers.memory.tls.enabled is %t and "
      "recall.providers.memory.tls.clientCertSecret is %q. Set recall.providers.memory.tls.enabled "
      "true and name recall.providers.memory.tls.clientCertSecret, or set memory.tls.clientAuth back "
      "to \"off\"."))
      $memoryTls.clientAuth $callerEnabled $callerSecret) -}}
{{- end -}}
{{- end -}}
{{- if and $tagTls.enabled (kindIs "string" $tagTls.clientAuth) (has $tagTls.clientAuth (list "optional" "required")) -}}
{{- $recallTagTls := default dict (default dict $recallValues.tag).tls -}}
{{- $callerEnabled := default false $recallTagTls.enabled -}}
{{- $callerSecret := default "" $recallTagTls.clientCertSecret -}}
{{- if or (not $callerEnabled) (not $callerSecret) -}}
{{- $refusals = append $refusals (printf (join "" (list
      "tag.tls.clientAuth is %q, which verifies a client certificate on every call, and "
      "recall — a caller of tag — presents none: recall.tag.tls.enabled is %t and "
      "recall.tag.tls.clientCertSecret is %q. Set recall.tag.tls.enabled true and name "
      "recall.tag.tls.clientCertSecret, or set tag.tls.clientAuth to \"off\" with "
      "tag.networkPolicy.enabled true (yaadgaar 1497)."))
      $tagTls.clientAuth $callerEnabled $callerSecret) -}}
{{- end -}}
{{- end -}}
{{- end -}}

{{/*
B-U6, PART 3 (ledger 925/770, M-reaudit-B RS-5, M-reaudit3-B): NATS AND VALKEY,
WHOSE `tls.clientAuth`, `tls.enabled` AND `tls.plaintext` ARE PLATFORM-OWNED
KEYS (B-L1, the folded B-N2/B-V2 expand) THE PARENT ALONE CAN CROSS-CHECK
AGAINST A CLIENT'S OWN DIAL FLAGS, which live in `gateway` and `iam` rather
than in `platform`.

NATS HAS NO OPTIONAL CLIENT-CERTIFICATE MODE (ADR-0854): its `verify` is
require-and-verify only, so its `clientAuth` set is `off | required` rather
than the three-way set every gRPC server and valkey carry — mirroring
`platform`'s own render check. `gateway` 0.10.2 and `iam` 0.10.0 are NATS's
only two clients in this estate (`iam` publishes cache-invalidation events;
`gateway` subscribes), each with its own `nats.tls.enabled`. `valkey`'s only
client in this estate is `gateway` (`gateway.valkey.tls.enabled`); no other
module dials it.

`allow_non_tls` IS A PASSTHROUGH TO THE UPSTREAM nats-server CONFIG, not a
`platform`-owned key the way `nats.tls.enabled`/`clientAuth` are — confirmed
against the plan (plan-final.md B-N2: "for the transport step only,
`nats.config.merge.allow_non_tls`") and against the pinned schema: `nats.tls`
is CLOSED (`additionalProperties: false`, only `enabled`/`clientAuth`), so
`platform.nats.tls.allowNonTls` is refused by `platform`'s own schema before
this template ever runs — measured 2026-10-09, `--set
platform.nats.tls.allowNonTls=true` exits 1 with `additional properties
'allowNonTls' not allowed`. `nats` itself (one level up) is OPEN, so
`nats.config.merge.allow_non_tls` reaches the broker's own config the same
way `nats.config.merge.authorization` already does for the two accounts
`platform`'s own `values.yaml` declares.

THE gRPC CLAUSES ABOVE LOST THIS GAP WHEN B-U5 LANDED; `platform` HAS NONE OF
IT, because B-N2 and B-V2 (platform 0.2.0, 0.2.1) now render and require
`nats.tls`/`valkey.tls` themselves: `platform/templates/render-checks.yaml`
refuses any posture its own contract disagrees with, UNCONDITIONALLY, before
this template ever runs. Each clause below cross-checks the posture
`platform` already accepted against its two clients, so it is never the
first refusal — exercised in the test suite against the real, pinned
`platform` chart directly, no vendored-line rewrite needed any more.
*/}}
{{- if hasKey .Subcharts "platform" -}}
{{- $platformTlsValues := (default dict .Subcharts.platform).Values -}}
{{- $natsTls := default dict (default dict $platformTlsValues.nats).tls -}}
{{- $valkeyTls := default dict (default dict $platformTlsValues.valkey).tls -}}

{{- if and (kindIs "string" $natsTls.clientAuth) (eq $natsTls.clientAuth "required") -}}
{{- $gatewayEnabled := default false (default dict (default dict (default dict (default dict .Subcharts.gateway).Values).nats).tls).enabled -}}
{{- $iamEnabled := default false (default dict (default dict (default dict (default dict .Subcharts.iam).Values).nats).tls).enabled -}}
{{/*
ADR-0885: "ENABLED" ALONE IS NOT "PRESENTS A CERTIFICATE" — the dial can run
over TLS and still mount no identity if its own leaf-secret key is empty, the
same gap B-U5's gRPC clauses closed above (`$callerSecret` beside
`$callerEnabled`). gateway presents the ONE shared `clientCertificate.secret`
on this hop too (no separate NATS key, per the comment at $clientSecrets
above); iam presents its own `nats.tls.clientCertSecret` (ADR-0885).
*/}}
{{- $gatewaySecret := default "" (default dict (default dict (default dict .Subcharts.gateway).Values).clientCertificate).secret -}}
{{- $iamSecret := default "" (default dict (default dict (default dict (default dict .Subcharts.iam).Values).nats).tls).clientCertSecret -}}
{{- if or (not $gatewayEnabled) (not $iamEnabled) (not $gatewaySecret) (not $iamSecret) -}}
{{- $refusals = append $refusals (printf (join "" (list
      "platform.nats.tls.clientAuth is \"required\", which verifies a client certificate on every "
      "connection, and NATS's only two clients in this estate present it like this: "
      "gateway.nats.tls.enabled is %t and gateway.clientCertificate.secret is %q; iam.nats.tls.enabled "
      "is %t and iam.nats.tls.clientCertSecret is %q. A client whose own nats.tls.enabled is false "
      "connects in cleartext and presents no certificate at all, and one whose secret is empty "
      "presents no identity even over an encrypted connection — either way the broker cannot verify "
      "it. Set both clients' nats.tls.enabled true and name both client-certificate secrets, or set "
      "platform.nats.tls.clientAuth back to \"off\"."))
      $gatewayEnabled $gatewaySecret $iamEnabled $iamSecret) -}}
{{- end -}}
{{- end -}}

{{- if and (kindIs "string" $valkeyTls.clientAuth) (has $valkeyTls.clientAuth (list "optional" "required")) -}}
{{- $gatewayEnabled := default false (default dict (default dict (default dict (default dict .Subcharts.gateway).Values).valkey).tls).enabled -}}
{{/*
ADR-0885: SAME GAP AS NATS ABOVE — gateway's valkey hop presents the same
shared `clientCertificate.secret`, which can be empty while `tls.enabled` is
true.
*/}}
{{- $gatewaySecret := default "" (default dict (default dict (default dict .Subcharts.gateway).Values).clientCertificate).secret -}}
{{- if or (not $gatewayEnabled) (not $gatewaySecret) -}}
{{- $refusals = append $refusals (printf (join "" (list
      "platform.valkey.tls.clientAuth is %q, which verifies a client certificate on every "
      "connection, and gateway — valkey's only client in this estate — presents it like this: "
      "gateway.valkey.tls.enabled is %t and gateway.clientCertificate.secret is %q. A client with "
      "tls.enabled false connects in cleartext and presents no certificate at all, and one with an "
      "empty secret presents no identity even over an encrypted connection — either way the cache "
      "cannot verify it. Set gateway.valkey.tls.enabled true and name "
      "gateway.clientCertificate.secret, or set platform.valkey.tls.clientAuth back to \"off\"."))
      $valkeyTls.clientAuth $gatewayEnabled $gatewaySecret) -}}
{{- end -}}
{{- end -}}

{{- if and (kindIs "bool" $valkeyTls.plaintext) (not $valkeyTls.plaintext) -}}
{{- $gatewayEnabled := default false (default dict (default dict (default dict (default dict .Subcharts.gateway).Values).valkey).tls).enabled -}}
{{- if not $gatewayEnabled -}}
{{- $refusals = append $refusals (printf (join "" (list
      "platform.valkey.tls.plaintext is false, so the cache accepts only TLS connections, and "
      "gateway.valkey.tls.enabled is false — valkey's only client in this estate dials in "
      "cleartext. The one connection this estate makes to valkey would be refused at the socket, "
      "not at the application. Set gateway.valkey.tls.enabled true, or set "
      "platform.valkey.tls.plaintext back to true."))) -}}
{{- end -}}
{{- end -}}

{{- if and (kindIs "bool" $natsTls.enabled) $natsTls.enabled -}}
{{- $allowNonTls := (default dict (default dict (default dict $platformTlsValues.nats).config).merge).allow_non_tls -}}
{{- if not (and (kindIs "bool" $allowNonTls) $allowNonTls) -}}
{{- $gatewayEnabled := default false (default dict (default dict (default dict (default dict .Subcharts.gateway).Values).nats).tls).enabled -}}
{{- $iamEnabled := default false (default dict (default dict (default dict (default dict .Subcharts.iam).Values).nats).tls).enabled -}}
{{- if or (not $gatewayEnabled) (not $iamEnabled) -}}
{{- $refusals = append $refusals (printf (join "" (list
      "platform.nats.tls.enabled is true and platform.nats.config.merge.allow_non_tls is not true, "
      "so the broker accepts only TLS connections, and gateway.nats.tls.enabled is %t and "
      "iam.nats.tls.enabled is %t — NATS's only two clients in this estate. A client whose own "
      "nats.tls.enabled is false dials in cleartext and the broker would refuse it at the socket. "
      "Set both clients' nats.tls.enabled true, or set platform.nats.config.merge.allow_non_tls "
      "true to let a plaintext client through the same port."))
      $gatewayEnabled $iamEnabled) -}}
{{- end -}}
{{- end -}}
{{- end -}}

{{/*
audit P7: `audit` JOINS gateway AND iam AS THE BROKER'S THIRD CLIENT (audit AU6,
ADR-1697; B-U6 part 3). It subscribes to `yadgar.audit.auth.record` and answers
iam's request. Two clauses of its own, the shapes of the two above, so their
messages stay as they were. `audit` presents ONE leaf on both its hops,
`audit.auditDb.tls.clientCertSecret` (`audit/templates/deployment.yaml`
`$presentsIdentity`), as gateway presents `clientCertificate.secret`.
*/}}
{{- $auditNatsEnabled := default false (default dict (default dict (default dict (default dict .Subcharts.audit).Values).nats).tls).enabled -}}
{{- if hasKey .Subcharts "audit" -}}
{{- if and (kindIs "string" $natsTls.clientAuth) (eq $natsTls.clientAuth "required") -}}
{{- $auditSecret := default "" (default dict (default dict (default dict (default dict .Subcharts.audit).Values).auditDb).tls).clientCertSecret -}}
{{- if or (not $auditNatsEnabled) (not $auditSecret) -}}
{{- $refusals = append $refusals (printf (join "" (list
      "platform.nats.tls.clientAuth is \"required\", which verifies a client certificate on every "
      "connection, and audit — the broker's third client in this estate — presents it like this: "
      "audit.nats.tls.enabled is %t and audit.auditDb.tls.clientCertSecret is %q (audit presents "
      "that one leaf on its broker hop too). A client whose nats.tls.enabled is false connects in "
      "cleartext and presents no certificate, and an empty secret presents no identity — either "
      "way the broker cannot verify it. Set audit.nats.tls.enabled true and name "
      "audit.auditDb.tls.clientCertSecret, or set platform.nats.tls.clientAuth back to \"off\"."))
      $auditNatsEnabled $auditSecret) -}}
{{- end -}}
{{- end -}}
{{- if and (kindIs "bool" $natsTls.enabled) $natsTls.enabled -}}
{{- $allowNonTls := (default dict (default dict (default dict $platformTlsValues.nats).config).merge).allow_non_tls -}}
{{- if and (not (and (kindIs "bool" $allowNonTls) $allowNonTls)) (not $auditNatsEnabled) -}}
{{- $refusals = append $refusals (join "" (list
      "platform.nats.tls.enabled is true and platform.nats.config.merge.allow_non_tls is not true, "
      "so the broker accepts only TLS connections, and audit.nats.tls.enabled is false — audit, "
      "the broker's third client, dials in cleartext and the broker would refuse it at the socket. "
      "Set audit.nats.tls.enabled true, or set platform.nats.config.merge.allow_non_tls true to let "
      "a plaintext client through the same port.")) -}}
{{- end -}}
{{- end -}}
{{- end -}}
{{- end -}}

{{/*
ADR-1016: ENVOY'S UPSTREAM IDLE TIMEOUT STAYS BELOW THE GATEWAY'S HEADER-READ
TIMEOUT.

THE RACE. The gateway edge closes a kept-alive connection that sends no request
head within `gateway.server.limits.headerReadTimeoutSeconds`. Envoy pools its
upstream connections, and Envoy Gateway's default idle timeout is about 1 h. If
Envoy keeps an idle connection longer than the gateway does, it can reuse one at
the moment the gateway closes it, and the client gets a 503 UC. `platform` sets
Envoy's value from `platform.gatewayListener.upstreamIdleTimeoutSeconds`, on a
BackendTrafficPolicy on the edge Gateway.

WHY HERE. Neither chart sees the other's value, and this chart renders both. So
this is the one place the order can be checked, and it is checked strictly:
equal is refused, because both sides then close at the same instant.

THREE CASES, read off `.Subcharts` so each side's own default counts:
  - The gateway sets no bound (a gateway older than ADR-1016). Nothing to keep
    below, so nothing is checked.
  - The gateway sets a bound and `platform` sets no Envoy value (a platform older
    than ADR-1016). Envoy stays at its 1 h default: refused. This is the pin of
    one change without the other that ADR-1016 forbids.
  - Both are set and Envoy's is not below the gateway's: refused.

SKIPPED when `platform` does not render the edge: `platform` absent from
`.Subcharts` (`platform.enabled` false), or `platform.gatewayListener.create` not
exactly `true`. An adopter who brings their own ingress owns its idle timeout,
and this chart cannot see it. A value that is not a number is left to the chart
that owns it, which refuses it by name; this clause compares numbers only.
*/}}
{{- if and (hasKey .Subcharts "platform") (hasKey .Subcharts "gateway") -}}
{{- $edgeListener := default dict (default dict (default dict .Subcharts.platform).Values).gatewayListener -}}
{{- $edgeLimits := default dict (default dict (default dict (default dict .Subcharts.gateway).Values).server).limits -}}
{{- if and (kindIs "bool" $edgeListener.create) $edgeListener.create (hasKey $edgeLimits "headerReadTimeoutSeconds") -}}
{{- $bound := $edgeLimits.headerReadTimeoutSeconds -}}
{{- $boundIsNumber := or (kindIs "float64" $bound) (kindIs "int64" $bound) (kindIs "int" $bound) -}}
{{- if $boundIsNumber -}}
{{- if not (hasKey $edgeListener "upstreamIdleTimeoutSeconds") -}}
{{- $refusals = append $refusals (printf (join "" (list
      "gateway.server.limits.headerReadTimeoutSeconds is %v, so the gateway closes an idle "
      "kept-alive connection after %v s, and the pinned platform chart sets no "
      "platform.gatewayListener.upstreamIdleTimeoutSeconds. Envoy then keeps an idle upstream "
      "connection for its default of about 1 h, and can reuse one as the gateway closes it, "
      "which answers 503 UC (ADR-1016). Pin a platform chart that sets the Envoy idle timeout "
      "together with this gateway, or pin a gateway without the bound."))
      $bound $bound) -}}
{{- else -}}
{{- $idle := $edgeListener.upstreamIdleTimeoutSeconds -}}
{{- if and (or (kindIs "float64" $idle) (kindIs "int64" $idle) (kindIs "int" $idle)) (ge (float64 $idle) (float64 $bound)) -}}
{{- $refusals = append $refusals (printf (join "" (list
      "platform.gatewayListener.upstreamIdleTimeoutSeconds is %v and "
      "gateway.server.limits.headerReadTimeoutSeconds is %v. Envoy's upstream idle timeout must "
      "be strictly below the gateway's header-read timeout: otherwise Envoy can reuse an idle "
      "connection as the gateway closes it, which answers 503 UC (ADR-1016). Lower "
      "platform.gatewayListener.upstreamIdleTimeoutSeconds, or raise the gateway's bound."))
      $idle $bound) -}}
{{- end -}}
{{- end -}}
{{- end -}}
{{- end -}}
{{- end -}}

{{/*
yaadgaar #218: THE EDGE'S REQUEST-HEADERS BOUND IS NOT LOOSER THAN THE GATEWAY'S
HEADER-READ TIMEOUT.

THE GAP. The gateway closes a connection that sends no complete request head
within `gateway.server.limits.headerReadTimeoutSeconds` (ADR-1006). Envoy
forwards no request until its head is complete, so through the edge the gateway
never sees a client that stalls mid-head; Envoy holds it alone. `platform` bounds
that wait from `platform.gatewayListener.requestHeadersTimeoutSeconds`, on a
ClientTrafficPolicy on the edge Gateway. Measured on kind at parent 0.46.13,
with no such policy: a half-sent head through the edge stayed open past 45 s.

EQUAL IS ALLOWED. The two bounds sit on different connections, so there is no
reuse race as in ADR-1016's idle check above. Above is refused: the edge would
then hold a stalled client longer than the gateway allows.

THE SAME THREE CASES AND THE SAME SKIPS as the idle check above, read off
`.Subcharts`:
  - The gateway sets no bound: nothing to compare against, so nothing is checked.
  - The gateway sets a bound and `platform` sets no edge value (a platform older
    than yaadgaar #218): the edge has no headers timeout at all. Refused.
  - Both are set and the edge's is above the gateway's: refused.
*/}}
{{- if and (hasKey .Subcharts "platform") (hasKey .Subcharts "gateway") -}}
{{- $edgeListener := default dict (default dict (default dict .Subcharts.platform).Values).gatewayListener -}}
{{- $edgeLimits := default dict (default dict (default dict (default dict .Subcharts.gateway).Values).server).limits -}}
{{- if and (kindIs "bool" $edgeListener.create) $edgeListener.create (hasKey $edgeLimits "headerReadTimeoutSeconds") -}}
{{- $bound := $edgeLimits.headerReadTimeoutSeconds -}}
{{- if or (kindIs "float64" $bound) (kindIs "int64" $bound) (kindIs "int" $bound) -}}
{{- if not (hasKey $edgeListener "requestHeadersTimeoutSeconds") -}}
{{- $refusals = append $refusals (printf (join "" (list
      "gateway.server.limits.headerReadTimeoutSeconds is %v, and the pinned platform chart sets no "
      "platform.gatewayListener.requestHeadersTimeoutSeconds. Envoy forwards no request until its "
      "head is complete, so the edge then holds a client that stalls mid-head with no bound at all "
      "(yaadgaar #218). Pin a platform chart that sets the edge's request-headers timeout."))
      $bound) -}}
{{- else -}}
{{- $headers := $edgeListener.requestHeadersTimeoutSeconds -}}
{{- if and (or (kindIs "float64" $headers) (kindIs "int64" $headers) (kindIs "int" $headers)) (gt (float64 $headers) (float64 $bound)) -}}
{{- $refusals = append $refusals (printf (join "" (list
      "platform.gatewayListener.requestHeadersTimeoutSeconds is %v and "
      "gateway.server.limits.headerReadTimeoutSeconds is %v. The edge's request-headers timeout "
      "must not be above the gateway's header-read timeout: Envoy forwards no incomplete request "
      "head, so the edge's bound is the one a stalled client meets (yaadgaar #218). Lower "
      "platform.gatewayListener.requestHeadersTimeoutSeconds, or raise the gateway's bound."))
      $headers $bound) -}}
{{- end -}}
{{- end -}}
{{- end -}}
{{- end -}}
{{- end -}}

{{/*
ADR-1022 FOLLOW-UP: THE EDGE BOUNDS A CLIENT THAT SENDS NO BYTE.

THE GAP. The request-headers bound above starts at the first byte of a request
head. A client that completes TLS and then sends no byte never starts it, so
Envoy's `idleTimeout` holds that client, and its default is about 1 h. The
gateway's own header-read timer starts at accept, so behind Envoy the gap is the
edge's alone. `platform` closes it from
`platform.gatewayListener.idleTimeoutSeconds`, on the same ClientTrafficPolicy
(Max 2026-10-25: "Set idleTimeout ~10-30 s"). Measured on kind at parent
0.47.5, with no such value: a TLS connection that sent nothing was still open
at 150 s.

TWO REFUSALS, with the same skips as the two clauses above, read off
`.Subcharts`:
  - The gateway sets a bound and `platform` sets no idle value (a platform older
    than this change): the edge holds a zero-byte client for about 1 h.
  - Both edge values are numbers and the idle value is below the request-headers
    value. A policy choice, not an Envoy constraint: the idle timer stops at a
    request's first byte, where the headers timer starts, so they never run
    together. It keeps the edge from being stricter with a client that has sent
    nothing than with one that has started a head. `platform` refuses this
    too; the parent states it again because it is the one render that holds the
    values an adopter installs. Equal is allowed.
There is no comparison with the gateway's bound: Max ruled a value above it.
*/}}
{{- if and (hasKey .Subcharts "platform") (hasKey .Subcharts "gateway") -}}
{{- $edgeListener := default dict (default dict (default dict .Subcharts.platform).Values).gatewayListener -}}
{{- $edgeLimits := default dict (default dict (default dict (default dict .Subcharts.gateway).Values).server).limits -}}
{{- if and (kindIs "bool" $edgeListener.create) $edgeListener.create (hasKey $edgeLimits "headerReadTimeoutSeconds") -}}
{{- $bound := $edgeLimits.headerReadTimeoutSeconds -}}
{{- if or (kindIs "float64" $bound) (kindIs "int64" $bound) (kindIs "int" $bound) -}}
{{- if not (hasKey $edgeListener "idleTimeoutSeconds") -}}
{{- $refusals = append $refusals (printf (join "" (list
      "gateway.server.limits.headerReadTimeoutSeconds is %v, and the pinned platform chart sets no "
      "platform.gatewayListener.idleTimeoutSeconds. The edge then holds a client that completes "
      "TLS and sends no byte for Envoy's default idle timeout of about 1 h, because the "
      "request-headers bound starts only at the first byte (ADR-1022). Pin a platform chart that "
      "sets the edge's idle timeout."))
      $bound) -}}
{{- else -}}
{{- $clientIdle := $edgeListener.idleTimeoutSeconds -}}
{{- $headers := $edgeListener.requestHeadersTimeoutSeconds -}}
{{- $clientIdleIsNumber := or (kindIs "float64" $clientIdle) (kindIs "int64" $clientIdle) (kindIs "int" $clientIdle) -}}
{{- $headersIsNumber := or (kindIs "float64" $headers) (kindIs "int64" $headers) (kindIs "int" $headers) -}}
{{- if and $clientIdleIsNumber $headersIsNumber (lt (float64 $clientIdle) (float64 $headers)) -}}
{{- $refusals = append $refusals (printf (join "" (list
      "platform.gatewayListener.idleTimeoutSeconds is %v and "
      "platform.gatewayListener.requestHeadersTimeoutSeconds is %v. The edge's idle timeout "
      "must not be below the edge's request-headers timeout, so that the edge is not stricter "
      "with a client that has sent nothing than with one that has started a request head "
      "(ADR-1022). Raise "
      "platform.gatewayListener.idleTimeoutSeconds, or lower the request-headers timeout."))
      $clientIdle $headers) -}}
{{- end -}}
{{- end -}}
{{- end -}}
{{- end -}}
{{- end -}}

{{/*
THE CALLER'S REQUEST TIMEOUT MUST EXCEED ITS DATABASE MODULE'S POOL WAIT (yaadgaar
#343, ADR-1006, ADR-1019). `task`, `project`, `iam`, `tag`, `memory`, `agent-prompt`, `block`, `audit`, `heat` and `queue` each dial their `-db` module
over `yadgar-dial` with `<dial>.requestTimeoutSeconds`, a value in the CALLER's
chart. The `-db` module bounds its pool wait with
`database.acquireTimeoutSeconds`, a value in ITS chart, and cannot read the
caller's. The timeout chain shrinks inward, each hop strictly below its caller. An
acquire wait equal to or longer than the request timeout can never surface as the
pool's own error: the caller's timeout always lands first, one hop further from
the cause. Only the parent sees both charts' values, so only the parent can hold
the relation.

THE `-db` SCHEMAS BOUND THE TWO TODAY (acquire at most 13, request at least 14),
SO AT THE PINNED CHARTS NO VALUES FILE CAN REACH THIS REFUSAL: the schema refuses
first, in its own words. This clause is the net under that bound. It is the check
that stays true the day a child chart widens either bound, which a schema in a
chart that cannot see the other chart cannot promise. The tests reach it by
loosening a COPY of the vendored `-db` schema.

READ OFF `.Subcharts`, so the child's own defaults count, and SKIPPED when either
chart is not a key of `.Subcharts` or either value is not a number: the child's
schema and render checks own the type, and a refusal here must never be the first
word on a shape they would name better. EQUAL IS REFUSED. Compared as numbers,
never as strings.
*/}}
{{- range $pair := list (list "task" "taskDb" "task-db") (list "project" "projectDb" "project-db") (list "iam" "iamDb" "iam-db") (list "tag" "tagDb" "tag-db") (list "memory" "memoryDb" "memory-db") (list "agent-prompt" "agentPromptDb" "agent-prompt-db") (list "block" "blockDb" "block-db") (list "audit" "auditDb" "audit-db") (list "heat" "heatDb" "heat-db") (list "queue" "queueDb" "queue-db") -}}
{{- $caller := index $pair 0 -}}
{{- $dial := index $pair 1 -}}
{{- $database := index $pair 2 -}}
{{- if and (hasKey $.Subcharts $caller) (hasKey $.Subcharts $database) -}}
{{- $request := (default dict (index (default dict (default dict (index $.Subcharts $caller)).Values) $dial)).requestTimeoutSeconds -}}
{{- $acquire := (default dict (default dict (default dict (index $.Subcharts $database)).Values).database).acquireTimeoutSeconds -}}
{{- $requestIsNumber := or (kindIs "float64" $request) (kindIs "int64" $request) (kindIs "int" $request) -}}
{{- $acquireIsNumber := or (kindIs "float64" $acquire) (kindIs "int64" $acquire) (kindIs "int" $acquire) -}}
{{- if and $requestIsNumber $acquireIsNumber (ge (float64 $acquire) (float64 $request)) -}}
{{- $refusals = append $refusals (printf (join "" (list
      "%s.database.acquireTimeoutSeconds is %v and %s.%s.requestTimeoutSeconds is %v. The pool "
      "wait must be strictly below the request timeout of the module that calls it, or the "
      "caller's timeout always fires first and the pool's own error can never surface "
      "(ADR-1006). Lower %s.database.acquireTimeoutSeconds, or raise "
      "%s.%s.requestTimeoutSeconds."))
      $database $acquire $caller $dial $request $database $caller $dial) -}}
{{- end -}}
{{- end -}}
{{- end -}}

{{/*
MEMORY-DB MAY NOT ENFORCE ORG GRANTS OVER A GATEWAY THAT DOES NOT (yaadgaar #1145).
`memory-db.projectValidation.orgGrants` set to `enforcing` makes `memory-db` serve a
PROJECT memory beyond its owner, on the stated ground that the gateway has already
checked the caller's membership. The gateway checks it only when its own
`projectValidation.orgGrants` is `enforcing` too; under `counting` it lets a
non-member through and only counts it. The two disagreeing therefore exposes the
PROJECT memories of a project to a caller who names it without belonging to it.
The gateway keeps no `mode` key since 0.17.0 (name resolution always enforces), so
`orgGrants` is the one knob the two charts share. Only the parent sees both charts'
values, so only the parent can hold the relation.

READ OFF `.Subcharts`, so the gateway's own default (`counting`) counts, and SKIPPED
when either chart is not a key of `.Subcharts`: a render without one of them has
nothing to compare. ONE DIRECTION ONLY. `memory-db` `counting` under a gateway that
enforces serves a PROJECT memory to its owner alone, which is safe, so it is not
refused here.
*/}}
{{- if and (hasKey $.Subcharts "gateway") (hasKey $.Subcharts "memory-db") -}}
{{- $memoryOrgGrants := (default dict (default dict (default dict (index $.Subcharts "memory-db")).Values).projectValidation).orgGrants -}}
{{- $gatewayOrgGrants := (default dict (default dict (default dict (index $.Subcharts "gateway")).Values).projectValidation).orgGrants -}}
{{- if and (eq (toString $memoryOrgGrants) "enforcing") (ne (toString $gatewayOrgGrants) "enforcing") -}}
{{- $refusals = append $refusals (printf (join "" (list
      "memory-db.projectValidation.orgGrants is enforcing and gateway.projectValidation.orgGrants is %q. "
      "memory-db serves a PROJECT memory beyond its owner only on the ground that the gateway has "
      "checked the caller's membership, and the gateway checks it only when its own orgGrants is "
      "enforcing. With the two apart, a caller who names a project without belonging to it can read "
      "that project's memories (yaadgaar #1145). Set gateway.projectValidation.orgGrants to "
      "enforcing, or set memory-db.projectValidation.orgGrants to counting."))
      (toString $gatewayOrgGrants)) -}}
{{- end -}}
{{- end -}}

{{/*
THE ONE `fail`, AND IT SITS OUTSIDE THE `$creating` GUARD SO THE ADR-0787 CLAUSE
AND THE `platform.enabled` SHAPE CLAUSE CAN REACH IT. Of the refusals ABOVE
`{{- if $creating -}}` (the admin-token and `iam-keys` pair), both are guarded
on an adopter setting a `platform.<name>.create`; the operators clause is
not, because the values file it exists for sets none. Raising here rather
than inside the guard is what makes both reachable from one `fail`, which is
the accumulation rule this file opens with. The guard itself is unmoved and
still decides which of THOSE TWO refusals are COLLECTED —
`test_breaking_the_guard_makes_the_modules_only_render_refuse` replaces it
with `{{- if true -}}` and reddens the modules-only render. B-U6's own
clauses, further above still, answer to none of this: each guards itself on
`hasKey .Subcharts "<name>"` or a sibling's own dial flag, independent of
`$creating` — they reach this same `fail` only because every refusal in this
file accumulates into the one `$refusals` list.
*/}}
{{- if $refusals -}}
{{- fail (printf "\n\nyadgar: this parent chart refuses to render.\n\n%s\n" (join "\n\n" $refusals)) -}}
{{- end -}}
{{- end -}}
