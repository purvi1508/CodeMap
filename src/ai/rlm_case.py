"""Reviewed teaching example for one pinned source snapshot only."""
BASE = "https://github.com/grishahq/recursive-llm/blob/4073348b1cdaf115f76f70b30d49752de3c31277/src/rlm/core.py"
NOTES = {
"system_context": "Start at the Python API. The 26 launch sites belong to examples, experiments and benchmarks. They show ways to use the library. The urllib arrow alone cannot tell you how a completion reaches a provider. In core.py at line 811, the request chooses a supplied handler or LiteLLM.",
"application_architecture": "Read from core.py outwards. The orchestrator coordinates the model and the restricted Python workspace. The parser recognizes potential answers. Budget and state travel with the run. A dashed edge records an import, so it cannot establish which branch ran.",
"focus_modules": "Start with parser.py if final-answer syntax is misunderstood, and repl.py if an expression fails during execution. Both have call evidence from core.py. An import-only neighbor such as budget.py can still matter through an object method the resolver cannot follow.",
"operation_calls": "Follow acomplete_result into _run_result, then _acomplete_impl. One branch sets up the environment and another requests a model response. The graph shows possible calls, so use the source line links to check ordering. The + count indicates callees omitted from this bounded view.",
"callback_reentry": "Read the grey definition separately from the purple callback. Building the environment makes the helper available. Only a later invocation can start a child. At the depth boundary the helper makes a leaf call instead. See the depth experiment in the guide.",
"repository_overview": "These are coarse repository roles. Many entry points serve examples or experiments. The library's internal processing is clearer in the package view. An arrow between roles aggregates evidence from the files they contain.",
"component_detail": "Use this inventory to find ownership. Follow a module back to its directory before treating it as part of the library. Benchmark builders and example scripts can dominate the file count even when no completion calls them.",
"data_flow": "The wrapper accepts query, context and options. Its local variable result holds a structured completion. Only result.answer leaves this wrapper. This graph stops at that boundary, so it cannot show which source text influenced an answer.",
"workflow_detail": "The wrapper awaits acomplete_result and returns the answer field. Its three nodes explain the short public interface. The iteration loop is inside _acomplete_impl. Use the function explorer to trace the intervening calls.",
"technology_stack": "LiteLLM provides a possible model interface. RestrictedPython participates in executing code against context. Matplotlib and argparse also appear elsewhere in the repository. An import does not imply that every completion uses that dependency."
}


def lesson():
    steps = [
        ("01", "Separate the question from the material", "acomplete",179,189,
         "Imagine two long service logs. You ask which region had more timeouts after noon. The question is query. The logs are context. The public method asks for a structured result, then returns only its answer field.",
         "Choose acomplete_result when you need the run statistics or trajectory alongside the answer."),
        ("02", "Build a workspace for the model", "_build_repl_env",1033,1067,
         "A REPL is a workspace where Python expressions can inspect data over several turns. RLM exposes context, query and an answer object there. In this example, code can filter by time and group timeout counts by region.",
         "The model can request a small computation instead of reading every log line. A bad filter can still produce a convincing but incorrect count."),
        ("03", "Ask, inspect, then ask again", "_acomplete_impl",332,365,
         "The initial messages include the question and a system prompt informed by context length. The full log stays in the workspace. A response may offer an answer or contain code. After a code step, its output can become the next observation.",
         "If the observation says East 12 and West 8, the model can answer East. These counts are illustrative. Each extra iteration costs time and can consume the shared budget."),
        ("04", "Decide whether another model is useful", "_make_rlm_query",1094,1145,
         "Counting exact strings needs only Python. If each region uses different wording for a timeout, a generated program might ask a child to classify selected passages. The callback can create a child RLM with shared run state or call a leaf model.",
         "A child can inspect its own smaller context. A leaf makes a plain model call. Neither branch guarantees that the original program selected all relevant passages."),
        ("05", "Validate before returning", "_process_final_answer",391,436,
         "RLM checks candidate answers, including a direct answer or a value retrieved from the workspace. A rejection can feed a correction into another turn. Passing a validator establishes only the checks that validator actually performs.",
         "A correctly formatted region name can still be factually wrong. Compare it with the filtered counts and inspect the run trajectory."),
        ("06", "Return a result or stop with an error", "_run_result",304,320,
         "A successful run packages the answer with statistics, trajectory and configuration. If no final answer is accepted before the iteration limit, the loop raises MaxIterationsError. Budget exhaustion can stop the run earlier.",
         "Use the structured interface when debugging. The short answer alone hides how much work the model did and which checks ran.")
    ]
    html = """<small>GUIDED EXAMPLE &nbsp; / &nbsp; RLM · 4073348</small>
<h2>How can a model answer a question about a huge log?</h2>
<p>RLM keeps the material in a restricted Python workspace. The model can ask code to inspect it, read a compact observation and decide what to do next. This trades prompt space for computation, more decisions and potentially more model calls.</p>
<div class="box"><b>Try following one question</b><p>“Which region recorded more timeouts after noon?”</p>
This is a worked example based on the source. No logs were processed and no execution trace was recorded.</div>"""
    for num, title, symbol, a, b, text, impact in steps:
        html += f"""<div class="stage"><small>{num} &nbsp; / &nbsp; {symbol}</small><h3>{title}</h3>
<p>{text}</p><p class="impact">{impact}</p>
<a target="_blank" rel="noopener" href="{BASE}#L{a}-L{b}">core.py · {a}–{b}</a>
<button class="inline" data-symbol="RLM.{symbol}">Inspect {symbol} →</button></div>"""
        if num == "04":
            html += """<div class="box"><b>What happens if the root asks for a subquery?</b>
<p>Change max_depth. The current depth starts at zero.</p>
<label>Maximum depth <input id="depth" type="range" min="0" max="5" value="2"> <output id="dvalue">2</output></label>
<p id="decision" aria-live="polite"></p>Depth limits nesting. The iteration limit controls turns within a run. Neither value alone determines total calls.</div>"""
    return html + f"""<details><summary>Check the stopping rule and provider boundary</summary>
<p><a href="{BASE}#L498-L513">Observation feedback and iteration limit</a> ·
<a href="{BASE}#L802-L844">Provider selection and deadline</a> ·
<a href="{BASE}#L844-L860">Shared call budget</a></p></details>"""
