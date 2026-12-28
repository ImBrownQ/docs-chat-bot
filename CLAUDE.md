# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

- Venv lives in `.venv/` (gitignored). Activate: `source .venv/bin/activate`

### Run

- Index documents: `python -m ingestion.index [--force] [--kind <Hợp đồng|Pháp lý|Bảng giá|Khác>] [file|folder ...]` (default `data/`)
- Ask one question: `python -m generation.ask "câu hỏi"`
- UI: `streamlit run ui/app.py` (open http://localhost:8501; run from the project folder to read `.streamlit/config.toml`)
- Needs Ollama (`ollama serve`, models `bge-m3` and `qwen3.5:9b-mlx`) and Qdrant (`docker compose up -d qdrant`); setup details in `README.md`.

### Tests

- Unit and UI tests: `python -m unittest discover -s tests` (no Ollama, Docker or network; Qdrant runs in memory)
- Live Qdrant: `RUN_QDRANT=1 python -m unittest tests.test_qdrant_live -v` (needs `docker compose up -d qdrant`)
- E2E: `RUN_E2E=1 python -m unittest tests.test_e2e tests.test_e2e_upload -v` (after `python -m playwright install chromium`; needs Ollama, Qdrant, a loaded store and `TESSDATA_PREFIX`)
- Eval commands are in `README.md`.

### Lint and type check

- Lint: `ruff check .`
- Type check: `ty check ingestion retrieval generation ui conversations`
- Both tools are pinned in `[project.optional-dependencies] dev` and `requirements.lock`; CI runs them in `.github/workflows/ci.yml`.

### Shell Output

- If a command's output would exceed 50 lines, write it to a file and read only the error/failure part.
- Do not `cat` entire large files; search with `rg` and read only the relevant section.
- Skip `node_modules`, `dist`, `build`, and lock files (in searches, greps and diffs).
- Tests: show only failing tests.

## Architecture

Planned pipeline (see `README.md`, `specs/project-structure.md`):

`data/` → `ingestion/` (parse, chunk, embed, store in vector DB) → `retrieval/` (hybrid search, rerank later) → `generation/` (build prompt, call LLM) → `api/` (FastAPI) → `ui/` (Streamlit); `eval/` holds sample questions + expected answers.

- **IMPORTANT:** To find a feature, you MUST read `handoff.md` first (feature list, status, link to each detail file) before running any shell search; do not explore with repeated shell calls.
- Feature map: `docs/feature-map.md` lists each feature's files, tests and contracts. Read it when a task touches several files or you do not know which feature owns the code, then query `codegraph_explore` with the paths/symbols it names. Update it when adding, removing or renaming files (`tests/test_feature_map.py` checks it).
- `pyproject.toml` lists packages explicitly (`[tool.setuptools] packages = [...]`). A new top-level package must be added there.
- `data/` has sample docs (PDF + DOCX) with Vietnamese content; expect Vietnamese text in parsing, chunking, and eval.

## Conventions

- README and specs are in Vietnamese; keep docs consistent with that.
- Plans go in `docs/plans/<date>-<name>.md` (e.g. `docs/plans/2026-12-28-remove-report.md`). Never write plan files to `~/.opencode/plan` or any global directory.
- When a feature is finished (tests pass), run the `feature-handoff` skill before reporting it done. It writes `docs/handoff/<date>-<feature>.md` and updates the overview in `handoff.md`.

### Git

- Branch name: `prefix/name-of-branch`. Prefix is the change type (`feat`, `fix`, `docs`, `refactor`, `test`, `chore`); name is kebab-case. Example: `feat/chunking`.
- Commit message: `prefix(scope): summary`, 1-2 short lines stating the main change. Prefix as in the branch name; scope is the area touched (e.g. `ingestion`, `eval`). Example: `feat(ingestion): add chunking`. No body beyond that, no signature or `Co-Authored-By` trailer.

### Coding rules

Priority: readable and easy to follow over short or clever. Apply to new code and to code being changed; do not refactor untouched code just to comply.

**Readability**

- Write step-by-step code with named intermediate variables. Do not pack several steps (filter + transform + aggregate) into one expression.
- Comprehensions: one `for`, at most one `if`. No nested or chained ones, no walrus inside them. Otherwise write a plain loop.
- No `lambda` assigned to a name, no logic hidden in nested closures; use a named module-level function.
- Prefer early return over nested `if`. Max 2-3 levels of nesting.
- Descriptive names, no cryptic abbreviations (`line`, not `ln`). Magic numbers become named constants.

**File and function size**

- One module, one responsibility (e.g. parsing, cleaning, chunking, embedding, storage are separate files). Never put everything in one file.
- Split a file past ~200 lines, a function past ~40 lines.
- Entry points (CLI, API routes, UI) only wire things together; logic lives in library modules.
- Importing a module must have no side effects; scripts go under `if __name__ == "__main__":`.

**Folder structure**

- Group small files of the same domain/scope into a sub-folder (e.g. `ingestion/pdf/`). Do not leave files from several domains mixed in one large folder.
- Inside a domain sub-folder, drop the redundant prefix (`ingestion/pdf/tables.py`, not `ingestion/pdf/pdf_tables.py`).
- Code shared by several domains stays outside the domain sub-folders.
- Every sub-folder has an `__init__.py` and is added to `packages` in `pyproject.toml`.

**Reuse**

- Search the existing packages before writing a helper. Logic needed in two places moves to one shared module and is imported, never copied.
- Put shared code in the package that owns the concept. A new shared top-level package must be added to `pyproject.toml`.

**Dependencies**

- If a proven, maintained package already solves the problem (e.g. file parsing, vector search, HTTP, LLM clients), use it instead of writing your own.
- If the feature is small with little logic, write it yourself (stdlib first). Do not pull in a large package to use one function of it.
- Check the stdlib and the already-installed dependencies before adding a new one. Declare every new dependency in `pyproject.toml`.
- Use stable releases only (no alpha, beta, rc or dev versions).
- Pin exact versions in `pyproject.toml` (`package==1.2.3`); no unpinned, `>=` or `~=` specifiers.
- Lock transitive dependencies in `requirements.lock` (`pip freeze --exclude-editable > requirements.lock`) and install with `pip install -r requirements.lock`.
- Upgrade only on purpose: one package at a time, read its changelog, run the tests, then update `pyproject.toml` and the lock file together.

**SOLID**

- Single responsibility: a function or class has one reason to change.
- Open/closed: add a new file format, retriever or LLM provider by adding an implementation, not by growing `if/elif` chains in existing code.
- Liskov: implementations of the same interface take the same inputs, return the same types and raise the same errors.
- Interface segregation: keep `Protocol`s small; callers depend only on the methods they use.
- Dependency inversion: pipeline code receives the embedder, vector store and LLM client as parameters; it does not construct vendor SDKs itself.
- Add a `Protocol` only at those swappable boundaries or once a second implementation exists. No speculative abstractions elsewhere.

**Tests**

- Tests live in `tests/test_<module>.py` and use `unittest`.
- Follow TDD: write the failing test first, then implement. Run lint and tests after every change; show evidence before claiming done.

## Working rules

- Communicate in Vietnamese (with diacritics). Code, commit messages and PR descriptions in English.
- Reply concisely, with plain wording, focused on the problem.
- Search the codebase before every decision; do not guess paths, names or endpoints. When unsure, say so.
- Do only what was asked; do not add features, refactors or comments outside scope.
- Before adding a helper, search for an existing one. Move shared logic to one module instead of copying it.
- Only commit or push when the user explicitly asks. Never run destructive git operations on uncommitted changes.
- In repositories with `.codegraph/`, use `codegraph explore` before grep/find or reading files.
- Prefer smaller, focused changes: split unrelated features into separate commits/PRs.
