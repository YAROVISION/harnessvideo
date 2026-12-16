# Projects, Preflight, Delivery, Batch & Revisions Reference

YAROVISION voice includes local production workflows (previously Pro-tier specs, now implemented in the backend and exposed via MCP + REST).

## 1. Project Inspection & Preflight

- `list_projects(limit=30)` and `get_project(project_id)` inspect saved studio projects (states > 20 KB are summarized with `state_omitted`).
- **Preflight check (REST):** `POST /api/projects/{project_id}/preflight` validates voice bindings, segment readiness, and missing assets before final render/delivery.

## 2. Delivery Packages

- `export_delivery_package` packages master audio, stems, subtitles, and a manifest into a structured delivery bundle.
- Always verify `preflight` or project readiness before exporting a final delivery package.

## 3. Batch Automation & Reports

- `list_batch_presets` retrieves saved batch automation presets (naming templates, output formats).
- `create_batch_report` generates structured execution reports in `json`, `csv`, or `html` format.

## 4. Project Revision History

- `list_project_revisions(project_id)` — lists saved snapshots (`0021_project_revisions`).
- `create_project_revision` — creates a checkpoint before risky batch edits or voice swaps.
- `compare_project_revisions` — diffs two revisions.
- `restore_project_revision(project_id, revision_id)` — rolls back to a prior snapshot.
