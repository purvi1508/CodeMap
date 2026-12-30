"""CodeMap CLI — evidence-backed architecture analysis and visualization."""
from __future__ import annotations

import argparse
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import load_dotenv
from src.architecture_pipeline import PipelineConfig, ensure_fresh_outputs, run_pipeline

HERE = Path(__file__).resolve().parent
DEFAULT_REPO = "https://github.com/ysz/recursive-llm.git"


def positive_int(value):
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be a positive integer") from exc
    if number < 1:
        raise argparse.ArgumentTypeError("must be a positive integer")
    return number


def nonnegative_int(value):
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be a nonnegative integer") from exc
    if number < 0:
        raise argparse.ArgumentTypeError("must be a nonnegative integer")
    return number


def project_name(source):
    if "://" in source:
        name = urlsplit(source).path.rstrip("/").rsplit("/", 1)[-1]
    elif source.startswith("git@"):
        name = source.rstrip("/").rsplit("/", 1)[-1]
    else:
        name = Path(source).resolve().name
    return name.removesuffix(".git") or "CodeMap analysis"


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="CodeMap — source-grounded code architecture analysis and diagrams")
    parser.add_argument("source", nargs="?", default=DEFAULT_REPO,
                        help="GitHub URL or local source path")
    parser.add_argument("--output-dir", type=Path, default=None,
                        help="Fresh output directory (default: repository's CodeMap root)")
    parser.add_argument("--engine", choices=("sequential", "langgraph"), default="sequential",
                        help="Pipeline execution engine (default: sequential)")
    parser.add_argument("--architecture-mode", choices=("auto", "python", "unified"), default=None,
                        help="Auto selects Python deep analysis for Python-only sources and unified static analysis otherwise (default: auto)")
    parser.add_argument("--render-pages-per-kind", type=int, choices=range(1, 101), default=3,
                        metavar="1-100", help="Unified route: render up to this many pages per graph/view kind; all pages saved (default 3)")
    checkpoint_options = parser.add_mutually_exclusive_group()
    checkpoint_options.add_argument("--checkpoint", action="store_true",
        help="Opt in to local, durable per-node checkpoints (LangGraph; explicit output directory)")
    checkpoint_options.add_argument("--resume", action="store_true",
        help="Resume a checkpointed LangGraph run using the same source, output directory and settings")
    parser.add_argument("--include-tests", action="store_true",
                        help="Include test files in the analysis")
    parser.add_argument("--name", help="Project display name")
    parser.add_argument("--focus", help="Exact function name, file::function or canonical function ID")
    parser.add_argument("--batch-size", type=positive_int, default=10,
                        help="Maximum functions per token-aware batch (default 10)")
    parser.add_argument("--summary-limit", type=nonnegative_int, default=100,
                        help="Python summary selection cap (default 100; 0 = exhaustive)")
    parser.add_argument("--offline", action="store_true",
                        help="No LLM calls: retain static analysis, Graphviz diagrams and Mermaid sources")
    parser.add_argument("--workflow-max-output-tokens", type=positive_int, default=4000,
                        help="Stage-local workflow label completion budget; default 4000")
    parser.add_argument("--dataflow-max-output-tokens", type=positive_int, default=4000,
                        help="Stage-local data grouping completion budget; default 4000")
    parser.add_argument("--skip-structural-render", "--no-mermaid-render", action="store_true",
                        help="Retain Mermaid sources; only render verified Graphviz architecture")
    parser.add_argument("--legacy-icons", action="store_true",
                        help="Opt in to old external Mermaid icons. Architecture icons remain local.")
    parser.add_argument("--icons-dir", type=Path,
                        help="Optional curated local PNG icons for Graphviz architecture")
    parser.add_argument("--dpi", type=int, choices=range(72, 301), default=144,
                        metavar="72-300", help="Architecture PNG DPI")
    parser.add_argument("--max-refinement-calls", type=int, choices=(0, 1), default=1,
                        help="LangGraph: at most one extra semantic label request after fallback; 0 disables")
    parser.add_argument("--max-render-retries", type=int, choices=(0, 1), default=1,
                        help="LangGraph: at most one Graphviz-only rerender after artifact validation fails")
    parser.add_argument("--strict", action="store_true",
                        help="Exit nonzero on quality or pipeline warnings")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    if (args.checkpoint or args.resume) and (args.engine != "langgraph" or args.output_dir is None):
        print("  --checkpoint and --resume require --engine langgraph and an explicit --output-dir.")
        return 1
    if args.checkpoint or args.resume:
        if args.architecture_mode not in (None, "python"):
            print("  Durable checkpoints currently require --architecture-mode python.")
            return 1
        print("  Durable checkpoint mode: Python deep-analysis route.")
        mode = "python"
    else:
        mode = args.architecture_mode or "auto"
    if mode == "unified" and (args.focus or args.legacy_icons):
        print("  --focus and --legacy-icons require the Python route.")
        return 1
    # Preserve existing shell-provided environment variables and .env provider support.
    load_dotenv(HERE / ".env")
    config = PipelineConfig(
        source=args.source, output_root=args.output_dir.resolve() if args.output_dir else HERE,
        project_name=args.name or project_name(args.source), include_tests=args.include_tests,
        focus=args.focus, batch_size=args.batch_size, offline=args.offline,
        summary_limit=args.summary_limit,
        workflow_max_output_tokens=args.workflow_max_output_tokens,
        dataflow_max_output_tokens=args.dataflow_max_output_tokens,
        skip_structural_render=args.skip_structural_render, legacy_icons=args.legacy_icons,
        legacy_icons_path=HERE / "icon_link.json", icons_dir=args.icons_dir,
        dpi=args.dpi, strict=args.strict,
        max_refinement_calls=args.max_refinement_calls, max_render_retries=args.max_render_retries,
        architecture_mode=mode, render_pages_per_kind=args.render_pages_per_kind,
    )
    if args.engine == "langgraph":
        try:
            from src.langgraph_pipeline import build_graph  # noqa: F401
        except ImportError as exc:
            print(f"  LangGraph engine is not available: {exc}")
            print("  Install compatible dependencies: python -m pip install 'langgraph>=1,<2'")
            print("  Alternatively use --engine sequential.")
            return 1
    try:
        if not args.resume:
            ensure_fresh_outputs(config, explicit_output=args.output_dir is not None)
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"  Cannot start pipeline: {exc}")
        return 1
    return run_pipeline(config, engine=args.engine, checkpoint=args.checkpoint, resume=args.resume)


if __name__ == "__main__":
    raise SystemExit(main())
