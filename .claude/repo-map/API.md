# ux-valio repo map: API

<!-- mapped: a2f6fab | paths: ux_valio/__init__.py, ux_valio/*/__init__.py, ux_valio/facades/named/**/__init__.py -->
## Public exports (`__all__`)

Root `ux_valio.__all__` (ux_valio/__init__.py:125-233); no star-import barrel (ux_valio/__init__.py:4).

| Group | Names | Defined |
|---|---|---|
| Store / errors / tasks | `Property`, `ValidationErrors`, `wait_tasks`, `__version__` | ux_valio/descriptor.py:355, ux_valio/errors.py:15, ux_valio/validators/async_bridge.py:135, ux_valio/__init__.py:123 |
| Validate door | `ValidateProperty`, `Validator`, `AllOf`, `AnyOf` | ux_valio/validators/base.py:75, ux_valio/validators/facade.py:110, ux_valio/validators/base.py:344, ux_valio/validators/base.py:368 |
| Concern leaves | `TypeValidator`, `RequiredValidator`, `PatternValidator`, `ReassignValidator`, `MultipleValidator`, `ChoiceValidator`, `LengthValidator`, `MinLengthValidator`, `MaxLengthValidator`, `ValueValidator`, `MinValueValidator`, `MaxValueValidator` | ux_valio/validators/__init__.py:21-39 |
| Pattern | `Pattern`, `PatternType`, `Digit`, `Word`, `NonDigit`, `NonWord`, `WhiteSpace`, `NonWhiteSpace`, `WordBoundary`, `StartsWith`, `EndsWith`, `IfPrecededBy`, `IfNotPrecededBy`, `IfFollowedBy`, `IfNotFollowedBy`, `SetOf` | ux_valio/pattern/__init__.py:43-60 |
| Typed facades (16) | Integer, String, Boolean, Float, Decimal, Bytes, Date, DateTime, UUID, Path, IPv4, IPv6, IPAddress, Enum, IntegerEnum, StringEnum (`*Validator`) | ux_valio/facades/typed.py:24-362 |
| Named facades (55) | India 16, US 7, UK 3, Canada 2, Mexico 2, finance 7, catalog 5, contact 4, device 2, portal 6, expiry 1 | ux_valio/facades/named/__init__.py:114-170 |

Sub-package `__all__`s: ux_valio/validators/__init__.py:21, ux_valio/pattern/__init__.py:43, ux_valio/facades/named/__init__.py:114 (re-exported through ux_valio/facades/__init__.py:10).

Constructor kwargs on `Validator`: `default, default_factory, name, doc, required, pattern, reassign, multiple_of, min_value, value, max_value, gt, eq, lt, min_length, length, max_length, in_choice, not_in_choice, debug, logger, collect_all` (ux_valio/validators/facade.py:127-151). Facade-only kwargs: `path_exists` (ux_valio/facades/typed.py:201), `region` (required, ux_valio/facades/named/contact.py:92), `expire_after/expire_on/expire_before` (ux_valio/facades/named/expiry.py:30-35).

Hang decorators on every descriptor: `validator`, `pre_validate`, `post_validate`, `post_set`, `pre_get`, `post_get`, `pre_delete`, `post_delete`, `task_*` (7), static `wait_tasks` (ux_valio/validators/hooks.py:366-508).

