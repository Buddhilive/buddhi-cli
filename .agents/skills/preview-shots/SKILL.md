---
name: preview-shots
description: Open image shots (screenshots, snapshot baselines, montages, renders) in ONE macOS Preview window for review. Use when the user asks to view shots in Preview or Finder, or after creating visual artifacts.
---

# Preview Shots

Show review-worthy images in a single Preview window so the user can step through them.

## Workflow

1. **Curate the set**: Pick the smallest set of images that lets the user judge the change. Include changed baselines, the integrated result, and any reference image. If the user named specific shots, open only those shots.
2. **One window**: Open all files with a single `buddhi / OS image viewer or Antigravity artifact preview (Windows: Start-Process, macOS: open -a Preview, Linux: xdg-open) <path> <path> ...` call. One `open` call puts every file in one window with a thumbnail sidebar. Separate calls open separate windows.
3. **Caption them**: List one line per shot describing what each image shows.

## Rules

- macOS only (`open`). Pass absolute or repo-root-relative paths.
- Order the files most-important-first. Preview shows the first file on open.
- Review saved PNG or GIF artifacts instead of live Chrome. Run exact regression capture headless by default. Open Chrome only when the user asks for a live browser or when reproducing a headful-only bug.
- **One set at a time**: Close open windows before opening a new set: `osascript -e 'tell application "Preview" to close every window'`.
- **Close on unattended proceed**: If you opened shots for non-blocking review and move on without a user reply, quit Preview afterward: `osascript -e 'quit app "Preview"'`. Keep at most one set open, and leave none open after passing the checkpoint.
