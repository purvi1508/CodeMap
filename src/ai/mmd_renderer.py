# src/ai/mmd_renderer.py
import re
import shutil
import subprocess
from pathlib import Path
from .llm_client import create_llm
from langchain_core.messages import HumanMessage, SystemMessage
from .llm_runtime import invoke_llm

class MmdRenderer:
    """
    Converts .mmd files to PNG using @mermaid-js/mermaid-cli (mmdc).

    On failure, feeds the broken .mmd + the exact mmdc error to an LLM
    which rewrites the file. Retries up to MAX_RETRIES times per file.
    The original .mmd is always preserved as <name>.mmd.bak before any
    LLM rewrite so you can diff what changed.

    Install mmdc once:
        npm install -g @mermaid-js/mermaid-cli

    Usage:
        renderer = MmdRenderer(output_format="png", width=2400)
        renderer.render_dir("codemap/architecture")
        renderer.render_dir("diagrams")
    """

    MAX_RETRIES = 3
    MAX_TEXT_SIZE = 50_000

    _SYSTEM_FIX = """
You are a Mermaid diagram expert.
You will receive a broken Mermaid diagram source and the exact error
produced by the Mermaid CLI (mmdc) when it tried to render it.

Fix the diagram so it renders correctly. Rules:
- Keep the diagram's intent and content identical — only fix syntax
- No () inside [] node labels              e.g. [Label (Ext)] → [Label]
- No `break` statements
- No invalid node IDs (spaces → underscores, no special chars in IDs)
- subgraph labels must not contain special characters in their ID part
  e.g.  subgraph EXT [External Systems]  is fine
        subgraph EXT(External Systems)   is NOT fine
- Arrow labels must be quoted if they contain colons or special chars
  e.g.  A -->|"HTTP: JSON"| B
- sequenceDiagram participants must be declared before use
- C4Context / C4Container / C4Component must use correct C4 Mermaid syntax
- Do NOT add markdown fences (```mermaid) — return raw Mermaid source only

Respond ONLY with the corrected Mermaid source. No explanation, no markdown.
""".strip()

    def __init__(
        self,
        output_format: str = "png",
        width: int = 2400,
        background: str = "white",
        retries: int = MAX_RETRIES,
    ):
        self.output_format = output_format
        self.width = width
        self.background = background
        self.retries = retries

        self.llm = create_llm()

        self._size_flag = self._check_mmdc()

    # ── public ─────────────────────────────────────────────────────────
    @staticmethod
    def _is_syntax_error(error: str) -> bool:
        error = error.lower()

        non_repairable = (
            "unknown option",
            "maximum text size",
            "edge limit",
            "maxedges",
            "timed out",
            "timeout",
            "puppeteer",
            "failed to launch",
            "permission denied",
            "no such file",
            "command not found",
        )

        if any(marker in error for marker in non_repairable):
            return False

        syntax_errors = (
            "parse error",
            "syntax error",
            "lexical error",
            "unknown diagram type",
            "no diagram type detected",
        )

        return any(marker in error for marker in syntax_errors)

    def render_dir(
        self,
        diagrams_dir: str | Path
    ) -> dict[str, list[Path]]:

        d = Path(diagrams_dir)

        results: dict[str, list[Path]] = {
            "success": [],
            "healed": [],
            "failed": [],
            "skipped": [],
        }

        if not d.exists():
            print(f"  [MmdRenderer] Directory not found: {d}")
            return results

        for mmd_file in sorted(d.glob("*.mmd")):
            status, out = self.render_file(mmd_file)
            results[status].append(out or mmd_file)

        total = sum(len(v) for v in results.values())

        print(
            f"\n  [MmdRenderer] {d.name}/ — "
            f"{len(results['success'])} clean, "
            f"{len(results['healed'])} healed, "
            f"{len(results['failed'])} failed, "
            f"{len(results['skipped'])} skipped "
            f"(total {total})"
        )

        return results

    def render_file(
        self,
        mmd_file: str | Path
    ) -> tuple[str, Path | None]:

        mmd_file = Path(mmd_file)

        out_file = mmd_file.with_suffix(
            f".{self.output_format}"
        )

        healed = False

        print(f"\n  [MmdRenderer] ── {mmd_file.name}")

        for attempt in range(1, self.retries + 1):

            # Check diagram size before calling Mermaid CLI
            source = mmd_file.read_text(encoding="utf-8")

            source_length = (
                len(source.encode("utf-16-le")) // 2
            )

            if source_length > self.MAX_TEXT_SIZE:
                print(
                    f"    Skipped: diagram too large "
                    f"({source_length:,} UTF-16 units)."
                )
                print("    Use paginated diagrams if available.")

                return "skipped", None

            # Attempt rendering
            error = self._run_mmdc(mmd_file, out_file)

            if error is None:
                tag = "✓ healed" if healed else "✓ clean"

                print(
                    f"    attempt {attempt}: "
                    f"{tag} → {out_file.name}"
                )

                return (
                    "healed" if healed else "success",
                    out_file,
                )

            print(
                f"    attempt {attempt} failed: "
                f"{error[:120].strip()}"
            )

            # Do not use LLM for infrastructure errors
            if not self._is_syntax_error(error):
                print(
                    "    Non-syntax error detected. "
                    "Skipping LLM repair."
                )

                return "failed", None

            # Repair only actual syntax errors
            if attempt < self.retries:
                print(
                    f"    → asking LLM to fix "
                    f"(attempt {attempt}/{self.retries - 1})..."
                )

                repair_success = self._llm_fix(
                    mmd_file,
                    error,
                    attempt,
                )

                if not repair_success:
                    return "failed", None

                healed = True

            else:
                print("    All rendering attempts failed.")

        return "failed", None

    # ── mmdc runner ────────────────────────────────────────────────────

    def _run_mmdc(self, mmd_file: Path, out_file: Path) -> str | None:
        """
        Run mmdc. Returns None on success, or the error string on failure.
        """
        cmd = [
            "mmdc",
            "-i", str(mmd_file),
            "-o", str(out_file),
            self._size_flag, str(self.width),
            "--backgroundColor", self.background,
        ]
        try:
            result = subprocess.run(
                cmd,
                check=False,
                capture_output=True,
                text=True,
                timeout=60,
            )
            if result.returncode == 0 and out_file.exists():
                return None

            # Collect the most informative error available
            error = (result.stderr or result.stdout or "unknown error").strip()
            return error or f"mmdc exited with code {result.returncode}"

        except subprocess.TimeoutExpired:
            return "mmdc timed out after 60s"
        except Exception as e:
            return str(e)

    # ── LLM fixer ──────────────────────────────────────────────────────

    def _llm_fix(self, mmd_file: Path, error: str, attempt: int):
        """
        Ask the LLM to rewrite mmd_file given the mmdc error.
        Backs up the original before overwriting.
        """
        original_source = mmd_file.read_text(encoding="utf-8")

        # Keep a backup of the very first version on attempt 1
        bak = mmd_file.with_suffix(".mmd.bak")
        if attempt == 1 and not bak.exists():
            bak.write_text(original_source, encoding="utf-8")
            print(f"    backed up original → {bak.name}")

        user_prompt = (
            f"The following Mermaid diagram failed to render.\n\n"
            f"## Error from mmdc\n```\n{error}\n```\n\n"
            f"## Broken Mermaid source\n```\n{original_source}\n```\n\n"
            f"Return ONLY the corrected Mermaid source."
        )

        try:
            response = invoke_llm(
                self.llm,
                [
                    SystemMessage(content=self._SYSTEM_FIX),
                    HumanMessage(content=user_prompt),
                ],
            )

            fixed = self._clean_llm_response(response.content)

            if fixed and fixed != original_source:

                mmd_file.write_text(
                    fixed,
                    encoding="utf-8",
                )

                print(f"    LLM rewrote {mmd_file.name}")

                return True

            else:
                print("    LLM returned no usable changes.")
                return False

        except Exception as e:
            print(f"    LLM fix failed: {e}")
            return False

    @staticmethod
    def _clean_llm_response(content: str) -> str:
        """Strip markdown fences the LLM might add despite instructions."""
        content = content.strip()
        # Remove ```mermaid ... ``` or ``` ... ```
        content = re.sub(r"^```(?:mermaid)?\s*\n?", "", content, flags=re.IGNORECASE)
        content = re.sub(r"\n?```\s*$", "", content)
        return content.strip()

    # ── sanity check ───────────────────────────────────────────────────

    @staticmethod
    def _check_mmdc() -> str:
        if not shutil.which("mmdc"):
            raise EnvironmentError(
                "mmdc not found.\n"
                "Install with: npm install -g @mermaid-js/mermaid-cli"
            )

        result = subprocess.run(
            ["mmdc", "--help"],
            capture_output=True,
            text=True,
            check=True,
            timeout=15,
        )

        help_text = result.stdout + result.stderr

        if "--size" in help_text:
            return "--size"

        if "--width" in help_text:
            return "--width"

        raise EnvironmentError(
            "Unsupported Mermaid CLI: no size or width option found."
        )