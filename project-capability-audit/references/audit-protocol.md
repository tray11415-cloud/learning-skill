# Audit protocol and evidence schema

## Discovery order

1. Identify the project boundary and ignore generated, dependency, build, cache, vendored, and secret-bearing directories unless necessary.
2. Read root documentation and all manifests before executing commands.
3. Locate entry points from manifests, container files, CI jobs, command registrations, routes, and the test suite.
4. Trace imports and requests outward: UI or CLI, application/service layer, persistence, workers, integrations, configuration.
5. Compare declared commands with their invoked scripts and runtime configuration.
6. Rank validation by user impact, safety, and ease of observation. Prefer a small diverse sample over an exhaustive but risky command sweep.

## Confidence rules

- **High**: directly observed in a controlled local run, or independently confirmed by two strong static sources.
- **Medium**: traced from one clear implementation path plus a compatible manifest, test, or documentation source.
- **Low**: suggested by a name, comment, stale document, unreachable branch, or incomplete configuration.

Use `observed`, `inferred`, `blocked`, `failed`, `not-run`, or `not-found` as a status. A passing build or test command is evidence for only the paths it actually covers.

## Required `audit_evidence.json` shape

```json
{
  "meta": {
    "project_name": "Example service",
    "root": "C:/work/example-service",
    "started_at": "2026-07-12T09:00:00+08:00",
    "completed_at": "2026-07-12T10:15:00+08:00",
    "snapshot": "git: a1b2c3d (dirty: no)",
    "audit_mode": "static plus safe local validation"
  },
  "executive_summary": ["One concise, evidence-backed finding."],
  "architecture": {
    "overview": "Concise system description.",
    "components": [{"name": "API", "responsibility": "Serves requests", "evidence": ["E-001"]}],
    "entrypoints": [{"name": "web", "kind": "HTTP", "location": "src/server.py:14", "evidence": ["E-001"]}],
    "data_flows": [{"name": "Create record", "path": "Browser > API > database", "evidence": ["E-002"]}]
  },
  "features": [{
    "id": "F-001", "name": "Create record", "description": "Accepts a new record.",
    "status": "observed", "confidence": "high", "trigger": "POST /records",
    "dependencies": ["database"], "evidence": ["E-002"], "notes": "Validated with a local fixture."
  }],
  "combinations": [{
    "name": "Create then retrieve", "scenario": "Create through API and retrieve by ID.",
    "components": ["API", "database"], "status": "observed", "confidence": "high",
    "evidence": ["E-002"], "result": "Record round trip succeeded."
  }],
  "runbook": [{"step": "Install dependencies", "command": "npm ci", "status": "not-run", "notes": "Not run during audit."}],
  "coverage": {"discovered": 1, "observed": 1, "unverified": 0, "reasons": []},
  "risks": [{"severity": "medium", "title": "No auth test", "detail": "Auth path was not available.", "recommendation": "Run with a test account.", "evidence": ["E-003"]}],
  "limitations": ["No production systems or credentials were used."],
  "evidence": [{
    "id": "E-001", "type": "static", "claim": "HTTP entry point exists.",
    "source": "src/server.py:14", "status": "observed", "excerpt": "Redacted supporting detail."
  }]
}
```

Keep source paths and excerpts useful but redacted. Do not put secrets, request bodies with personal data, full logs, or full source files in the ledger.
