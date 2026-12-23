# Backend CI test planning

[Testing](testing.md) describes local selection. [Repository CI](../../docs/ci.md) owns history and delivery.

## Plan and execution

CI collects the current inventory once for planning. Files are indivisible. Overlapping `pytest.mark.shard_group` labels keep related files together. Each shard installs the tools required by its selected cases and runs pytest sequentially. Costs include fixture phases and per-session overhead. New cases use positive estimates. A slow file can be split along independent fixture boundaries.

The report step checks every shard against the same inventory, selection policy and plan. It requires exactly one successful setup, call and teardown for every selected node. Only then can it combine coverage and publish timings. The workflow also requires pytest success.

## Related implementation

[Workflow](../../.github/workflows/backend-tests.yml) · [Plan and audit](../tests/support/collection.py) · [Phase recording](../tests/support/timing.py) · [Report](../../scripts/ci/backend_timing.py)
