# CodeMap V2 knowledge representation

## Contract
A graph represents one saved Python source snapshot, derived from architecture
evidence, system profile and component model. Optional focal workflow, dataflow
and deployment artifacts are joined only when their snapshot identities match.
When both live and offline versions of an optional model exist, the loader
rejects ambiguity; use an unambiguous copy of the run. File hashes in metadata
describe canonical JSON documents, not revalidated repository contents.

Each node and edge has a namespaced deterministic ID, type, status, source
references, original record attributes and provenance. Provenance is an artifact
key plus a JSON pointer into that artifact. Primary records retain the original
row exactly; generated membership/anchor links refer to that row without
counting it twice. The manifest maps artifact keys to filenames and canonical
SHA-256 hashes. The validator reconstructs the graph from the original saved
models, verifies node/edge identity, exact primary records, source ranges and
snapshot consistency. It does not prove the upstream semantic claims.

## Important edge types
| Type | Interpretation |
|---|---|
| CALLS_STATIC | Resolved lexical call candidate, one edge per observation |
| HAS_UNRESOLVED_CALL | Lexical site without resolved target |
| IMPORTS_STATIC | Resolved internal import candidate |
| HAS_IMPORT_OBSERVATION | Standard-library or unresolved/external import |
| DECLARES_FUNCTION / DECLARES_CLASS / DECLARES_METHOD | Indexed source structure |
| OWNS_MODULE | Existing logical component assignment |
| DECLARES_ENTRY_OBSERVATION / HANDLER_CANDIDATE | Declared entry and possible handler |
| OPERATION_CANDIDATE | Prior profile ranking, not a verified journey |
| COMPONENT_DEPENDENCY_CANDIDATE | Saved cross-component call/import aggregation |
| CONTROL_TRANSFER_CANDIDATE | Saved local AST control flow |
| LOCAL_DATA_DEPENDENCY | Saved focal function flow-insensitive lineage |
| DATA_DEPENDENCY_AT_STEP | Local lineage source anchor to saved control step |
| DECLARES_INFRASTRUCTURE / DEPLOYMENT_RELATIONSHIP_CANDIDATE | Configuration declarations |
| CALLS_INTEGRATION_CANDIDATE | Recognized source-level integration call |
| HAS_PATTERN_CANDIDATE | Unverified pattern interpretation |

Records with no resolved target remain first-class observations; no missing
call is connected to an invented function. A main-guard call is recorded as
a declaration observation, not automatically promoted to a running process.
A local data item's key includes its focal function ID.

## Queries
JSON is the canonical graph artifact. SQLite adds indexed node/edge lookup.
For example:

```sql
SELECT kind, count(*) FROM node GROUP BY kind ORDER BY count(*) DESC;
SELECT kind, count(*) FROM edge GROUP BY kind ORDER BY count(*) DESC;
SELECT a.label AS caller, b.label AS callee, count(*) AS sites
FROM edge e JOIN node a ON a.id=e.source JOIN node b ON b.id=e.target
WHERE e.kind='CALLS_STATIC'
GROUP BY a.id,b.id ORDER BY sites DESC LIMIT 20;
```

The CLI supports deterministic label/key/summary search, neighbor inspection and
bounded shortest static-call candidate paths. It does not yet provide semantic
retrieval, executable traces, class dispatch or cross-function data lineage.
This graph is a foundation for the operation journey model; data and state
analysis for multiple operations must be built and evaluated in later milestones.
