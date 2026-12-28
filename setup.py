
import argparse
import json
import time
from pathlib import Path

from dotenv import load_dotenv

from src.ingest import CodeIngestor
from src.analyzers import CodeAnalyzer
from src.diagram_generators import DiagramGenerator
from src.diagram_generators.call_graph_pager import (
    save_call_graph_pages,
)

from src.ai import (
    FunctionSummarizer,
    PatternDetector,
    OpenAIAnalyzer,
)

from src.ai.llm_runtime import (
    get_usage_stats,
    reset_usage_stats,
)

from src.ai.mmd_postprocessor import MmdPostProcessor
from src.ai.mmd_icon_injector import MmdIconInjector
from src.ai.mmd_renderer import MmdRenderer


# ──────────────────────────────────────────────────────────
# CONFIGURATION
# ──────────────────────────────────────────────────────────

HERE = Path(__file__).resolve().parent

DEFAULT_REPO = "https://github.com/ysz/recursive-llm.git"

TEST_IGNORE_PATTERNS = {
    "tests",
    "test",
    "__tests__",
    "conftest.py",
    "test_*.py",
    "*_test.py",
}


def section(title: str):
    print(f"\n{'─' * 60}")
    print(f"  {title}")
    print(f"{'─' * 60}")


def save_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)

    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def prepare_diagrams(paths, postprocessor, icon_injector):

    cleaned = []
    injected = []

    for path in paths:

        if not path.exists():
            continue

        original = path.read_text(encoding="utf-8")

        updated = postprocessor.process_text(original)

        if updated != original:
            path.write_text(updated, encoding="utf-8")
            cleaned.append(path)

        if icon_injector.process_file(path):
            injected.append(path)

    return cleaned, injected


def render_diagrams(renderer, paths):

    results = {
        "success": [],
        "healed": [],
        "failed": [],
        "skipped": [],
    }

    for path in paths:

        if not path.exists():
            results["failed"].append(path)
            continue

        status, output = renderer.render_file(path)

        results[status].append(output or path)

    return results


def print_render_results(label, results):

    print(f"\n  {label}")

    for status, symbol in (
        ("success", "✓"),
        ("healed", "♻"),
        ("failed", "✗"),
        ("skipped", "–"),
    ):
        for path in results[status]:
            print(f"    {symbol} {path.name} [{status}]")


def parse_args():

    parser = argparse.ArgumentParser(
        description=(
            "CodeMap — AI-powered code architecture "
            "analysis and documentation generator"
        )
    )

    parser.add_argument(
        "source",
        nargs="?",
        default=DEFAULT_REPO,
        help="GitHub URL or local source path",
    )

    parser.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help="Optional fresh output directory",
    )

    parser.add_argument(
        "--include-tests",
        action="store_true",
        help="Include test files in the analysis",
    )

    return parser.parse_args()


# ──────────────────────────────────────────────────────────
# MAIN PIPELINE
# ──────────────────────────────────────────────────────────

