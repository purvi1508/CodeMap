# Following a completion request

These diagrams come from an offline Python analysis of [recursive-llm at 4073348](https://github.com/grishahq/recursive-llm/tree/4073348b1cdaf115f76f70b30d49752de3c31277). The focus is `src/rlm/core.py::RLM.acomplete`. Both baseline and revised runs produced the same ingestion digest, also recorded in the original case study.

## How can a completion lead to another completion?

Generate the diagram using the reproduction command below; look for `callback_reentry.svg` in the rendered architecture directory.

Follow the solid calls from the public method to the factory. The grey arrow denotes a nested definition. The purple path depends on invocation and dispatch. In [core.py](https://github.com/grishahq/recursive-llm/blob/4073348b1cdaf115f76f70b30d49752de3c31277/src/rlm/core.py#L1094-L1145) a depth guard can choose a leaf call before construction of a child. This path does not establish that any particular request recurses.

## What else can I inspect?

| View | Reading guide |
| --- | --- |
| System context | 26 launch contexts grouped into examples, benchmarks and experiments. The plan retains every declaration. |
| Application architecture | Direct internal dependencies of the selected module. Solid edges have call evidence and dashed edges show imports. See repository_overview and component_detail in the run for the full scope. |
| Operation calls | 16 functions and 23 directed links. The view prioritizes branching callees within six hops. Counts on nodes indicate omitted direct callees. Cycles are static candidates. |
| Local data flow | Parameter and intermediate names for the selected method. A complete cross-function data path remains unverified. |
| Technology stack | Classified imports, including model clients and configuration. |

The planner keeps the original local control flow. Extra views depend on source evidence. A focus module with at least three direct dependencies gets a view of up to eleven neighbors. For repositories with eight or more components, that view takes the primary position if the component overview has fewer than half as many edges as nodes or collapses to three or fewer roles. The original overview is retained. Callback matching currently shows the first reachable same-class factory with a nested function containing a direct child constructor assignment immediately followed by a return call on that instance. Aliases, indirect dispatch and more complex assignments can be missed.

## Optional captions

Online Python workflows can request two extra batches of up to eight symbols for a call view with at least four functions. Each batch sends function names and selected callee names to the configured provider. Each response is capped at 512 tokens or a lower configured positive output limit. Provider charges may apply. Set `LLM_DIAGRAM_MAX_CALLS=0` to disable or `1` to cap at one batch. Offline mode skips these requests. Captions carry an AI prefix. Invalid keys and malformed labels are discarded. Inspect `operation_captions` in the workflow model for labels and failures. Replanning from a saved model makes no additional requests.

## Reproduce

Run from the CodeMap root with dependencies and Graphviz installed.

```bash
git clone https://github.com/grishahq/recursive-llm ../rlm-focus-example
git -C ../rlm-focus-example checkout --detach 4073348b1cdaf115f76f70b30d49752de3c31277
python setup.py ../rlm-focus-example --engine langgraph --architecture-mode python \
  --focus 'src/rlm/core.py::RLM.acomplete' --offline --skip-structural-render \
  --output-dir "runs/focus-$(date +%Y%m%d_%H%M%S)"
```

Inspect `codemap/architecture_rendered` inside the new run. The Python adapter reports other detected languages separately.

For the conceptual guide, function explorer and optional online explanations, follow the [replay instructions](../../../diagram-replay.md). The SVGs are regenerated rather than committed.
