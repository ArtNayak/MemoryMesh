# ADR-0019 Graphify installed as the token-saving hook
Status: Accepted (done in session 1)

- Upstream: github.com/Graphify-Labs/graphify, installed via PyPI `graphifyy` 0.9.17 (`graphify.exe` in `%APPDATA%\Python\Python313\Scripts`).
- Project-scoped install: `graphify claude install --project` wrote `.claude/skills/graphify/`, `.claude/settings.json` (PreToolUse hooks: Bash search + Read|Glob → `graphify hook-guard`), and a rules section in `CLAUDE.md`. `graphify hook install` added git post-commit / post-checkout hooks that rebuild the graph (AST-only, no API cost) and a merge driver for `graphify-out/graph.json`.
- Use: `graphify query "<q>"`, `path`, `explain`; `graphify update .` after code edits. Build the first graph after P1 (before then there is no code). Ignored: `graphify-out/cache/`.
- Strict mode (`GRAPHIFY_HOOK_STRICT=1`) is off; nudges are advisory. Mechanism is PreToolUse (fires before search/read tool calls) — graphify has no per-prompt hook.
