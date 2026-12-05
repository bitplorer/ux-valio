# ux-valio repo map: RISKS

<!-- mapped: a2f6fab | paths: ux_valio/**/*.py, native/src/*.rs, tests/*.py, .github/workflows/tests.yml, pyproject.toml -->
## Ranked risks

| # | Sev | Risk | Evidence |
|---|---|---|---|
| 1 | High | **ReDoS / CPU DoS in `EmailValidator`.** Default pattern has nested overlapping quantifiers in the domain part and is run with `findall` (scans every start offset) before the fullmatch extra; no default length cap. Measured with stdlib `re` on py3.14: 2,000 chars ~0.08 s, 4,000 chars ~0.8-1.3 s (super-linear), inputs like `"a@" + "a"*n + "!"`. | ux_valio/facades/named/contact.py:19-30, ux_valio/facades/named/contact.py:45-46, ux_valio/validators/leaves.py:385 |
| 2 | High | **`TimezoneValidator` rejects every value on Windows (and slim containers) without `tzdata`.** `available_timezones()` returned 0 keys on this Windows host; `tzdata` is not a dependency or extra; result is `@cache`d per process, so a later install is not seen. | ux_valio/facades/named/portal.py:91-116, pyproject.toml:26-32 |
| 3 | High | **Native/host parity is not tested in CI.** CI installs only `.[dev]`; about 186 of 232 test functions in `tests/test_native_*.py` carry `@needs_native` and skip; Rust `#[cfg(test)]` never runs. Divergence impact: IP is a hand-written parser mirroring `ipaddress`; if Rust accepts what stdlib rejects, the host extra is skipped (silent accept); if Rust rejects what stdlib accepts, user gets `RuntimeError`. Native path also skips the store re-checks when the value is unchanged. | .github/workflows/tests.yml:16-23, tests/native_support.py:50-53, native/src/ip.rs:27-159, ux_valio/facades/typed.py:240-249, ux_valio/validators/_native.py:310-319, ux_valio/validators/base.py:116-121 |
| 4 | High | **Native extra unpinned, no version handshake.** `native = ["ux-valio-native"]` has no `==0.2.0`; `_select` does `getattr(native, "compile_*")` outside any try, so an older wheel missing a family raises `AttributeError` from `Validator.__init__` / `__set_name__`, i.e. class definition fails for every field of that family. | pyproject.toml:32, ux_valio/validators/_native.py:450-461, ux_valio/validators/_native.py:942-949 |
| 5 | Med | **Fail-open paths.** (a) `debug=False` swallows: invalid assignment is dropped, old value stays, `__get__` of an unset field returns `None`. (b) TypedDict per-key validators silently skipped when `get_type_hints` raises. (c) `pattern=` is substring `findall` (anchorless patterns accept junk) and `EndsWith` emits `$`, which matches before a trailing `\n` (`re.findall(r'^abc$', 'abc\n')` -> match). (d) Digit facades strip all non-digits and use `\d` / `isdigit`, so `"abc856-45-6789xyz"` and Arabic-Indic digits pass (`re.fullmatch(r'(?!00)\d{9}', '١'*9)` -> match). (e) `URLValidator` accepts any scheme with a netloc (e.g. `javascript://...`). | ux_valio/descriptor.py:445-448, ux_valio/descriptor.py:613-614, ux_valio/descriptor.py:638-641, ux_valio/validators/leaves.py:274-277, ux_valio/validators/leaves.py:385, ux_valio/pattern/_atoms.py:84-92, ux_valio/facades/named/us/kyc.py:16-42, ux_valio/facades/named/india/gst.py:61-82, ux_valio/facades/typed.py:98-99, ux_valio/facades/named/contact.py:139-141 |
| 6 | Med | **Per-descriptor shared mutable state (thread / request bleed).** One descriptor serves every instance of the class: `self.errors` list is shared across instances and threads, cleared on any success, grows without bound under `debug=False` with repeated failures, and is appended from task-pool threads. `ReassignValidator` keys counts by `id(obj)`; non-weakrefable owners (plain `dict` for TypedDict) are never dropped, so id reuse after GC can raise a false "assigned only once" and the dict leaks. `_owner` is rewritten on every class attribute access. | ux_valio/descriptor.py:398, ux_valio/descriptor.py:438-443, ux_valio/descriptor.py:608, ux_valio/descriptor.py:626-628, ux_valio/validators/async_bridge.py:117-125, ux_valio/validators/leaves.py:404-443 |
| 7 | Med | **Process-held executors and globals (multi-worker).** Nest-safe pool has one worker for the whole process and the caller blocks on `.result()`, so an async `pre_validate` assigned inside a running event loop blocks that loop and serialises all such work process-wide. Task pool is unbounded-queue fire-and-forget; `atexit` shutdown uses `wait=False`, so pending `task_post_set` work (e.g. emails) is dropped on worker recycle; executors created before an `os.fork` are unusable in the child (plausible, untested). | ux_valio/validators/async_bridge.py:23-37, ux_valio/validators/async_bridge.py:51-79, ux_valio/validators/async_bridge.py:128-132 |
| 8 | Med | **Global registries mutate user classes.** `_TRACKED_FIELDS` / `_ARMED_OWNERS` are module-level; binding a field replaces the owner's `__init_subclass__` with a wrapper classmethod. Interacts with frameworks that also hook `__init_subclass__`. | ux_valio/validators/hooks.py:68-132 |
| 9 | Med | **OS portability of the test suite.** CI is ubuntu-only. Tests call `Path.read_text()` with no encoding while UTF-8 mode is off on 3.14 Windows (`sys.flags.utf8_mode == 0` here); README/AGENTS/docs and some sources contain non-ASCII (e.g. arrows, intersection signs, `Ñ`), so Windows runs can mis-decode or raise. | .github/workflows/tests.yml:10, tests/test_readme_shape.py:141-143, tests/test_readme_shape.py:201, tests/test_product_surface.py:33, tests/native_support.py:15, tests/native_support.py:39 |
| 10 | Low | **Wall-clock / filesystem nondeterminism.** `ExpiryValidator` compares against `datetime.now(tz=parsed.tzinfo)`: naive bounds use the server's local zone, so workers in different TZs disagree; `expire_on` uses that local date. `PathValidator(path_exists=True)` is a TOCTOU check and OS-dependent. | ux_valio/facades/named/expiry.py:93-109, ux_valio/facades/typed.py:214-217 |
| 11 | Low | **Values in error text / error logs.** Several messages embed the raw value (reassign, choice, IP, coerce), and `_record_error` logs `str(err)` at error level when a logger is set; risky for PII fields composed with those units. | ux_valio/validators/leaves.py:439-443, ux_valio/validators/leaves.py:497-505, ux_valio/facades/typed.py:229-237, ux_valio/validators/facade.py:272-278, ux_valio/descriptor.py:438-443 |
| 12 | Low | **Typing hole by design.** mypy plugin makes every `ValidateProperty` subclass constructor return `Any`; module itself is `ignore_errors`. | ux_valio/mypy_plugin.py:21-41, pyproject.toml:50-52 |

<!-- mapped: a2f6fab | paths: ux_valio/validators/*.py, ux_valio/facades/**/*.py, native/src/*.rs -->
## Native vs pure-Python divergence detail

| Area | Host | Native | Cite |
|---|---|---|---|
| Selection | always available | only when module importable and path is exactly one closed family (`_active_units` equality) | ux_valio/validators/_native.py:127-189, ux_valio/validators/_native.py:926-953 |
| Set path | full `_run_pre_set` pipeline | straight line skips pipeline when eligible; falls back to host on any exception | ux_valio/validators/facade.py:206-233 |
| Store re-check | type + named extra re-run | skipped when value object unchanged | ux_valio/validators/base.py:116-124 |
| Integer / Float | Python compare | i64 / f64 IEEE compare; overflow bridges to host; int bounds on Float stay host | native/src/bound.rs:42-107, ux_valio/validators/_native.py:490-513 |
| String length | `len(str)` | `chars().count()`; lone surrogate -> UnicodeError bridge to host | native/src/lib.rs:24-33, ux_valio/validators/_native.py:520-528 |
| IP | `ipaddress` parsers | own parser; host extra skipped via contextvar | native/src/ip.rs:14-159, ux_valio/facades/typed.py:223-270 |
| Date | named extra rejects `datetime` | extract accepts `datetime` (subclass); extra still runs because DateValidator is not straight-eligible | ux_valio/validators/_native.py:716-735, ux_valio/facades/typed.py:141-146, ux_valio/validators/facade.py:200-204 |
| Error wording | leaf messages | `FailKind` mapped back to the same text; unknown kind -> `RuntimeError` | ux_valio/validators/_native.py:256-323 |

<!-- mapped: a2f6fab | paths: ux_valio/**/*.py, native/src/*.rs, ux_valio/facades/named/portal.py, ux_valio/validators/*.py -->
## Per-process in-memory state (multi-worker relevance)

| State | Scope | Cite | Note |
|---|---|---|---|
| `_native_mod`, `_probed` | module global | ux_valio/validators/_native.py:84-103 | each worker probes once; workers with different envs can run different code paths |
| `_matches_annotation`, `_validate_typed_dict_fn` | module global | ux_valio/validators/base.py:27-40 | set at import, benign |
| `_TRACKED_FIELDS`, `_ARMED_OWNERS` | module global weak maps | ux_valio/validators/hooks.py:68-71 | hook registration is per process, import-time only safe |
| `_NEST_SAFE_EXECUTOR`, `_TASK_EXECUTOR`, `_outstanding`, `_nest_safe_worker_ident` | module global | ux_valio/validators/async_bridge.py:24-38 | not fork-safe; tasks lost at exit |
| `_zones()` `@functools.cache` | module global | ux_valio/facades/named/portal.py:91-94 | tz db frozen at first use |
| PyO3 `PyOnceLock` type caches | extension static | native/src/lib.rs:61-69, native/src/lib.rs:99-201 | per interpreter, benign |
| `Property.errors`, `_owner` | per descriptor (shared by all instances) | ux_valio/descriptor.py:398-400 | see risk 6 |
| `_assignment_counts` / `_assignment_alive` | per descriptor, keyed by `id()` | ux_valio/validators/leaves.py:400-433, ux_valio/validators/facade.py:169-170 | see risk 6 |
| `_closed`, `_processors`, `_tasks`, `_phase_mask` | per descriptor | ux_valio/validators/hooks.py:234-251 | registering hooks after workers start only affects that process |
| `_pattern_compiled` / `_pattern_source` | per descriptor regex cache | ux_valio/validators/leaves.py:343-357 | two non-atomic writes; benign because source is fixed |
| `_IP_EXTRA_SKIP` | `ContextVar` | ux_valio/facades/typed.py:223-226 | thread/async safe |

<!-- mapped: a2f6fab | paths: tests/*.py, .github/workflows/tests.yml -->
## Untested areas

- Large / adversarial input for any regex facade (no ReDoS or length test; see risk 1) (tests/test_pattern_findall.py, tests/test_typed_facades.py).
- Timezone on a host without tz database (tests/test_saas_commerce_facades.py only runs on ubuntu CI, .github/workflows/tests.yml:10).
- Native path in CI and `cargo test` (risk 3).
- Concurrency: one smoke test with 16 threads on a bound integer field (tests/test_real_world_use.py:120-140); nothing for shared `errors`, reassign under threads, fork, or multi-process.
- Native wheel version skew (risk 4).
- `debug=False` error-list growth (ux_valio/descriptor.py:438-448).

<!-- mapped: a2f6fab | paths: ux_valio/**/*.py, tests/*.py, native/src/*.rs, scripts/*.py, benches/*.py -->
## Dead code / TODO

- `HookHost._hooks_hung` is written but never read (ux_valio/validators/hooks.py:248, ux_valio/validators/hooks.py:355); the phase mask replaced it (ux_valio/validators/hooks.py:526-530).
- Lazy fallback imports in `_annotation_accepts` / `_run_typed_dict_check` are effectively unreachable once `leaves` is imported by the package (ux_valio/validators/base.py:49-52, ux_valio/validators/base.py:66-71, ux_valio/validators/leaves.py:511-512); kept by AGENTS.md:322-325.
- `getattr(typing, ...)` guards for `Required` / `NotRequired` / `ReadOnly` / `TypeAliasType` are always present on the 3.14 floor (ux_valio/validators/leaves.py:32-41); likewise version skips in tests (tests/test_typed_dict_schema.py:76, tests/test_generics_honesty.py:340).
- TODO / FIXME / XXX / HACK markers: none in ux_valio/, native/src/, tests/, scripts/, benches/ (the only `XXX` hits are ISO 4217 data and an IFSC shape example: ux_valio/facades/named/finance/currency.py:27, ux_valio/facades/named/india/bank.py:26).

<!-- mapped: a2f6fab | paths: AGENTS.md, CHANGELOG.md, README.md, docs/**/*.md, pyproject.toml -->
## Doc / code drift

