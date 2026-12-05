# ux-valio repo map: OVERVIEW

<!-- mapped: a2f6fab | paths: pyproject.toml, README.md, ux_valio/__init__.py -->
## Purpose

- Dataclass field-default validation via data descriptors; greenfield reimplementation of the frozen `valio` reference (pyproject.toml:8, AGENTS.md:53).
- Taught shape: `field: T = SomeValidator(...)` (AGENTS.md:6, ux_valio/validators/facade.py:116-118).
- Public surface: one explicit `__all__` of ~105 names (ux_valio/__init__.py:125-233); version `0.2.0` (ux_valio/__init__.py:123, pyproject.toml:7).
- All identity checks are stdlib, no network (AGENTS.md:395, ux_valio/facades/named/__init__.py:35-37).

<!-- mapped: a2f6fab | paths: pyproject.toml, native/pyproject.toml, native/Cargo.toml -->
## Stack

| Piece | Detail | Cite |
|---|---|---|
| Python | `>=3.14`, hatchling wheel of `ux_valio` | pyproject.toml:1-3, pyproject.toml:11, pyproject.toml:34-35 |
| Optional extras | `phonenumbers>=9.0.0`, `docs` (mkdocs), `native` = `ux-valio-native` (unpinned) | pyproject.toml:26-32 |
| Native wheel | maturin `>=1.7,<2`, module `ux_valio_native` | native/pyproject.toml:1-3, native/pyproject.toml:21-23 |
| Rust crate | edition 2021, rust 1.83, `pyo3 0.29.2` (`extension-module`), cdylib | native/Cargo.toml:4-15 |
| Typing | mypy with in-repo plugin `ux_valio.mypy_plugin` | pyproject.toml:42-48, ux_valio/mypy_plugin.py:44-45 |
| Layer guard | custom `scripts/codemap.py` reading `[tool.codemap.layers]` / `layer_rules` (no import-linter) | pyproject.toml:90-168, scripts/codemap.py:1017-1045, scripts/codemap.py:1690-1703 |
| Lint | none configured (no ruff/flake8/clippy job) | .github/workflows/tests.yml:16-23 |

