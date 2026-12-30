# Scalable evidence-backed pattern review

## Why

The original two-prompt pattern detector samples repository information and
requests broad model judgments. This replacement scans the complete **indexed**
Python evidence (not files that could not be parsed or were excluded).
It emits deterministic review candidates linked to exact source ranges and
logical components. Model commentary is optional and unverified.

The main Python pipeline now proceeds from summaries to evidence, system
profile, component model, then pattern review, followed by the original
workflow/dataflow/deployment/view/render/validation stages. The unified route is
not modified. Static review runs offline as well.

## Supported rules (initial release)

| Rule | Trigger | Interpretation |
|---|---|---|
| Long function | source span >= 60 lines | Includes whitespace and comments; not executable LOC |
| High complexity | legacy reported complexity >= 10 | Analyzer measurement, not proof of poor code |
| Large class | >= 20 indexed methods | Not automatically a God Class |
| High module coupling | >= 12 distinct resolved internal import targets | Excludes unresolved imports |
| High function fan-out | >= 10 distinct resolved static callees | Excludes self-recursive calls and unresolved sites |
| Import cycle | multi-module strongly connected component | Static import graph, not runtime failure |
| Factory-like construction | create_/make_/build_ function and lexical same-module class-name call | Weak structural hint; return flow and shadowing unknown |
| Django organization | observed Django imports in models.py, urls.py and views.py | Model/view/routing hint, not proof of MVT or request order |

These are configurable in source via THRESHOLDS; heuristic defaults were
chosen for triage, not learned or calibrated against a benchmark. Strategy,
Observer, Singleton, Adapter, Decorator, deeper AST nesting, etc. are not
claimed as reliably detected in this version. More evidence is needed.

## Selection and cost bounds

Rank static observations by rule priority and bounded metric magnitude,
then round robin across component ownership buckets. Preserve all static
records regardless of selection. A default 24 selected candidates and four
attempts bound the semantic workload. At most eight candidates per request;
input/output estimates and shared TPM cap constrain actual batches further.
Rejected structured replies are split while budget remains, and provider
faults stop further requests. The LLM supplies only an ID-keyed recommendation,
never new findings. Exact response IDs and bounded text are validated.
No raw code is sent by this stage, but names and short summary hints can be
sensitive; use offline for confidential repositories.

The report's validation recomputes candidate identities and facts, checks
coverage, and checks source references against saved file bounds when present.
This is an internal consistency check, not an independent correctness oracle.
Module-level records are linked to component node explanations via component
IDs. The visual graph topology remains unchanged.

## Testing

- 19 new focused tests plus 32 existing evidence/profile/component/hierarchy
  regression tests passed in an isolated harness (51 total).
- Synthetic scale fixture: 373 modules, 746 candidates, 24 recommendations in
  three fake-provider requests; all static candidates retained.
- Actual Python AST index fixture and offline preview CLI smoke passed.
- An updated checkpoint assertion is provided; complete LangGraph checkpoint
  and full repository test runs require the user's installed environment.
- No paid provider call or live Healthchecks pattern result was run here.

## Live evaluation protocol

1. Run the standalone offline preview against the same Healthchecks source
   digest and successful component model (373 modules, 14 logical components).
2. Record indexed coverage, candidates by rule, static validation status,
   source-ref count, and wall time.
3. Review a sample of top findings directly in source to estimate candidate
   precision by rule; record adjudication criteria and false positives.
4. Run live optional semantic review using the same source and component input.
   Record eligible/selected/enriched counts, provider attempts/rejections,
   wall time and provider usage (when available).
5. Compare immutable static candidate IDs across offline and live runs.
   Use human review for recommendation usefulness, not internal consistency
   as a proxy for detection accuracy.
