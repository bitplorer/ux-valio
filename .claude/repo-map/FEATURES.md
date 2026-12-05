# ux-valio repo map: FEATURES

<!-- mapped: a2f6fab | paths: ux_valio/**/*.py, native/src/*.rs, tests/*.py -->
## Feature -> files -> tests

| Feature | Source | Tests |
|---|---|---|
| Field-default descriptor store (default / default_factory / falsy keep) | ux_valio/descriptor.py:597-614 | tests/test_falsy_defaults.py, tests/test_descriptor_lifecycle.py, tests/test_real_world_use.py:143 |
| Specified-theory options + compose merge conflict TypeError | ux_valio/descriptor.py:92-251 | tests/test_validator_compose.py, tests/test_compose_hooks.py |
| Owner-annotation bind (`is_subclass_of`, ForwardRef reject, `Validator[T]` subscript) | ux_valio/descriptor.py:286-309, ux_valio/descriptor.py:507-562 | tests/test_annotation_conflict.py, tests/test_validator_generic.py, tests/test_generics_honesty.py |
| Slots guard | ux_valio/descriptor.py:467-505 | tests/test_slots_unsupported.py |
| debug swallow / named AttributeError on unset | ux_valio/descriptor.py:445-448, ux_valio/descriptor.py:616-650 | tests/test_descriptor_honesty.py, tests/test_native_*.py (`*_debug_false_swallows`) |
| Field logger (`logger=True` -> stdlib logger) | ux_valio/descriptor.py:420-443 | tests/test_examples.py (examples/field_logging.py) |
| Type door `is_instance_of` (Union, Literal, containers, TypeVar, TypedDict) | ux_valio/validators/leaves.py:125-180 | tests/test_origin_table_and_hooks.py, tests/test_generics_honesty.py |
| TypedDict as schema (required keys, extra keys fail-closed, per-key validators) | ux_valio/validators/leaves.py:208-307 | tests/test_typed_dict_schema.py |
| Concern leaves: required, pattern (findall), reassign-once, multiple_of, choice, length, value | ux_valio/validators/leaves.py:317-508, ux_valio/validators/length.py:12-111, ux_valio/validators/value.py:12-160 | tests/test_bound_honesty.py, tests/test_choice_honesty.py, tests/test_pattern_findall.py, tests/test_compose_not_inherit.py |
| `Validator` ordered path, only specified units active | ux_valio/validators/facade.py:72-107, ux_valio/validators/facade.py:280-298 | tests/test_validator_compose.py, tests/test_path_fail_closed.py |
| collect_all / ValidationErrors | ux_valio/errors.py:15-57 | tests/test_collect_all.py |
| Composition `&` / `\|` -> AllOf / AnyOf, flatten, annotation merge | ux_valio/validators/base.py:191-406 | tests/test_validator_compose.py, tests/test_compose_hooks.py |
| Hangs (`pre_validate`, `validator`, `post_set`, `*_get`, `*_delete`, `task_*`), sealed per-owner lists | ux_valio/validators/hooks.py:135-590 | tests/test_sealed_hangs.py, tests/test_hooks_namespace.py, tests/test_processors_then_tasks.py |
| Async processors / background tasks | ux_valio/validators/async_bridge.py:51-145 | tests/test_async_callables.py |
| Pattern algebra (`&`, `\|`, quantifiers, atoms, anchors, lookarounds, SetOf) | ux_valio/pattern/_algebra.py:14-207, ux_valio/pattern/_atoms.py:19-92, ux_valio/pattern/_sets.py:26-67 | tests/test_pattern_package.py, tests/test_pattern_findall.py |
| Typed primitives + string coercion (Decimal/Date/DateTime/UUID/Path) | ux_valio/facades/typed.py:24-217 | tests/test_typed_facades.py |
| IP facades (store given string) | ux_valio/facades/typed.py:220-321 | tests/test_typed_facades.py, tests/test_native_ip.py |
| Enum facades | ux_valio/facades/typed.py:324-362 | tests/test_typed_facades.py, tests/test_native_integer_enum.py, tests/test_native_string_enum.py |
| Optional native closed plans (13 families) | ux_valio/validators/_native.py:487-953, native/src/lib.rs:326-885 | tests/test_native_*.py (gated by tests/native_support.py:50-53), tests/test_straight_set.py, tests/test_host_peer_measure.py |
| Named facades: India (KYC/GST/registry/bank/postal) | ux_valio/facades/named/india/*.py | tests/test_aadhaar_card.py, tests/test_pan_card.py, tests/test_gstin.py, tests/test_ifsc.py, tests/test_upi.py, tests/test_pincode.py, tests/test_identity_facades.py, tests/test_saas_commerce_facades.py |
| Named facades: US / UK / Canada / Mexico | ux_valio/facades/named/{us,uk,canada,mexico}/*.py | tests/test_onboarding_kyc.py, tests/test_everyday_facades.py, tests/test_address_workflow.py, tests/test_saas_commerce_facades.py |
| Named facades: finance (IBAN/BIC/ISIN/LEI/card/currency) | ux_valio/facades/named/finance/*.py | tests/test_iban.py, tests/test_payment_card.py, tests/test_identity_facades.py, tests/test_saas_commerce_facades.py |
| Named facades: catalog / contact / device / portal | ux_valio/facades/named/{catalog,contact,device,portal}.py | tests/test_identity_facades.py, tests/test_imei.py, tests/test_phone_number.py, tests/test_saas_commerce_facades.py, tests/test_everyday_facades.py |
| Expiry (wall-clock gate) | ux_valio/facades/named/expiry.py:14-109 | tests/test_expiry_validator.py |
| Named extra runs once per validate, re-checked at store | ux_valio/validators/base.py:157-167 | tests/test_named_validate_once.py |
| mypy plugin (`name: str = StringValidator()` type-checks) | ux_valio/mypy_plugin.py:20-45 | tests/test_field_default_typing.py:23-90, tests/typing/*.py |
| Public surface / README / docs shape guards | ux_valio/__init__.py:125-233 | tests/test_product_surface.py, tests/test_readme_shape.py, tests/test_examples.py |
| Code map + layer rules | scripts/codemap.py:1017-1045, pyproject.toml:61-168 | CI step only (.github/workflows/tests.yml:19) |

<!-- mapped: a2f6fab | paths: ux_valio/descriptor.py, ux_valio/validators/*.py, ux_valio/facades/**/*.py -->
## Workflow: declare field -> bind

