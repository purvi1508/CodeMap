"""Local, stage-boundary checkpoints for CodeMap's LangGraph pipeline.

No pickle, API clients, credentials or raw ingested source are serialized.
Committed output files are backed by content-addressed local blobs. Resume
re-ingests the same source, verifies its identity, and recreates static analysis
objects without calling the LLM. Only the last uncommitted node may repeat.
Checkpoint directories are private, trusted local run data; never import one
from an untrusted third party.
"""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import asdict
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import sys
import tempfile
from uuid import uuid4

from .architecture_pipeline import PipelineState, STAGES, ingest_source

VERSION = "1.1"
DIRECTORY = ".codemap-checkpoint"
MANAGED = ("codemap", "diagrams")
REPORTS = {"codemap/pipeline_report.json", "codemap/usage_report.json",
           "codemap/graph_execution.json"}
PATH_FIELDS = ("summaries_path", "patterns_path")
COLLECTION_FIELDS = ("structural_paths", "paginated_graphs", "structural_skip")
VALUE_FIELDS = (
    "planned_summary_calls", "oversized_functions", "summary_coverage",
    "language_coverage", "code_model_fingerprint",
    "structural_manifest", "evidence", "profile", "component", "workflow",
    "dataflow", "deployment", "view_plan", "render_manifest", "quality",
    "completed_stages", "stage_trace", "warnings", "partial_reasons",
    "semantic_refinement_attempts", "render_recovery_attempts", "recovery_events",
)
USAGE_FIELDS = ("attempted_calls", "successful_calls", "failed_calls", "input_tokens",
                "output_tokens", "total_tokens", "responses_without_usage")


