# Persistent run storage

CodeMap analysis and guide creation can take a long time, especially when summarizing every Python function online. Save all artifacts, not just screenshots or the final HTML. Keep the Git repository for software, documentation, tests and selected benchmark evidence, and store generated runs separately.

## Create a new persistent run

From the CodeMap root, with its virtual environment activated and a provider configured in a private `.env` (for online analysis):

```bash
export CODEMAP_STORE="$HOME/CodeMapData/runs"
mkdir -p "$CODEMAP_STORE"
chmod 700 "$CODEMAP_STORE"

export SRC="$(cd ../rlm-example && pwd)"
export RUN="$CODEMAP_STORE/rlm-$(date +%Y%m%d_%H%M%S)"
export GUIDE="$RUN/guide"

python setup.py "$SRC" --engine langgraph --architecture-mode python \
  --focus 'src/rlm/core.py::RLM.acomplete' --name RLM \
  --summary-limit 0 --checkpoint --skip-structural-render \
  --output-dir "$RUN"

python -m src.replay_diagrams --run-dir "$RUN" --output-dir "$GUIDE" --online
open "$GUIDE/CodeMap_Replay.html"
```

Use `xdg-open` on Linux. Run the stages separately: check the pipeline and summary diagnostics before deciding whether a partial run has enough evidence to build a guide. A quality pass does not guarantee a fully successful pipeline. Remove `--online` for an offline guide, or add `--offline` to the baseline to avoid provider requests entirely. The guide directory must not exist before replay. Keep source checkout unchanged if resuming a checkpoint.

## Preserve existing expensive runs

Stop any writers before copying. From the repository root:

```bash
export CODEMAP_STORE="$HOME/CodeMapData/runs"
mkdir -p "$CODEMAP_STORE"
chmod 700 "$CODEMAP_STORE"
# Copy, do not delete; retain unique existing run directories.
rsync -a --ignore-existing runs/ "$CODEMAP_STORE/"
du -sh "$CODEMAP_STORE"
find "$CODEMAP_STORE" -name 'CodeMap_Replay*.html'
```

Inspect the copied runs before removing local duplicates. Preserve baseline and replay directories together if they were originally created separately. Keep checkpoints, evidence, function summaries, reports, diagrams, source revision and configuration metadata. Do not copy API keys or the checkout's `.env` into public artifacts.

## Reopen, rebuild, or resume

| Need | Action | New provider calls |
| --- | --- | --- |
| Read completed guide | Open the saved `CodeMap_Replay.html` | None |
| Rebuild Python diagrams | `python -m src.replay_diagrams --run-dir "$RUN" --output-dir "$NEW_GUIDE"` | None |
| Refresh guide explanations | Add `--online` to replay | Bounded guide requests |
| Resume interrupted checkpointed baseline | Repeat original setup command with `--resume` instead of `--checkpoint` | Remaining work may call provider |
| Reuse compatible summaries | Set `CODEMAP_REUSE_RUN` to the previous baseline root and use a fresh output directory | Missing summaries and other AI stages may call provider |

Summary reuse checks Python file fingerprints and complete summary records for the selected identities; it is not a whole-run cache. It does not automatically compare provider/model and prompt versions, so only reuse summaries under compatible settings. A changed source, provider/model, pipeline version or analysis settings can invalidate results. Do not treat older AI prose or static candidate paths as verified runtime behavior.

## Preparing for a hosted website

The current workspace is intended for trusted local use. For a future live deployment:

- Mount durable volume or use private artifact storage, independent of application/container releases.
- Index successful and partial runs by repository identity, exact commit or content digest, CodeMap version, analysis route, focus, selection/test settings and provider/model/prompt configuration. Keep completion status and quality metadata separately.
- Let background workers create new runs in unique directories; publish a result only after its required artifacts are checked. Never overwrite a running job or pretend a partial run is complete.
- Reopen a matching saved guide rather than starting another expensive analysis; changes to relevant inputs require reevaluation. The automatic catalog, job scheduler and cache lookup are future work.
- Authenticate users, authorize access to each repository and artifact, validate untrusted input, isolate analysis workers, enforce quotas, and keep provider credentials on the server. Review generated HTML and JSON before public publication.
- Back up the storage independently of Git and verify restore. Do not expose the current local workspace directly to the internet.

A Git commit changes the checked-out product code; it should not destroy users' saved analyses.
