---
name: implementation-contracts
description: Design and implement public behavior contracts with Open Contract manifests, datasets, fixtures, and shared coverage enforcement.
---

Load when deciding whether a feature needs an executable contract, or when creating,
reviewing, or extending an Open Contract package.

## When to use a contract

Use a contract when a stable consumer-facing boundary has meaningful behavior that should be
portable and regression-checked. Keep internal behavior, host setup, and one-off implementation
details in ordinary tests when they do not benefit from a public input/output contract. Do not
recreate Open Contract's runner for project-specific tests.

The global `contract_driven_development` setting controls default proposal guidance, not the
public-boundary criteria. Load this skill automatically when a project already uses Open
Contracts and requested work changes their public behavior, interface, manifest, dataset, or
implementation. A contract recommendation belongs in the proposal's ordinary scope and goals;
do not add a separate per-work approach field.

## Public boundary and package shape

- Identify real consumers and the operations they need. `public-interface.json` declares
  intentional production exports with their actual signatures; dataset `interface_id` values
  name those exports.
- Do not expose private helpers, validators, fixture code, test entrypoints, or generic
  `dispatch`/`run` methods just to make coverage convenient. The contract adapter calls the
  real public operation and serializes its result.
- Keep production implementation under `src/` and harnesses, fixtures, and validators under
  `tests/`. `implementation.sources` selects production files only. Do not add root-level
  re-export shims.
- Keep transport contracts focused on parsing, serialization, protocol validation, and error
  mapping. Delegate product behavior to a domain API that non-transport consumers can call.
- Use normal language visibility: Rust public exports, Python documented non-underscored
  exports and `__all__` where helpful, and intentional JavaScript exports/package subpaths.
- Keep public JSON shapes stable and caller-oriented. Do not mirror internal object models
  unless consumers need those fields at the boundary.

Use `show-interface-map` when readers need to see contract relationships. `tree` shows nested
manifest topology; `class` shows declared interfaces. Neither infers runtime calls from source.
When changing Open Contract itself, read that repository's `AGENTS.md` first; its bootstrap
contracts may have explicit internal-layout exceptions.

## Compose contracts through `nested_contracts`

When a contract relies on another contract's public behavior, declare the child manifest in
`nested_contracts`. Do not treat the child's implementation files as ordinary source
dependencies or reimplement its behavior in the parent. The runner executes each nested
contract as its own invocation with its own isolation boundary and includes its result and
coverage in the root report. A source-file reference alone does not run the child's dataset.
Keep the parent limited to the child implementation and interface paths allowed by the
manifest rules; child datasets, tests, setup, and manifest remain child-owned or runner-only.
Use `show-interface-map --format tree` to review the resulting contract topology.

When work creates or changes a public contract interface, show it to the user in both text and
a diagram. Summarize the affected operations, signatures, important inputs, and outputs in
text. Generate a `class` view from the affected manifest with `show-interface-map`, and include
the Mermaid diagram in the completion report; do not make the user open a file to discover the
interface. Use `tree` as well only when the changed nesting topology matters.

From the Open Contract repository root, the diagram command is:

```sh
cargo run --manifest-path runner/rust/Cargo.toml -- \
  show-interface-map /path/to/affected/open-contract.yaml --format class
```

## Read Open Contract's current rules first

Before editing a manifest or dataset, read the Open Contract README and the current versioned
manifest, dataset, and coverage schemas from the checkout used by the project. Those define
supported fields and runner behavior. Do not copy older patterns over current schema rules.

## Give every dataset an explicit value schema

For every dataset file, add a package-relative `schema` path to its manifest entry and create
the corresponding schema file before filling out the cases. Do not rely on the runner being
able to parse a dataset without this contract-specific schema. The runner's generic
`dataset.v1.schema.json` checks the outer `{version, cases}` format; it does not define the
contract's call values.

The contract-specific value schema describes `input` and `expected` for each public call. Make
required fields, types, enums, nested objects, and arrays explicit. Describe the valid shape of
negative test inputs too: permit intentionally invalid application values where the public API
accepts them for testing, while keeping the surrounding value shape precise. The schema does
not choose an interface, select behavior, or replace each case's `expected` value or
`predicate`. A case's `fixture` ID is separate metadata and does not go in the value schema. If
a fixture needs parameters, put them in `input` and include them in the input schema. Share one
schema across datasets only when their input and expected-value shapes are intentionally the
same; otherwise give each dataset its own schema.

```yaml
# open-contract.yaml
datasets:
  - path: datasets/create-page.json
    schema: schemas/create-page-values.yaml
```

```yaml
# schemas/create-page-values.yaml
input:
  type: object
  required: [slug, title]
  fields:
    slug: string
    title: string
expected:
  type: object
  required: [created]
  fields:
    created: boolean
    error_code: string
```

Keep each dataset focused on a useful behavioral dimension, such as ordinary use, failure
recovery, authorization, expiry, or transport compatibility. Split for reader clarity, not
arbitrary size or source-file layout.

A dataset has a root `cases` list. A case is one public call or an ordered sequence of steps;
adjacent `parallel: true` steps form a concurrent group. `input` is passed unchanged to the
adapter, and `expected` or `predicate` describes observable behavior. Assert expected errors
explicitly. Every dataset in the manifest executes together and contributes to one coverage
union; separate dataset files are organizational groupings, not separate coverage gates.

## Fixtures: prepare conditions, then call the public API

Use a dataset `fixture` ID when setup must arrange state that is not itself a public call
argument: for example, a controlled dependency response, cached file, environment, clock, or
filesystem condition. Fixture setup runs before the public operation and receives the case or
step input as context. Put fixture parameters in `input` and describe them in the dataset
schema. A call fixture runs for that call, a step fixture for that step, and a sequence fixture
once before the sequence.