<!-- mapped: a2f6fab | paths: ux_valio/__init__.py, ux_valio/mypy_plugin.py, benches/*.py, scripts/codemap.py -->
## Entry points

- Library import: `from ux_valio import ...` (ux_valio/__init__.py:9-121).
- mypy plugin entry `plugin(version)` (ux_valio/mypy_plugin.py:44-45), registered at pyproject.toml:44.
- Native module `ux_valio_native` (`#[pymodule]`) (native/src/lib.rs:311-312); loaded lazily by `_load_native` (ux_valio/validators/_native.py:88-103).
- Tooling scripts: `scripts/codemap.py` `main` (scripts/codemap.py:1905); `benches/measure_host_peer.py` (AGENTS.md:58-59).
- No console scripts / CLI in pyproject (pyproject.toml:5-32).

<!-- mapped: a2f6fab | paths: .github/workflows/tests.yml, pyproject.toml, native/pyproject.toml, README.md, AGENTS.md, docs/explanation/host-peer-plan.md -->
## Build / test / lint commands

No Makefile in repo. CI is one job, ubuntu-latest, py3.14 (.github/workflows/tests.yml:8-15).

| Step | Command | Cite |
|---|---|---|
| Install dev | `python -m pip install -e ".[dev]"` | .github/workflows/tests.yml:17 |
| Code map + layer check | `python scripts/codemap.py --check` (exit 1 on stale shards / layer violation) | .github/workflows/tests.yml:19, scripts/codemap.py:8 |
| Tests | `python -m pytest` (testpaths `tests`, `-q`) | .github/workflows/tests.yml:21, pyproject.toml:37-40 |
| Typecheck | `python -m mypy ux_valio` | .github/workflows/tests.yml:23 |
| Native build (local) | `pip install -e . ; pip install -e ./native` (needs rustc) | pyproject.toml:31, README.md:30 |
| Native build (bench path) | `python -m pip install maturin` then `maturin develop --release` | docs/explanation/host-peer-plan.md:807 |
| Native bench | `python benches/measure_host_peer.py` (`--ci` skips without Rust) | AGENTS.md:58-59 |
| Docs | `mkdocs serve` with `ux-valio[docs]` | AGENTS.md:4, pyproject.toml:29 |
| Rust unit tests | `#[cfg(test)]` exists (native/src/ip.rs:161) but no `cargo test` wired anywhere | .github/workflows/tests.yml:16-23 |

CI never builds `native/`, so every `@needs_native` test is skipped there (tests/native_support.py:50-53).

<!-- mapped: a2f6fab | paths: ux_valio/**/*.py, native/src/*.rs -->
## Module list

| Module | One line | Cite |
|---|---|---|
| `ux_valio/facades/__init__.py` | re-export barrel of typed + named facades | ux_valio/facades/__init__.py:10 |
| `ux_valio/errors.py` | `ValidationErrors` + `run_steps` / `raise_collected` collect loop (layer 0) | ux_valio/errors.py:15-57 |
| `ux_valio/descriptor.py` | `Property` store descriptor, `_Opts` specified-theory, `is_subclass_of` | ux_valio/descriptor.py:142, ux_valio/descriptor.py:286, ux_valio/descriptor.py:355 |
| `ux_valio/pattern/` | `Pattern` / `PatternType` algebra, atoms, lookarounds, `SetOf` | ux_valio/pattern/__init__.py:23-41 |
| `validators/base.py` | `ValidateProperty`, `AllOf` / `AnyOf`, `&` / `\|` | ux_valio/validators/base.py:75, ux_valio/validators/base.py:191-199, ux_valio/validators/base.py:344-406 |
| `validators/hooks.py` | `HookHost`: hang registries, phase mask, sealed `_closed[owner]` lists | ux_valio/validators/hooks.py:135, ux_valio/validators/hooks.py:311-340 |
| `validators/async_bridge.py` | nest-safe worker for async processors, task pool, `wait_tasks` | ux_valio/validators/async_bridge.py:24-145 |
| `validators/leaves.py` | Type/Required/Pattern/Reassign/Multiple/Choice leaves, `is_instance_of`, TypedDict walk | ux_valio/validators/leaves.py:147, ux_valio/validators/leaves.py:256, ux_valio/validators/leaves.py:310-508 |
| `validators/length.py` / `value.py` / `bounds.py` | length and value bound leaves + presence helpers | ux_valio/validators/length.py:52, ux_valio/validators/value.py:80, ux_valio/validators/bounds.py:9-30 |
| `validators/facade.py` | `Validator` (ordered `ValidationPath`, straight-line native set) | ux_valio/validators/facade.py:33, ux_valio/validators/facade.py:110 |
| `validators/_native.py` | bind-time native plan selection (`_FAMILY_DOORS`) and host bridges | ux_valio/validators/_native.py:896-953 |
| `facades/typed.py` | primitives: Integer/String/Boolean/Float/Decimal/Bytes/Date/DateTime/UUID/Path/IPv4/IPv6/IPAddress/Enum/IntegerEnum/StringEnum | ux_valio/facades/typed.py:24-362 |
| `facades/named/india/` | Aadhaar, PAN, VoterId, Passport (kyc); GSTIN, HSN (gst); TAN, CIN, Udyam, DIN, LLPIN, FSSAI (registry); IFSC, UPI (bank); PIN, state (postal) | ux_valio/facades/named/india/kyc.py:40, ux_valio/facades/named/india/gst.py:22, ux_valio/facades/named/india/registry.py:19, ux_valio/facades/named/india/bank.py:19, ux_valio/facades/named/india/postal.py:28 |
| `facades/named/us/` | SSN, ITIN, EIN (kyc); ABA (bank); CUSIP (market); ZIP, state (postal) | ux_valio/facades/named/us/kyc.py:23-79, ux_valio/facades/named/us/bank.py:18, ux_valio/facades/named/us/market.py:19, ux_valio/facades/named/us/postal.py:18 |
| `facades/named/uk/`, `canada/`, `mexico/` | NINO, postcode, sort code; SIN, postal; CLABE, RFC | ux_valio/facades/named/uk/kyc.py:22, ux_valio/facades/named/canada/kyc.py:16, ux_valio/facades/named/mexico/bank.py:19, ux_valio/facades/named/mexico/kyc.py:22 |
| `facades/named/finance/` | IBAN, BIC (rail); ISIN, LEI (market); PaymentCard, CardExpiry (card); ISO 4217 (currency) | ux_valio/facades/named/finance/rail.py:37, ux_valio/facades/named/finance/market.py:19, ux_valio/facades/named/finance/card.py:40, ux_valio/facades/named/finance/currency.py:32 |
| `facades/named/catalog.py`, `contact.py`, `device.py`, `portal.py`, `expiry.py` | ISBN/EAN/GTIN/VIN/ISSN; Email/Phone/URL/Hostname; IMEI/MAC; Slug/Country/Timezone/ULID/Locale/SemVer; wall-clock Expiry | ux_valio/facades/named/catalog.py:16-182, ux_valio/facades/named/contact.py:33-148, ux_valio/facades/named/device.py:15-59, ux_valio/facades/named/portal.py:21-208, ux_valio/facades/named/expiry.py:14 |
| `ux_valio/mypy_plugin.py` | constructor of any `ValidateProperty` subclass returns `Any` to mypy | ux_valio/mypy_plugin.py:20-41 |
| `native/src/lib.rs` | PyO3 module: 13 `compile_*` / `apply_*` pairs, cached stdlib type extractors | native/src/lib.rs:311-885 |
| `native/src/plan.rs`, `bound.rs`, `length.rs`, `ip.rs` | `Plan` / `FailKind` pyclasses; bound, length and IP string checks | native/src/plan.rs:21, native/src/plan.rs:105, native/src/bound.rs:42-107, native/src/ip.rs:14-159 |

<!-- mapped: a2f6fab | paths: AGENTS.md, docs/explanation/*.md -->
## Laws (AGENTS.md; no docs/adr directory exists, nearest is docs/explanation/choices.md)

- Lower layers never import higher; `descriptor` imports only `errors`; `validators` never imports `facades` (AGENTS.md:8-21).
- Named domain modules never import each other; `typed` never imports `named` (AGENTS.md:26-38); enforced by `layer_rules` (pyproject.toml:137-168).
- Construction is `Any` to type checkers; no per-type mixin (AGENTS.md:39-41, ux_valio/validators/base.py:87-88).
- Native apply is not a second door; Python owns descriptor, hooks, store; stdlib apply is default without the extra (AGENTS.md:56-59, AGENTS.md:241-242).
- `_native.py` stays one file, one `_FamilyDoor` row per family, no `apply_native_*` shells (AGENTS.md:199-233).
- No `asyncio.run` in `__set__`; nested loops use the nest-safe worker only (AGENTS.md:245-246).
- No `pre_set` processor bag (AGENTS.md:247).
- KEEP list: falsy assigned values kept, `default=[]` shared, `collect_all` default True, `debug` default True, `debug=False` swallows, logger OFF by default (AGENTS.md:248-300).
- Annotation is a store invariant re-checked after `post_validate` (AGENTS.md:341-348).
- Slots-only owners TypeError at bind; `@dataclass(slots=True)` unsupported (AGENTS.md:349-355).
- `__version__` must match pyproject (AGENTS.md:358).
- Naming: keep valio public names, verb-named private helpers, list of retired aliases that must not return (AGENTS.md:431-541).

<!-- mapped: a2f6fab | paths: ux_valio/**/*.py, native/src/*.rs -->
## ARCHITECTURE

```text
 class body:  name: str = EmailValidator()          (facade = field default)
                     |
                     v  __set_name__ (bind)
 +-----------------------------------------------------------------+
 | descriptor.Property  (store)                                    |
 |  _Opts specified-theory, owner-annotation bind, slots guard,    |
 |  __set__/__get__/__delete__, debug swallow, errors list         |
 +-----------------------------------------------------------------+
                     | subclass
                     v
 +-----------------------------------------------------------------+
 | validators.base.ValidateProperty (+ hooks.HookHost)             |
 |  _run_pre_set = pre_validate -> validate -> post_validate       |
 |  sealed _closed[owner] hang lists, AllOf / AnyOf via & / |      |
 |  async_bridge: nest-safe worker + task pool                     |
 +-----------------------------------------------------------------+
                     | subclass
                     v
 +-----------------------------------------------------------------+
 | validators.facade.Validator                                     |
 |  ValidationPath(units) -> leaves (type, required, PATTERN,      |
 |  multiple, length, value, choice) -> custom -> named extra      |
 +---------------------------+-------------------------------------+
        | pattern=           |  bind_native_plan (once, at construct/bind)
        v                    v
 +----------------+   +--------------------------------------------+
 | pattern/       |   | validators._native  _FAMILY_DOORS          |
 | Pattern algebra|   |  closed family? and ux_valio_native import?|
 | -> re.findall  |   |  yes: compile_* once, _run_closed -> apply_*|
 +----------------+   |  no / ImportError: host _active_units path |
                      +-------------------+------------------------+
                                          | PyO3 FFI
                                          v
                      +--------------------------------------------+
                      | native/ (Rust): Plan, BoundUnit,           |
                      |  LengthUnit, member sets, IP parser        |
                      +--------------------------------------------+
                     ^
                     | subclass Validator / StringValidator
 +-----------------------------------------------------------------+
 | facades.typed (primitives)  ->  facades.named.* (identities:    |
 |  _pre_validate normalise + _validate_named_facade checksum)     |
 +-----------------------------------------------------------------+
```

- Store: `Property.__set__` applies default, runs `_run_pre_set`, stores on `instance.__dict__`, runs post-set (ux_valio/descriptor.py:597-614).
- Validate: `ValidateProperty._run_pre_set` (ux_valio/validators/base.py:109-124); `Validator.validate` runs specified path, custom validators, named extra under `run_steps` (ux_valio/validators/facade.py:289-298).
- Pattern: `PatternValidator._validate_pattern` uses `findall` on a cached `re.Pattern` (ux_valio/validators/leaves.py:343-387).
- Native fallback: `bind_native_plan` walks `_FAMILY_DOORS`; no module or unclosed path clears to host (ux_valio/validators/_native.py:926-953); `_apply_specified_path` picks native or host (ux_valio/validators/facade.py:280-287).
- Straight line: stock facades with a native run and no set-phase hang skip the pipeline entirely (ux_valio/validators/facade.py:206-233).
- Facades: typed primitives subclass `Validator[T]` (ux_valio/facades/typed.py:24-95); named facades subclass `StringValidator` except `ExpiryValidator` (ux_valio/facades/named/__init__.py:26-27, ux_valio/facades/named/expiry.py:14).