<!-- mapped: a2f6fab | paths: ux_valio/**/*.py, native/src/*.rs -->
## Env vars / config / native toggle

- Environment variables read by the library: none (no `os.environ` / `getenv` under `ux_valio/`; only benches/measure_host_peer.py:836 and tests/test_field_default_typing.py:18 copy env).
- Native toggle: presence of importable `ux_valio_native`; probed once per process, `ImportError` means host, any other import error is `RuntimeError` (ux_valio/validators/_native.py:84-103). No flag to force host off/on at runtime; tests use private `_clear_native` (tests/native_support.py:56-60).
- Per-field config is constructor kwargs only (see above); `logger=True` names logger `module.qualname.field` (ux_valio/descriptor.py:420-428).
- Tooling config: `[tool.pytest.ini_options]`, `[tool.mypy]`, `[tool.codemap*]`, `[tool.uv.sources]` (pyproject.toml:37-168).

<!-- mapped: a2f6fab | paths: ux_valio/**/*.py, docs/internals/**, pyproject.toml -->
## File formats

- Runtime reads/writes no files; logger adds no handlers (ux_valio/descriptor.py:55-58). Only filesystem touch is `PathValidator(path_exists=True)` -> `Path.exists()` (ux_valio/facades/typed.py:216-217).
- `zoneinfo.available_timezones()` reads the system tz database or `tzdata` (ux_valio/facades/named/portal.py:91-94).
- Generated code map: JSON shards under `docs/internals/codemap/` + TOML inputs `docs/internals/features.toml`, `docs/internals/domain.toml` (pyproject.toml:61-71).
- `ux_valio/py.typed` marker ships with the wheel (pyproject.toml:17, pyproject.toml:34-35).

<!-- mapped: a2f6fab | paths: ux_valio/**/*.py, native/src/*.rs -->
## Internal call graph (key edges)

| Caller | Callee | Cite |
|---|---|---|
| `Validator.__set__` | `_native_run` (= `_FamilyDoor._run_closed`) or `ValidateProperty.__set__` | ux_valio/validators/facade.py:214-240 |
| `ValidateProperty.__set__` | `HookHost._require_closed`, `Property.__set__` | ux_valio/validators/base.py:95-107 |
| `Property.__set__` | `_run_pre_set`, `_store_on_instance`, `_run_post_set`, `_swallow_or_raise` | ux_valio/descriptor.py:597-614 |
| `ValidateProperty._run_pre_set` | `_pre_validate`, `validate`, `_post_validate`, `_reject_store_*` | ux_valio/validators/base.py:109-124 |
| `Validator.validate` | `errors.run_steps` -> `_apply_specified_path`, `_run_custom_validators`, `_validate_named_facade` | ux_valio/validators/facade.py:289-298 |
| `_apply_specified_path` | `_native.apply_native_bounds` or `ValidationPath.run` | ux_valio/validators/facade.py:280-287 |
| `TypeValidator._validate_type` | `base._annotation_accepts` -> `leaves.is_instance_of`; `_run_typed_dict_check` | ux_valio/validators/base.py:126-141, ux_valio/validators/leaves.py:511-512 |
| `_FamilyDoor._run_closed` | `ux_valio_native.apply_*`; bridges to host leaves; `_raise_native_bound_miss` | ux_valio/validators/_native.py:463-484 |
| `bind_native_plan` | `_load_native`, `door.closed`, `door._select`, `compile_*`, `_recompile_closed_owners` | ux_valio/validators/_native.py:926-953 |
| `HookHost._process_then_tasks` | `invoke_callable` / `spawn_task` (async_bridge) | ux_valio/validators/hooks.py:526-538, ux_valio/validators/hooks.py:457-468 |
| IP facades `validate` | `_run_with_native_ip_extra_skip` (contextvar token) | ux_valio/facades/typed.py:252-270 |
| `EmailValidator._validate_named_facade` | `PatternValidator._compiled_finder` (shared regex cache) | ux_valio/facades/named/contact.py:53-64 |
| `_native.py` -> facades | detects facades by `__module__`/`__qualname__` string, not import (keeps layer rule) | ux_valio/validators/_native.py:560-563, ux_valio/validators/_native.py:804-806 |

<!-- mapped: a2f6fab | paths: pyproject.toml, native/pyproject.toml, native/Cargo.toml, native/Cargo.lock -->
## External dependencies and pins

| Dep | Pin | Scope | Cite |
|---|---|---|---|
| (runtime) | none: stdlib only | core | pyproject.toml:5-24 |
| phonenumbers | `>=9.0.0` | extra `phonenumbers`, dev | pyproject.toml:27-28 |
| ux-valio-native | unpinned | extra `native`; uv path source `native` | pyproject.toml:32, pyproject.toml:58-59 |
| pytest | `>=7` | dev | pyproject.toml:27 |
| mypy | `>=1.8` | dev | pyproject.toml:27 |
| mkdocs / mkdocs-material | `>=1.6` / `>=9` | docs | pyproject.toml:29 |
| hatchling | unpinned | build | pyproject.toml:2 |
| maturin | `>=1.7,<2` | native build | native/pyproject.toml:2 |
| pyo3 | `0.29.2` (+ Cargo.lock) | native | native/Cargo.toml:15 |
| Rust toolchain | `rust-version = "1.83"` | native | native/Cargo.toml:8 |

<!-- mapped: a2f6fab | paths: ../ux-channel, ../ux-behavior, ../ux-motion, ../ux-compose (origin/main) -->
## External usage (sibling repos importing `ux_valio`)

Command: `git -C <repo> grep -n "ux_valio" origin/main -- src python/src ux_motion`.

| Repo | Hits |
|---|---|
| ux-channel | none |
| ux-behavior | none in code paths (only a docs ownership note: ux-behavior/docs/internals/domain.toml:112, `owner = "ux-valio"`) |
| ux-motion | none |
| ux-compose | none |

No sibling consumes the public surface today, so `__all__` changes have no in-org blast radius beyond this repo's tests/docs/examples.