Fixtures may prepare external state; they must not call the operation under test, change its
input, fabricate its output, or patch the implementation branch being measured. The generic
runner does not fan one case out into multiple calls. Use a distinct case or sequence step for
each independently asserted behavior. Keep the wrapper as a thin adapter from `interface_id`
and unchanged input to the declared production export.

This invented website example shows the shape only. Use the actual public operation and
input/output names from the contract being changed; do not add an operation to match it:

```json
{
  "id": "duplicate-page-slug-is-rejected",
  "input": {
    "slug": "about",
    "title": "About us"
  },
  "fixture": "another-page-already-uses-about-slug",
  "interface_id": "create_page",
  "expected": {
    "created": false,
    "error_code": "slug_already_exists"
  }
}
```

The fixture prepares the backing store with a page that already owns the requested slug; the
adapter then calls the real `create_page` operation and checks the caller-visible result.

## Isolation and filesystem scope

Keep manifests backend-agnostic: they declare logical file access, not an isolation backend.
For runner invocations, use the default `auto` selection unless a documented platform or
security requirement calls for an explicit supported backend. Do not select `none` or weaken
isolation to make a contract pass; fix the declared paths, runtime resources, or contract setup
instead. Use `none` only for trusted runner debugging, never as the contract's normal check.

Manifest filesystem grants are part of the security boundary. Declare only paths the isolated
command genuinely opens or paths required by runner rules. Keep grants narrow; never grant
whole project trees “just in case.” Dataset files and dataset schemas are runner-owned and
must not be exposed to the isolated command. Do not grant interface files solely because the
runner reads them before isolation. Keep write grants to the actual output and temporary paths.

Treat an `implementation.sources` list that covers a large unrelated codebase as a scope
warning. Split independently meaningful public capabilities rather than building one broad
contract. A one-function wrapper is also a scope warning; do not create a contract for an
unimportant boundary.

## Coverage workflow

Declare the measured production code in `implementation.sources`. Set at most one top-level
`minimum_coverage_percent`; if project policy requires 100%, set it to `100`. The same threshold
applies to each native metric the adapter measures. Report unavailable metrics as unavailable;
do not infer them from another metric or represent them as zero.

Every direct call and sequence step needs its own matching, nonzero 32-character lowercase
hexadecimal `coverage_fingerprint`. A fingerprint pins source covered by that case; it is not
a threshold and does not replace coverage union enforcement.

When a contract misses coverage:

1. Run the manifest with its normal isolation and inspect the native report for exact
   uncovered production lines and branch counts. Trace each gap to its guarding condition.
2. Decide whether the condition is a meaningful public outcome. If it is, add a dataset case
   that reaches it through the declared public operation. Put caller input and assertions in
   the dataset; use a fixture only to arrange external state or deterministic dependency
   behavior. If callers cannot reach it through the declared interface, reconsider the
   boundary instead of exposing an internal helper.
3. Rerun the manifest and confirm that the intended lines and branches are covered, the
   expected result matches, and the shared threshold passes across all datasets.
4. Review the runner's observed coverage, then update affected fingerprints. Run the manifest
   again with fingerprint checking enabled. A disabled-fingerprint run is diagnostic only,
   not a passing contract check.

Do not add standalone unit tests to cover production branches that belong in the Open Contract
datasets. Harness code is not production coverage: keep fixtures, adapters, and validators
focused on setup and observation rather than adding cases to score coverage for them. If a
branch depends on a server refusal, disk failure, expiry, or other environmental condition,
prepare that condition deterministically and assert the result through the public operation.

Use manifest `supplemental_tests` only for the rare behavior that the public interface truly
cannot expose. First make the dataset the primary coverage source and run it independently; the
runner executes supplemental tests only after dataset line coverage reaches 90%. Document why a
public dataset call cannot reach the behavior and name the exact helper behavior or branches the
supplemental test checks. Keep setup and calls in the supplemental test path, not in dataset
validators, and declare each test file in `filesystem.read` when required. Supplemental results
and coverage are reported separately: they do not raise dataset coverage, satisfy its threshold,
or change dataset fingerprints. Never use supplemental tests to compensate for a missing
meaningful public case or to make the contract's dataset coverage pass.

Keep reports useful: preserve contract and dataset identity, native metric names and counts,
threshold outcomes, per-file coverage, uncovered lines, and the native report when available.
Do not collapse results to one generic percentage.

When reporting a completed contract implementation, name the public production operations and
briefly explain how consumers call them, including important inputs, outputs, and behavior.

## Review checklist

- [ ] Current Open Contract schemas accept the manifest, dataset, and value schemas.
- [ ] Every manifest dataset entry names a contract-specific value schema covering its input
      and expected result shapes.
- [ ] Public interface entries are real production exports with caller-facing behavior.
- [ ] Cases call the public boundary and assert observable results or errors.
- [ ] Fixtures prepare conditions before calls without replacing input or output.
- [ ] Contract dependencies are declared through `nested_contracts` and run in their own
      isolation boundaries.
- [ ] Checks use runner-selected `auto` isolation unless a documented backend requirement says
      otherwise; normal contract checks do not use `none`.
- [ ] `implementation.sources` contains production code only; test and dataset files stay out.
- [ ] Filesystem grants are narrow, and runner-owned datasets remain inaccessible to the command.
- [ ] Datasets have useful behavioral groupings and execute together for coverage union.
- [ ] Every available native metric meets the shared threshold; unavailable metrics stay
      unavailable.
- [ ] Any supplemental tests have a documented public-boundary gap and their results and
      coverage remain separate from dataset coverage.
- [ ] Fingerprints match observed case coverage, and the normal fingerprint-enforced run passes.