def main():

    args = parse_args()

    load_dotenv(HERE / ".env")
    reset_usage_stats()

    pipeline_start = time.time()

    # Preserve the existing output structure by default
    output_root = (
        args.output_dir.resolve()
        if args.output_dir
        else HERE
    )

    # Avoid mixing a new explicit run with older results
    if args.output_dir and output_root.exists():
        if any(output_root.iterdir()):
            print(
                "Please choose an empty output directory "
                "to avoid mixing results from different runs."
            )
            return 1

    CODEMAP = output_root / "codemap"
    DIAGRAMS_DIR = output_root / "diagrams"
    ARCH_DIR = CODEMAP / "architecture"

    ICON_JSON = HERE / "icon_link.json"

    CODEMAP.mkdir(parents=True, exist_ok=True)
    DIAGRAMS_DIR.mkdir(parents=True, exist_ok=True)
    ARCH_DIR.mkdir(parents=True, exist_ok=True)

    pipeline_status = "failed"

    try:

        postprocessor = MmdPostProcessor()
        icon_injector = MmdIconInjector(ICON_JSON)

        renderer = MmdRenderer(
            output_format="png",
            width=2400,
        )

        # ──────────────────────────────────────────────────
        # STEP 1: INGEST
        # ──────────────────────────────────────────────────

        section("Step 1 / 7 — Ingest")

        ignore_patterns = (
            set()
            if args.include_tests
            else TEST_IGNORE_PATTERNS
        )

        ingestor = CodeIngestor(
            ignore_patterns=ignore_patterns,
        )

        print(f"  Source: {args.source}")
        print(f"  Include tests: {args.include_tests}")

        ingestion = ingestor.ingest(args.source)

        print("  Ingestion complete.")

        # ──────────────────────────────────────────────────
        # STEP 2: STATIC ANALYSIS
        # ──────────────────────────────────────────────────

        section("Step 2 / 7 — Static Analysis")

        analyzer = CodeAnalyzer()

        result = analyzer.analyze(ingestion)

        if not result.modules:
            raise RuntimeError(
                "No supported source modules were discovered."
            )

        print(f"  Modules:      {len(result.modules)}")
        print(f"  Classes:      {len(result.all_classes)}")
        print(f"  Functions:    {len(result.all_functions)}")
        print(f"  Dependencies: {len(result.dependencies)}")
        print(f"  Call edges:   {len(result.call_graph)}")

        save_json(
            CODEMAP / "function_summary.json",
            {
                "function_count": len(result.all_functions),

                # Retained for backward compatibility
                "function_names": [
                    func.name
                    for func in result.all_functions
                ],

                "functions": [
                    {
                        "function_id": func.function_id,
                        "name": func.name,
                        "file": func.file_path,
                        "class": func.class_name,
                        "signature": func.signature,
                        "complexity": func.complexity,
                        "line": func.line_number,
                        "end_line": func.end_line_number,
                    }
                    for func in result.all_functions
                ],
            },
        )

        print("  Function inventory saved.")

        # ──────────────────────────────────────────────────
        # STEP 3: STRUCTURAL DIAGRAMS
        # ──────────────────────────────────────────────────

        section("Step 3 / 7 — Structural Diagrams")

        generator = DiagramGenerator()

        diagrams = generator.generate_all(result)

        diagrams.save_all(str(DIAGRAMS_DIR))

        structural_paths = [
            DIAGRAMS_DIR / (
                f"{diagram.diagram_type.value}_{index}"
                f"{diagram.get_file_extension()}"
            )
            for index, diagram in enumerate(
                diagrams.diagrams
            )
        ]

        cleaned, injected = prepare_diagrams(
            structural_paths,
            postprocessor,
            icon_injector,
        )

        print(f"  Generated: {len(structural_paths)}")
        print(f"  Cleaned:   {len(cleaned)}")
        print(f"  Icons:     {len(injected)}")

        # Handle oversized call graphs
        call_graph_manifest = []
        paginated_graphs = set()

        for graph_file in structural_paths:

            if not graph_file.name.startswith(
                "call_graph_"
            ):
                continue

            if not graph_file.exists():
                continue

            source = graph_file.read_text(
                encoding="utf-8"
            )

            source_length = (
                len(source.encode("utf-16-le")) // 2
            )

            if source_length > MmdRenderer.MAX_TEXT_SIZE:

                print(
                    "  Large call graph detected: "
                    f"{source_length:,} UTF-16 units"
                )

                call_graph_manifest = save_call_graph_pages(
                    result,
                    DIAGRAMS_DIR / "call_graph_pages",
                    max_edges=100,
                )

                expected_edges = len({
                    (edge.caller, edge.callee)
                    for edge in result.call_graph
                })

                preserved_edges = sum(
                    page["edges"]
                    for page in call_graph_manifest
                )

                pages_dir = (
                    DIAGRAMS_DIR / "call_graph_pages"
                )

                all_pages_exist = all(
                    (pages_dir / page["file"]).exists()
                    for page in call_graph_manifest
                )

                if (
                    call_graph_manifest
                    and preserved_edges == expected_edges
                    and all_pages_exist
                ):
                    paginated_graphs.add(graph_file)

                print(
                    f"  Call graph pages: "
                    f"{len(call_graph_manifest)}"
                )

                print(
                    f"  Relationships preserved: "
                    f"{preserved_edges}/{expected_edges}"
                )

        print(f"  Saved → {DIAGRAMS_DIR}")

        # ──────────────────────────────────────────────────
        # STEP 4: FUNCTION SUMMARIES
        # ──────────────────────────────────────────────────

        section("Step 4 / 7 — Function Summaries")

        summarizer = FunctionSummarizer(
            batch_size=10
        )

        # Preview actual token-aware batch count
        contexts = [
            summarizer._build_context(func)
            for func in result.all_functions
        ]

        batches, oversized = summarizer.plan_batches(
            contexts
        )

        print(f"  Total functions: {len(contexts)}")
        print(f"  Planned calls: {len(batches)}")
        print(f"  Oversized functions: {len(oversized)}")

        summaries = summarizer.summarize(
            result,
            output_path=(
                CODEMAP / "function_llm_summaries.json"
            ),
        )

        required_fields = {
            "purpose",
            "inputs",
            "outputs",
            "notes",
        }

        successful_summaries = sum(
            isinstance(
                summaries.get(func.function_id), dict
            )
            and required_fields.issubset(
                summaries[func.function_id]
            )
            for func in result.all_functions
        )

        failed_summaries = (
            len(result.all_functions)
            - successful_summaries
        )

        print(
            f"  Valid summaries: {successful_summaries}"
        )

        print(
            f"  Missing or failed: {failed_summaries}"
        )

        # ──────────────────────────────────────────────────
        # STEP 5: PATTERN DETECTION
        # ──────────────────────────────────────────────────

        section("Step 5 / 7 — Pattern Detection")

        detector = PatternDetector()

        patterns = detector.detect(
            result,
            output_path=(
                CODEMAP / "pattern_detection.json"
            ),
        )

        print(
            f"  Design patterns: "
            f"{len(patterns.design_patterns)}"
        )

        print(
            f"  Anti-patterns: "
            f"{len(patterns.anti_patterns)}"
        )

        print(
            f"  Architectural patterns: "
            f"{len(patterns.architectural_patterns)}"
        )

        # ──────────────────────────────────────────────────
        # STEP 6: ARCHITECTURE ANALYSIS
        # ──────────────────────────────────────────────────

        section("Step 6 / 7 — Architecture Analysis")

        arch_analyzer = OpenAIAnalyzer()

        plan = arch_analyzer.analyze(
            analysis_result=result,

            summaries_path=(
                CODEMAP / "function_llm_summaries.json"
            ),

            patterns_path=(
                CODEMAP / "pattern_detection.json"
            ),

            diagrams_dir=DIAGRAMS_DIR,

            output_dir=ARCH_DIR,
        )

        architecture_diagrams = {
            "application_architecture.mmd":
                plan.application_architecture_diagram,

            "deployment_architecture.mmd":
                plan.deployment_architecture_diagram,

            "data_flow.mmd":
                plan.data_flow_diagram,
        }

        # Only use architecture diagrams from this run
        architecture_paths = [
            ARCH_DIR / filename

            for filename, content
            in architecture_diagrams.items()

            if content and content.strip()
        ]

        generated_diagrams = len(architecture_paths)

        arch_cleaned, arch_injected = prepare_diagrams(
            architecture_paths,
            postprocessor,
            icon_injector,
        )

        print(f"  System: {plan.system_name}")
        print(f"  Services: {len(plan.services)}")
        print(f"  Data flows: {len(plan.data_flows)}")
        print(f"  Architecture diagrams: {generated_diagrams}/3")
        print(f"  Cleaned: {len(arch_cleaned)}")
        print(f"  Icons: {len(arch_injected)}")

        # ──────────────────────────────────────────────────
        # STEP 7: RENDER DIAGRAMS
        # ──────────────────────────────────────────────────

        section("Step 7 / 7 — Render Diagrams")

        struct_results = render_diagrams(
            renderer,
            structural_paths,
        )

        arch_results = render_diagrams(
            renderer,
            architecture_paths,
        )

        print_render_results(
            "Structural diagrams",
            struct_results,
        )

        print_render_results(
            "Architecture diagrams",
            arch_results,
        )

        # Paginated call graphs are retained as Mermaid
        # sources and can be rendered individually on demand.

        if call_graph_manifest:
            print(
                "\n  Paginated call graphs saved: "
                f"{len(call_graph_manifest)}"
            )

        # ──────────────────────────────────────────────────
        # VALIDATE PIPELINE COMPLETION
        # ──────────────────────────────────────────────────

        structural_types = {
            diagram.diagram_type.value
            for diagram in diagrams.diagrams
        }

        required_structural_types = {
            "class",
            "dependency",
            "call_graph",
        }

        arch_rendered = (
            len(arch_results["success"])
            + len(arch_results["healed"])
        )

        render_failures = (
            len(struct_results["failed"])
            + len(arch_results["failed"])
        )

        unexpected_skips = [
            path for path in struct_results["skipped"]
            if path not in paginated_graphs
        ]

        pipeline_success = (
            failed_summaries == 0
            and bool(plan.services)
            and generated_diagrams == 3
            and arch_rendered == 3
            and render_failures == 0
            and not unexpected_skips
            and not arch_results["skipped"]
            and required_structural_types.issubset(
                structural_types
            )
        )

        pipeline_status = (
            "success"
            if pipeline_success
            else "partial"
        )

        # ──────────────────────────────────────────────────
        # FINAL SUMMARY
        # ──────────────────────────────────────────────────

        elapsed = time.time() - pipeline_start

        section(
            "Pipeline Complete"
            if pipeline_success
            else "Pipeline Completed With Issues"
        )

        print(f"  System:              {plan.system_name}")
        print(f"  Total time:          {elapsed:.1f}s")
        print(f"  Status:              {pipeline_status}")
        print(f"  Modules:             {len(result.modules)}")
        print(f"  Classes:             {len(result.all_classes)}")
        print(f"  Functions:           {len(result.all_functions)}")
        print(f"  Valid summaries:     {successful_summaries}")
        print(f"  Failed summaries:    {failed_summaries}")
        print(f"  Services:            {len(plan.services)}")
        print(f"  Architecture PNGs:   {arch_rendered}/3")
        print(f"  Rendering failures:  {render_failures}")

        if plan.recommendations:

            print("\n  Top recommendations:")

            for recommendation in plan.recommendations[:3]:
                print(f"    • {recommendation}")

        if plan.security_concerns:

            print("\n  Security concerns:")

            for concern in plan.security_concerns[:3]:
                print(f"    ⚠ {concern}")

        print(f"\n  Output directory: {output_root}")

        return 0 if pipeline_success else 1

    except KeyboardInterrupt:

        pipeline_status = "interrupted"

        print("\n  Pipeline interrupted by user.")

        return 130

    except Exception as e:

        pipeline_status = "failed"

        section("Pipeline Failed")

        print(f"  Error: {e}")

        return 1

    finally:

        # Save usage data even if the pipeline fails
        usage = get_usage_stats()

        usage["pipeline_status"] = pipeline_status

        usage["elapsed_seconds"] = round(
            time.time() - pipeline_start,
            2,
        )

        section("LLM Usage Report")

        print(
            f"  Attempted calls:       "
            f"{usage['attempted_calls']}"
        )

        print(
            f"  Successful responses:  "
            f"{usage['successful_calls']}"
        )

        print(
            f"  Failed calls:          "
            f"{usage['failed_calls']}"
        )

        print(
            f"  Reported input tokens: "
            f"{usage['input_tokens']}"
        )

        print(
            f"  Reported output tokens:"
            f" {usage['output_tokens']}"
        )

        print(
            f"  Reported total tokens: "
            f"{usage['total_tokens']}"
        )

        print(
            f"  Unknown usage reports: "
            f"{usage['responses_without_usage']}"
        )

        save_json(
            CODEMAP / "usage_report.json",
            usage,
        )

        print(
            f"\n  Usage report → "
            f"{CODEMAP / 'usage_report.json'}"
        )


if __name__ == "__main__":
    raise SystemExit(main())