def canonical_json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                      allow_nan=False).encode("utf-8")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def fsync_dir(directory):
    fd = os.open(directory, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def atomic_bytes(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=".checkpoint-tmp-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(name, path)
        fsync_dir(path.parent)
    finally:
        Path(name).unlink(missing_ok=True)


def safe_relative(value):
    p = PurePosixPath(value)
    if (p.is_absolute() or p.as_posix() != value or ".." in p.parts or
            len(p.parts) < 2 or p.parts[0] not in MANAGED or "\\" in value):
        raise ValueError("Unsafe managed artifact path in checkpoint")
    return p


def relative_path(path, config):
    rel = Path(path).resolve().relative_to(config.output_root.resolve()).as_posix()
    safe_relative(rel)
    return rel


def fingerprint(config):
    # Hash configuration rather than storing potentially sensitive source URLs.
    settings = asdict(config)
    for key, value in settings.items():
        if isinstance(value, Path):
            settings[key] = str(value.resolve())
    model_env = {k: os.getenv(k, "") for k in (
        "LLM_PROVIDER", "LLM_MODEL", "LLM_BASE_URL", "OPENAI_MODEL", "OPENAI_BASE_URL",
        "GROQ_MODEL", "XAI_MODEL", "GROK_MODEL", "LLM_MAX_INPUT_TOKENS",
        "LLM_MAX_OUTPUT_TOKENS", "LLM_TPM_LIMIT", "LLM_RPM_LIMIT",
        "LLM_SUMMARY_WORKERS", "LLM_SUMMARY_TOKENS_PER_FUNCTION",
        "LLM_SUMMARY_MAX_RECOVERY_CALLS", "LLM_COMPONENT_MAX_CALLS",
        "LLM_PATTERN_MAX_CANDIDATES", "LLM_PATTERN_MAX_CALLS",
        "CODEMAP_HIERARCHY_RENDER_LIMIT", "LLM_DIAGRAM_MAX_CALLS",
    )}
    # Resume only with the same implementation, not after modifying pipeline
    # code or changing Python AST behavior across Python releases.
    src = Path(__file__).resolve().parent
    code = [(p.relative_to(src).as_posix(), digest(p.read_bytes()))
            for p in sorted(src.rglob("*.py")) if p.is_file()]
    return digest(canonical_json({"config": settings, "model_settings": model_env,
                                  "python": list(sys.version_info[:3]), "code": code}))


def source_identity(ingestion):
    entries = []
    seen = set()
    for info in ingestion.files:
        rel = Path(info.relative_path).as_posix()
        if (rel in seen or Path(rel).is_absolute() or ".." in Path(rel).parts):
            raise ValueError("Checkpoint requires unique relative source paths")
        seen.add(rel)
        content = info.content
        entries.append({"relative": rel, "path": str(info.path),
                        "type": info.file_type.name, "size": info.size_bytes,
                        "lines": info.lines_of_code,
                        "sha256": digest(content.encode("utf-8")) if isinstance(content, str) else None})
    git = getattr(ingestion.metadata, "git_info", None) or {}
    # Ignore temporary clone paths and scan order when checking identity.
    identities = [{k: v for k, v in item.items() if k != "path"} for item in entries]
    identity = digest(canonical_json({
        "files": sorted(identities, key=lambda f: f["relative"]),
        "source_type": ingestion.metadata.source_type.name,
        "commit": git.get("commit"),
    }))
    # Retain path mapping/order, not source text. Git clone paths are temporary;
    # remapping preserves the original analyzer's canonical identifiers.
    return {"identity": identity, "files": [{"relative": i["relative"], "path": i["path"]}
                                             for i in entries]}


def snapshot_state(state):
    result = {key: getattr(state, key) for key in VALUE_FIELDS}
    for field in PATH_FIELDS:
        value = getattr(state, field)
        result[field] = relative_path(value, state.config) if value is not None else None
    for field in COLLECTION_FIELDS:
        values = getattr(state, field)
        paths = [relative_path(p, state.config) for p in values]
        result[field] = sorted(paths) if isinstance(values, set) else paths
    return result


def restore_state(config, data):
    expected = set(VALUE_FIELDS + PATH_FIELDS + COLLECTION_FIELDS)
    if set(data) != expected:
        raise ValueError("Checkpoint state schema differs; start a new run")
    state = PipelineState(config)
    for key in VALUE_FIELDS:
        setattr(state, key, data[key])
    keys = [s[0] for s in STAGES]
    completed = state.completed_stages
    if not isinstance(completed, list) or completed != keys[:len(completed)]:
        raise ValueError("Checkpoint has an invalid completed-stage prefix")
    trace = state.stage_trace
    if not isinstance(trace, list) or [r.get("stage") for r in trace if not r.get("optional")] != completed:
        raise ValueError("Checkpoint stage trace does not match completed stages")
    seen = set()
    for row in trace:
        key = row["stage"]
        if key in seen:
            raise ValueError("Checkpoint contains duplicate stage execution")
        if row.get("optional"):
            if key not in {"refine_dataflow", "recover_render"}:
                raise ValueError("Unknown checkpoint recovery node")
            predecessor = "dataflow" if key == "refine_dataflow" else "validate"
            if predecessor not in seen or (key == "refine_dataflow" and "deployment" in seen):
                raise ValueError("Invalid recovery order")
            if row.get("status") == "interrupted":
                raise ValueError("Interrupted recovery cannot be committed")
        elif row.get("status") != "completed":
            raise ValueError("Checkpoint includes an incomplete core stage")
        seen.add(key)
    for field in PATH_FIELDS:
        value = data[field]
        setattr(state, field, config.output_root / safe_relative(value) if value is not None else None)
    for field in COLLECTION_FIELDS:
        paths = [config.output_root / safe_relative(value) for value in data[field]]
        setattr(state, field, paths if field == "structural_paths" else set(paths))
    state.current_stage = None
    return state


def usage_counts(raw):
    return {key: int(raw.get(key, 0) or 0) for key in USAGE_FIELDS}


def sum_usage(a, b):
    return {key: a.get(key, 0) + b.get(key, 0) for key in USAGE_FIELDS}


class CheckpointStore:
    def __init__(self, config, *, resume=False):
        self.config = config
        self.root = config.output_root.resolve()
        self.directory = self.root / DIRECTORY
        self.manifest = self.directory / "latest.json"
        self.blobs = self.directory / "blobs"
        self.resume = resume
        self.base_usage = usage_counts({})
        self.identity = None
        self.last_completed = []
        self._fingerprint = None

    @contextmanager
    def locked(self):
        # A real OS lock is released on process death, including SIGKILL.
        # POSIX support covers macOS and Linux; fail explicitly on Windows.
        try:
            import fcntl
        except ImportError as exc:
            raise RuntimeError("Checkpoint locking requires macOS or Linux") from exc
        if self.root == Path(__file__).resolve().parents[1]:
            raise ValueError("Checkpointing requires a separate explicit output directory")
        local = Path(self.config.source)
        if local.is_dir() and self.root.is_relative_to(local.resolve()):
            raise ValueError("Checkpoint output must be outside the local source directory")
        if self.resume:
            if not self.directory.is_dir() or self.directory.is_symlink():
                raise ValueError("No compatible checkpoint directory; start with --checkpoint")
        else:
            self.root.mkdir(parents=True, exist_ok=True)
            if any(p.name not in MANAGED for p in self.root.iterdir()):
                raise ValueError("Checkpoint start requires a fresh output directory")
            for name in MANAGED:
                p = self.root / name
                if p.exists() and (p.is_symlink() or not p.is_dir() or any(p.iterdir())):
                    raise ValueError("Checkpoint start requires empty managed output directories")
            self.directory.mkdir(mode=0o700)
        if self.blobs.is_symlink():
            raise ValueError("Unsafe checkpoint blob directory")
        self.blobs.mkdir(mode=0o700, exist_ok=True)
        lock_path = self.directory / "run.lock"
        if lock_path.is_symlink():
            raise ValueError("Unsafe checkpoint lock file")
        fd = os.open(lock_path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        try:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise RuntimeError("Another CodeMap process owns this run") from exc
            self._fingerprint = fingerprint(self.config)
            yield self
        finally:
            os.close(fd)

    def _snapshot_files(self):
        files = {}
        for name in MANAGED:
            base = self.root / name
            if base.is_symlink() or not base.is_dir():
                raise ValueError("Unsafe/missing managed output directory")
            for path in sorted(base.rglob("*")):
                if path.is_symlink():
                    raise ValueError("Checkpoint cannot capture symlinked output")
                if path.is_dir():
                    continue
                if not path.is_file():
                    raise ValueError("Checkpoint cannot capture special output files")
                rel = path.relative_to(self.root).as_posix()
                safe_relative(rel)
                if rel in REPORTS:
                    continue
                # Output artifacts are bounded by the current render budgets.
                data = path.read_bytes()
                sha = digest(data)
                blob = self.blobs / sha
                if blob.is_symlink():
                    raise ValueError("Unsafe checkpoint blob")
                if not blob.exists():
                    atomic_bytes(blob, data)
                elif not blob.is_file() or digest(blob.read_bytes()) != sha:
                    raise ValueError("Checkpoint artifact storage is corrupt")
                files[rel] = sha
        return files

    def commit(self, state):
        from .ai.llm_runtime import get_usage_stats
        if self._fingerprint is None:
            raise RuntimeError("Checkpoint store is not locked")
        if state.ingestion is not None and self.identity is None:
            self.identity = source_identity(state.ingestion)
        if "ingest" in state.completed_stages and self.identity is None:
            raise RuntimeError("Cannot checkpoint completed ingestion without source identity")
        for folder in MANAGED:
            (self.root / folder).mkdir(exist_ok=True)
        document = {
            "schema_version": VERSION, "config_fingerprint": self._fingerprint,
            "source": self.identity, "state": snapshot_state(state),
            "artifacts": self._snapshot_files(),
            "committed_usage": sum_usage(self.base_usage, usage_counts(get_usage_stats())),
        }
        # Self-check accidental edits/truncation. This is an integrity check,
        # not authentication; do not trust externally supplied checkpoints.
        envelope = {"payload": document, "sha256": digest(canonical_json(document))}
        atomic_bytes(self.manifest, canonical_json(envelope))
        self.last_completed = list(state.completed_stages)

    def _read(self):
        if not self.manifest.is_file() or self.manifest.is_symlink():
            raise ValueError("No committed checkpoint found")
        envelope = json.loads(self.manifest.read_text(encoding="utf-8"))
        document = envelope["payload"]
        if envelope["sha256"] != digest(canonical_json(document)):
            raise ValueError("Checkpoint integrity check failed")
        if document["schema_version"] != VERSION:
            raise ValueError("Incompatible checkpoint format")
        if document["config_fingerprint"] != self._fingerprint:
            raise ValueError("Checkpoint configuration, CodeMap source, Python or model settings changed; start a new run")
        return document

    def _restore_outputs(self, files):
        # Verify all blobs and prepare a replacement tree before touching
        # existing outputs. Preserve prior attempt files/diagnostics in an
        # archive rather than deleting user modifications.
        archive = self.directory / "previous-attempts" / uuid4().hex
        if archive.parent.is_symlink():
            raise ValueError("Unsafe previous-attempts directory")
        temp = Path(tempfile.mkdtemp(prefix="restore-", dir=self.directory))
        try:
            for name in MANAGED:
                (temp / name).mkdir()
            for rel, sha in files.items():
                relative = safe_relative(rel)
                if (not isinstance(sha, str) or len(sha) != 64 or
                        any(c not in "0123456789abcdef" for c in sha)):
                    raise ValueError("Invalid checkpoint artifact digest")
                blob = self.blobs / sha
                if blob.is_symlink() or not blob.is_file():
                    raise ValueError("Checkpoint artifact missing")
                data = blob.read_bytes()
                if digest(data) != sha:
                    raise ValueError("Checkpoint artifact integrity check failed")
                destination = temp / relative
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_bytes(data)
            for name in MANAGED:
                old = self.root / name
                if old.is_symlink() or (old.exists() and not old.is_dir()):
                    raise ValueError("Unsafe managed output location")
            archive.mkdir(parents=True, mode=0o700)
            for name in MANAGED:
                old = self.root / name
                if old.exists():
                    old.rename(archive / name)
                (temp / name).rename(old)
            fsync_dir(self.root)
        finally:
            shutil.rmtree(temp)

    def restore(self):
        from .analyzers.language_registry import build_project_model
        from .analyzers.python_adapter import prepare_python_analysis
        document = self._read()
        state = restore_state(self.config, document["state"])
        self.identity = document["source"]
        if "ingest" in state.completed_stages:
            print("  Verifying source snapshot (no LLM requests)...")
            ingestion = ingest_source(self.config)
            observed = source_identity(ingestion)
            if not self.identity or self.identity["identity"] != observed["identity"]:
                raise ValueError("Source snapshot changed; resume refused to prevent mixing results")
            by_path = {Path(f.relative_path).as_posix(): f for f in ingestion.files}
            ordered = []
            for row in self.identity["files"]:
                item = by_path[row["relative"]]
                item.path = Path(row["path"])
                ordered.append(item)
            ingestion.files[:] = ordered
            state.ingestion = ingestion
            if "analyze" in state.completed_stages:
                # Rehydrate AST-backed objects without repeating the analysis
                # stage's artifact writes or any provider operation.
                project = build_project_model(ingestion)
                if (project.fingerprint() != state.code_model_fingerprint or
                        project.coverage != state.language_coverage):
                    raise ValueError("Language model changed since the committed analysis; resume refused")
                state.project_model = project
                state.analysis = prepare_python_analysis(ingestion, project, focus=self.config.focus)
        elif self.identity is not None:
            raise ValueError("Checkpoint source exists without completed ingestion")
        # Validate all blobs and reconstruct original output files only after
        # configuration/source checks pass; the previous attempt is archived.
        self._restore_outputs(document["artifacts"])
        self.base_usage = usage_counts(document["committed_usage"])
        self.last_completed = list(state.completed_stages)
        print(f"  Resuming from {len(state.completed_stages)}/{len(STAGES)} committed core stages.")
        return state