1. Class body `gstin: str = GSTINValidator()`; constructor is `Any` to type checkers (ux_valio/validators/base.py:87-88, ux_valio/mypy_plugin.py:21-30).
2. `Validator.__init__` validates kwargs, binds bounds, rejects non-container choice, builds `_Opts` (ux_valio/validators/facade.py:127-186, ux_valio/descriptor.py:157-206).
3. `_active_units = _specified_units(self)`: type always, others only when specified (ux_valio/validators/facade.py:87-107, ux_valio/validators/facade.py:187).
4. `bind_native_plan(self)` tries a closed family (ux_valio/validators/facade.py:193-197, ux_valio/validators/_native.py:926-953).
5. `type()` calls `__set_name__`: name check, slots guard, subscript annotation, owner annotation (`TypeError` on conflict or unresolved str/ForwardRef), logger bind (ux_valio/descriptor.py:450-465, ux_valio/descriptor.py:537-562).
6. `ValidateProperty.__set_name__` warms `_closed[owner]` and arms `__init_subclass__` for future subclasses (ux_valio/validators/base.py:90-93, ux_valio/validators/hooks.py:104-132).
7. `Validator.__set_name__` re-tries native bind if annotation only arrived now (ux_valio/validators/facade.py:242-247).

<!-- mapped: a2f6fab | paths: ux_valio/descriptor.py, ux_valio/validators/*.py -->
## Workflow: assign -> validate -> store

1. `obj.f = v` -> `Validator.__set__` (ux_valio/validators/facade.py:206).
2. Straight line if native run bound, stock facade, no set-phase hang, value not None, no reassign/logger: `run(self, v)` then direct `obj.__dict__` write; any exception falls back to full host path (ux_valio/validators/facade.py:214-233).
3. Otherwise, if set-phase hangs exist, `_require_closed(obj)` (missing owner row is fail-closed TypeError) (ux_valio/validators/facade.py:234-239, ux_valio/validators/hooks.py:320-340).
4. `Property.__set__`: `value is self` -> None; None -> `default_factory()` / `default` (callable default invoked) (ux_valio/descriptor.py:597-605).
5. `_run_pre_set`: reassign notify -> `_pre_validate` (facade normalisation then hang processors + tasks) -> `validate()` -> `_post_validate` (ux_valio/validators/base.py:109-115).
6. `validate()` = `run_steps(specified path, custom validators, named extra)` (ux_valio/validators/facade.py:289-298); specified path is native `_run_closed` or host `ValidationPath.run` over `_active_units` (ux_valio/validators/facade.py:280-287, ux_valio/validators/facade.py:45-69).
7. Store invariants: `_reject_store_type_mismatch` + `_reject_store_identity` unless native plan bound and value unchanged (ux_valio/validators/base.py:116-124).
8. `_store_on_instance` writes `instance.__dict__[name]`; `errors.clear()`; info log; `_run_post_set` -> `post_set` processors and `task_post_set` spawns (ux_valio/descriptor.py:606-612, ux_valio/validators/base.py:169-171).

<!-- mapped: a2f6fab | paths: ux_valio/descriptor.py, ux_valio/errors.py, ux_valio/validators/_native.py -->
## Workflow: failure -> error

1. A unit raises `ValueError` / `TypeError` / `AttributeError` (e.g. ux_valio/validators/value.py:32-40, ux_valio/validators/leaves.py:439-443).
2. `collect_all=True` (default) continues and gathers; one error re-raises as itself, two or more become `ValidationErrors` (ux_valio/errors.py:30-57).
3. Native miss: `FailKind` mapped to identical host wording by `_raise_native_bound_miss`; unexpected kind is `RuntimeError` (ux_valio/validators/_native.py:256-323); FFI extract error bridges to host leaf (ux_valio/validators/_native.py:463-484).
4. `Property.__set__` catches, `_record_error` appends to `self.errors` + error log, re-raises only when `debug` is truthy (default True) (ux_valio/descriptor.py:438-448, ux_valio/descriptor.py:613-614).
5. With `debug=False` the assignment is dropped silently; prior value (or unset) remains (ux_valio/descriptor.py:445-448).

<!-- mapped: a2f6fab | paths: ux_valio/facades/named/**/*.py -->
## Workflow: named identity facade