| Doc claim | Code reality | Cite |
|---|---|---|
| CHANGELOG names `_hooks_hung` as the no-op flag | flag is dead; `_phase_mask` gates | CHANGELOG.md:464, ux_valio/validators/hooks.py:526-530 |
| Layering is described as import-linter-style layers | enforced by in-repo `scripts/codemap.py --check` from `[tool.codemap.layer_rules]`; no import-linter config | pyproject.toml:132-168, scripts/codemap.py:1690-1703 |
| pyproject comment "Published: pip install ux-valio[native]" | no workflow builds or publishes `native/`; only `tests.yml` exists | pyproject.toml:30-32, .github/workflows/tests.yml:1-23 |
| `TimezoneValidator` documented as `available_timezones()` membership | no note that Windows needs `tzdata` | docs/reference/named.md:120, ux_valio/facades/named/portal.py:91-94 |
| Named facades "strip print grouping" / "fail-closed" | digit facades strip every non-digit character | ux_valio/facades/named/__init__.py:28-34, ux_valio/facades/named/us/kyc.py:39-42 |
| `EmailValidator` "addr-spec identity" | local part is lowercased before storage (RFC local parts are case-sensitive) | ux_valio/facades/named/contact.py:34-51 |
| Pattern docs say `findall` substring (consistent) | `EndsWith` `$` newline nuance undocumented | ux_valio/pattern/__init__.py:5, ux_valio/pattern/_atoms.py:84-92 |
