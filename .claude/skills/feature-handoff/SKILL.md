---
name: feature-handoff
description: Use when a feature in this repository is finished (tests pass) and before reporting it done, or when the user asks to write or update a handoff, "viết handoff" or "bàn giao" for work that was done. Not for transferring in-progress work to another agent or worktree.
---

# Feature handoff

A handoff lets a developer or a new AI session continue a feature without this conversation. Write it in Vietnamese; keep paths, commands and identifiers as they are.

## Files

- One file per feature: `docs/handoff/YYYY-MM-DD-<feature-slug>.md`. The date is the day the file is created; the slug is the feature name or branch name in kebab-case. Follow-up fixes belong to the same feature.
- Before creating a file, list `docs/handoff/`. If a file there names the same branch in its `## Git` section or covers the same feature, update that file and keep its name.
- Then add or update this feature in the root `handoff.md` (project overview): its status row and a link to the feature file. Put new details in the feature file only; leave other overview content as it is.
- Update `docs/feature-map.md` for this feature: its files, tests, entry points and contract. Run `python -m unittest tests.test_feature_map`.
- Write the files only; commit when the user asks.

## Sources

| Content | Take it from |
|---|---|
| Branch, commits, merged/pushed | `git status`, `git log`, `git branch -vv`; without an upstream, `git ls-remote --heads origin` |
| Test and measurement numbers | output of a run made now; if not run, write "chưa chạy" |
| Run commands | commands actually executed; mark others "chưa chạy thử" |
| Decisions and reasons | this conversation, commit messages, `specs/`, `docs/superpowers/`, `.superpowers/sdd/` |
| Architecture and files | the current code |

Some sources are git-ignored: write the decision and its reason into the handoff, not only a link to them. Do not run commands that change the environment or tracked files just to verify them. If sources contradict each other, tell the user.

## Template

Every section is required. Write "Không có" when a section is empty.

```markdown
# Handoff: <tên tính năng> (DD/MM/YYYY)

<1-2 câu: tính năng làm gì, phạm vi.>

## Trạng thái
<Xong / chưa xong, theo từng phần.>

## Git
<Nhánh, các commit của tính năng, đã merge/push chưa, thay đổi chưa commit.>

## Cách chạy
<Cài đặt, chạy, test.>

## Kiến trúc và file chính
<Luồng xử lý + bảng File | Việc. Hợp đồng mà bước sau phải tuân theo.>

## Kết quả test / đo
<Lệnh, số liệu, cái gì còn trượt, số liệu đó không chứng minh điều gì.>

## Quyết định đã chốt
<Quyết định + lý do; cái đã thử rồi bỏ.>

## Giới hạn đã biết

## Việc tiếp theo

## File chỉ có trên máy
<File cần cho tính năng nhưng không nằm trong git.>
```
