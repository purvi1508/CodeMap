# Limitations, safety and privacy

CodeMap is a static repository understanding tool, not a profiler, debugger, runtime tracer, security scanner or deployment verification service.

- **Coverage:** all indexed source is not necessarily all repository source. File exclusions, unsupported parsers or Python grammar versions, generated code, nested functions and ambiguous identities affect coverage.
- **Calls and control:** dynamic dispatch, callbacks, dependency injection, reflection, framework registration, async/generator bindings and external packages may not resolve. Call paths are connectivity witnesses, not observed execution order or feasible branch paths.
- **Data:** local and cross-call dependencies are modeled within budgets. No retained witness is not proof of no data dependency. Runtime values, complete interprocedural aliasing and output correctness are not verified.
- **Effects:** source syntax and recognized APIs suggest state or effect candidates. Name-only and local-type candidates are weaker than direct syntax. They do not prove an actual side effect.
- **Infrastructure:** supported manifests and launch declarations are static candidates, not a running network. Missing configuration does not prove that deployment does not exist.
- **Explanations:** LLM summaries, pattern labels, grouping descriptions and Q&A claims may be incomplete or incorrect. Citation membership does not prove semantic entailment. The RLM case study includes a concrete attribution correction.
- **Quality:** digests and structure checks support integrity and traceability, not accuracy against runtime ground truth. A passed gate can coexist with a partial overall run.
- **Incremental analysis:** exact cache-key equality is eligibility, not actual cache availability or proof of behavioral equivalence. New graph artifacts must be regenerated or revalidated. No automatic whole-architecture reuse is claimed.
- **Local workspace:** run it only on loopback with trusted local users, trusted source and trusted saved artifacts. It is not a hardened public/multi-tenant service.
- **Privacy:** offline mode avoids LLM calls, but remote repository ingestion can require network access. Live mode sends selected source or source-derived facts to the configured provider. Only analyze material you are authorized to share. Review generated reports before publishing, including strings, identifiers, source excerpts and paths. Never commit API keys, `.env`, private caches, raw logs, full run directories or sensitive private source.

A static analysis result is a starting point for source review and testing, not a guarantee that proposed changes are safe.

