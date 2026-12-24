# AGENTS.md

This file provides guidance to AI agents (Claude Code, Codex, and others) when working in this repository. It combines the global agent rules and the project rules.

## General Rules

### Language
- Communicate in Vietnamese (with diacritics). Code, commit messages, and PR descriptions in English.

### Response Style
- Reply concisely, with just enough information.
- Use plain, easy-to-understand wording.
- Focus on the problem to solve; no rambling or wordiness.

### Anti-Hallucination
- MUST grep/search the codebase before EVERY decision. Do not guess file paths, function names, or API endpoints.
- Use context7 to look up library docs instead of answering from training data.
- When unsure → say so explicitly instead of guessing.

### Code Discipline
- Do only what was asked. Do not add features, refactors, or improvements outside scope.
- Do not add comments, docstrings, or type annotations to unchanged code.
- DRY, YAGNI. Three identical lines are better than a premature abstraction.

### Reuse First
- BEFORE creating any new function, widget, helper, or utility → MUST grep the codebase for an existing implementation.
- Prefer existing utils, widgets, and extensions in the project (packages/core, packages/ui).
- If something new is truly necessary → MUST state why the existing one cannot be used.
- NEVER default to creating something new before searching.

### Development Method
- TDD is the default method. Write the test first, watch it fail, then implement.
- Do not write production code without a failing test.

### Verification
- Run lint/tests AFTER EVERY code change. Do not claim "done" without verifying.
- Evidence before assertions — show output before saying "works".

### Git Commit/Push Discipline
- ONLY `git commit` or `git push` when the user explicitly asks. Do not auto-commit/push after changing code.
- Default: leave changed files in the working tree; wait for the user to ask before committing/pushing.
- NEVER `git reset --hard` / destructive operations with uncommitted changes in the working tree — it would lose the user's work. Warn + confirm first.

### CodeGraph
In repositories indexed by CodeGraph (a `.codegraph/` directory exists at the repo root), reach for it BEFORE grep/find or reading files when you need to understand or locate code:

- **MCP tool** (when available): `codegraph_explore` answers most code questions in one call — the relevant symbols' verbatim source plus the call paths between them, including dynamic-dispatch hops grep can't follow. Name a file or symbol in the query to read its current line-numbered source. If it's listed but deferred, load it by name via tool search.
- **Shell** (always works): `codegraph explore "<symbol names or question>"` prints the same output.

If there is no `.codegraph/` directory, skip CodeGraph entirely — indexing is the user's decision.

## Commands

- Venv lives in `.venv/` (gitignored). Activate: `source .venv/bin/activate`

### Shell Output

- If a command's output would exceed 50 lines, write it to a file and read only the error/failure part.
- Do not `cat` entire large files; search with `rg` and read only the relevant section.
- Skip `node_modules`, `dist`, `build`, and lock files (in searches, greps and diffs).
- Tests: show only failing tests.

## Architecture

Planned pipeline (see `README.md`, `specs/project-structure.md`):

`data/` → `ingestion/` (parse, chunk, embed, store in vector DB) → `retrieval/` (hybrid search, rerank later) → `generation/` (build prompt, call LLM) → `api/` (FastAPI) → `ui/` (Streamlit); `eval/` holds sample questions + expected answers.

- Feature map: `docs/feature-map.md` lists each feature's files, tests and contracts. Read it when a task touches several files or you do not know which feature owns the code, then query `codegraph_explore` with the paths/symbols it names. Update it when adding, removing or renaming files (`tests/test_feature_map.py` checks it).
- `pyproject.toml` lists packages explicitly (`[tool.setuptools] packages = [...]`). A new top-level package must be added there.
- `data/` has sample docs (PDF + DOCX) with Vietnamese content; expect Vietnamese text in parsing, chunking, and eval.

## Conventions

- README and specs are in Vietnamese; keep docs consistent with that.
- When a feature is finished (tests pass), run the `feature-handoff` skill (`.claude/skills/feature-handoff/SKILL.md`) before reporting it done. It writes `docs/handoff/<date>-<feature>.md` and updates the overview in `handoff.md`.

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
