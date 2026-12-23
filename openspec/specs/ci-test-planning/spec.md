# CI Test Planning Specification

## Purpose

Keep parallel verification complete, isolated and reproducible.

## Requirements

### Requirement: Complete execution

Each full run SHALL use the current inventory. Each selected scenario SHALL complete successfully exactly once against its intended build. Planning SHALL preserve shared fixture boundaries and cleanup time.

#### Scenario: Costs are missing or obsolete
- **WHEN** new tests lack comparable timing history
- **THEN** all selected tests remain in the plan and retain their operation deadlines

#### Scenario: Execution evidence is incomplete
- **WHEN** a shard omits, duplicates, skips or fails a selected test, or deploys the wrong candidate
- **THEN** the run cannot qualify the application

### Requirement: Owned resources

Automated API regression SHALL cover all current cases except explicitly selected DNSPod scenarios. Provider credentials SHALL be limited to required execution and recovery. The run SHALL verify owned cleanup before qualification.

#### Scenario: A provider write survives local teardown
- **WHEN** local containers have stopped but managed cloud records remain
- **THEN** verification fails and retains non-secret recovery information