1. `_pre_validate` normalises print form (strip spaces/hyphens, upper/lower, digits-only) (e.g. ux_valio/facades/named/india/gst.py:50-53, ux_valio/facades/named/us/kyc.py:39-42).
2. Inherited path runs (type str, any specified bounds) (ux_valio/validators/facade.py:280-287).
3. `_validate_named_facade`: regex `fullmatch` and checksum (Luhn / Verhoeff / mod-36 / mod-97) (e.g. ux_valio/facades/named/india/gst.py:34-59, ux_valio/facades/named/india/kyc.py:53-77, ux_valio/facades/named/finance/rail.py:52-68).
4. Store-time re-check of the same extra (ux_valio/validators/base.py:157-167).

<!-- mapped: a2f6fab | paths: ux_valio/validators/hooks.py, ux_valio/validators/async_bridge.py -->
## Workflow: hang a hook

1. `@User.email.pre_validate` (class access records `_owner`) (ux_valio/descriptor.py:625-629).
2. `_register` resolves owner key `module.qualname` (free function needs `namespace=` unless bound), sets phase bit, recompiles `_closed` for affected owners and subclasses (ux_valio/validators/hooks.py:164-197, ux_valio/validators/hooks.py:342-364).
3. On set, processors run in MRO order; coroutine results go through the nest-safe worker if a loop is running, else `TypeError` (ux_valio/validators/async_bridge.py:82-103).
4. `task_*` are submitted to the task pool; errors recorded on the descriptor, never raised (ux_valio/validators/async_bridge.py:117-132); `wait_tasks()` joins (ux_valio/validators/async_bridge.py:135-145).
