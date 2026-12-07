# Save for Later Implementation Plan

**Goal**  
Let dashboard users save and revisit individual stories in the same browser.

**Spec**  
[Save for Later](../specs/2026-12-07-save-for-later-design.md)

- Add a versioned local storage list in `web/app.js`. Read it by original digest story ID and store a full snapshot on save. Preserve newest-saved order and handle unavailable storage.
- Add controls to the shared story card renderer and synchronize the buttons for every visible copy. Preserve the original story ID when Weekly Recap assigns a group-specific DOM ID.
- Add the Saved Stories navigation and route. Render saved snapshots independently of the daily data request. Show empty and storage-error states. Document the browser-local behavior in the README.
- Verify persistence, deduplication, removal, source preservation and unavailable storage using a deterministic browser-state fixture. Run existing tests and commit the implementation separately.
