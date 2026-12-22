# Changelog

## 0.2.0 (2026-12-22)

- Generated output defaults to a timestamped file in Downloads/cliolens.
  Use --here, --output-dir, or CLIOLENS_OUTPUT_DIR to choose another
  destination. Use --no-timestamp for a stable filename.
- Exclude common secrets and previous context dumps by default. Add
  --include-secrets to include secret files, and show the destination in
  dry runs.
- Fix file counts, directory symlink handling, protected paths, UTF-16
  detection, oversized line truncation, and empty tree branches.
- Add language mappings and show the largest content contributors in the summary.

Migration: use `-o "cliolens project context.md"` for the 0.1 output path.
