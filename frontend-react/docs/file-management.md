# Server File Management

`FileBrowserScreen` keys the browser by server. Navigation, selection and pagination belong to `useFileBrowser`. The hooks in `useFileDialogs.tsx` own rename, compression and archive replacement targets, submission and dialogs. Closing a dialog leaves accepted server work running.

Per-server file browser, editor, search, upload, and ownership-repair UI. Reached from a server's overview at `/server/{id}/files`. Batch selection, snapshot scope and browser directory export are described in [file-operations.md](file-operations.md).

## Layout

```
┌────────────────────────────────────────────────┐
│ FileBreadcrumb · FileToolbar                  │
│ (upload/create/repair…)                       │
├────────────────────────────────────────────────┤
│ FileSearchBox (basic in-folder)                │
├────────────────────────────────────────────────┤
│                                                │
│  FileTable (current directory)                 │
│  └ row click → navigate into folder /          │
│    open file in editor                         │
│                                                │
└────────────────────────────────────────────────┘
```

URL is the source of truth: `?path=<dir>&q=<query>&regex=<bool>`. Reload preserves location and search state.
Breadcrumb ancestors, the parent-directory control and table directory names are links: ordinary navigation clears filters and selection, while native new-tab navigation leaves the source state intact. Editable file names retain their editor action.

Upload, conflict and deep-search trees share the feature's `pathTree.ts` pure
builder and key traversal. Callers supply their path segments: uploads and
conflicts retain relative paths, while search rows retain leading-slash keys.
Input order and the first node's payload and leaf identity are preserved. Rows
keep their separate interactions: upload rows expand, conflict arrows expand
without changing overwrite selection, and search rows navigate while expanding
directories. Search results and changed highlight patterns expand the result
tree automatically. Deep-search navigation combines the selected path with the
captured search root; file-name clicks use literal filenames, and virtual directory
name clicks preserve the search expression. Checkboxes select actual matches;
group checkboxes aggregate matching descendants without navigating. Result names
are links, with a separate new-tab icon beside each name. Ordinary clicks retain
navigation, directory expansion and dialog closure; middle-click, modified-click
and explicit new-tab links preserve the source dialog, checked paths, draft and
expanded nodes. Names, expanders, checkboxes and new-tab icons are separate
controls. Links use the same captured destination as ordinary navigation:
editable and binary files both open their parent directory with a literal name
filter, without automatically opening an editor or starting a download. File
icons require only name and type, so tree rows do not invent timestamps or other
file metadata.

Game-port self-check remediation links to `/server/<encoded-server-id>/files?path=%2F&q=server.properties&regex=false`. `/` is the server data root. The search input and results follow URL changes, including browser back/forward; literal search keeps the dot from acting as a regex wildcard. Users open the file through the normal editor, which retains its Compose-override reminder. The route uses the existing session guard and server/file error handling.

## Ownership repair

`FileToolbar.tsx` exposes a confirmed "修复文件所有权" action at the top of the file manager. The mutation calls `POST /servers/{id}/files/ownership/restore`, receives a `task_id`, and `useFileBrowser` observes it through the shared task SSE with `useTask(task_id)`. The backend task recursively sets every file in the server data directory to the UID/GID of that directory; the application operation observer invalidates the file-list cache after terminal outcomes, including partial failures. The task is also visible in the global task center. Running progress does not issue detail requests; the confirmed terminal result supplies the final UID/GID.

## Single-file editing

`FileEditDialog.tsx` opens a Monaco editor populated by `GET /files/content`. Auto-detects the language from the extension via `features/files/editingConfig.ts`. **SNBT** (Minecraft NBT serialized as text) is registered as a custom Monaco language in `main.tsx`; editing one of these is the same as editing YAML/JSON, just with the right tokenizer.

The dialog waits for successfully loaded content before enabling edits or save. An empty successful response is a valid baseline; users can intentionally save empty content. Failed initial reads show a retry action. A failed save keeps the dialog and authored draft, and a later background read does not overwrite those edits. Saving disables editing and dismissal until the write settles; the dialog closes on success. Ordinary online file editing uses the same flow.

`FileDiffDialog.tsx` compares the latest loaded server content with the local draft, including changes to or from an empty file. The comparison does not enforce a server-side version check.

## Multi-file upload

Folder drag-drop generates many files at once with potential conflicts. `MultiFileUploadDialog.tsx` displays `features/files/useMultiFileUpload.ts`, which owns the session-based flow. The authenticated upload host mounts the workflow independently of the original file page and its dialog visibility:

1. **Manifest** — frontend collects `{path, size}` for every dropped item, builds `FileUploadTree.tsx`.
2. **Conflict check** — POST manifest → backend returns `session_id` + conflict list.
3. **Conflict resolution** — `ConflictTree.tsx` displays conflicts; user picks an `OverwritePolicy` (`always_overwrite`, `never_overwrite`, or per-file decisions).
4. **Policy submit** — POST to `/servers/{serverId}/files/upload/policy?session_id={id}&reusable={boolean}`.
5. **Blob upload** — files posted; backend writes per the stored decisions.

The flow fixes the file list when conflict checking starts and treats checking as busy. Its single batch-size constant decides both `reusable` and sequential batches of at most 1000 files; the raw API layer sends one batch. Closing, changing the target, or unmounting aborts the current request and ignores late callbacks. Cancellation preserves already-written files and invalidates the file listing; it does not roll back the batch.

Folder uploads retain `webkitRelativePath` in manifest entries, per-file policy,
multipart filenames and result identities. A directory checkbox changes all its
descendant file decisions in one complete-set update and retains choices outside
that directory. Expansion does not change overwrite policy.

The intermediate `FileUploadTree` mirrors the resolved decisions so the user can see exactly what's about to happen before the bytes go up. File trees and upload progress use the shared byte formatter with `0 B` and one decimal place; the search tree supports TB, while table/download defaults retain their separate zero label and precision.

`shared/hooks/usePageDragUpload.ts` is the page-level drop-zone hook — collects dropped files and nested directory entries, then passes them to the dialog flow.

Page drops and the toolbar submit captured server/path/files to the public browser-upload command. Hiding the dialog or navigating to another server preserves transfer and per-file overwrite decisions. The task center reopens the same workflow, including terminal per-file results; partial failures do not show full success. Explicit cancellation stops further requests and preserves confirmed earlier-batch results and already written files. Browser requests remain abortable when the authenticated session ends. See [browser uploads](task-center.md#browser-uploads) for presentation, animation and record cleanup.

## Deep search

`FileDeepSearchDialog.tsx` runs against `POST /servers/{serverId}/files/search`:

- Regex (toggle) or substring
- Case sensitivity toggle
- Subfolder recursion toggle
- Min/max file size
- Newer-than / older-than timestamps

Results render as a tree (`FileSearchResultTree.tsx`) with `HighlightedFileName.tsx` showing the match against the query. Clicking a result navigates the main browser to that path.

## Compression / decompression

Compressing a folder is a long operation; both happen as background tasks.

- `CompressionConfirmDialog.tsx` → `POST /api/archive/compress` returns a `task_id`
- `useFileBrowser` watches the task via `useTask(task_id)` and supplies progress to `CompressionConfirmDialog.tsx`; `CompressionResultDialog.tsx` presents the finished archive

The user can navigate away; the task center continues to display progress and the terminal result. Progress comes from the shared task stream; a settled event supplies small archive results directly, while excluded results use one detail read.

Batch deletion captures the accepted paths before submission. Confirmation closes
after dispatch; the source toolbar remains disabled until real settlement and
shows streamed processed/deleted/failed/pending counts. Closing confirmation does
not cancel execution. Confirmed partial failures remain visible, and only deleted
paths are removed from the selection.

## Files

- `features/files/FileBrowserScreen.tsx` mounts the editor and file browser per server ID. Changing servers discards pending local confirmations without cancelling accepted tasks.
- `features/files/components/FileBreadcrumb.tsx`, `FileTable.tsx`, `FileToolbar.tsx`, `FileSearchBox.tsx`, `FileSearchResultTree.tsx`, `HighlightedFileName.tsx`; shared `shared/components/DragDropOverlay.tsx`
- `features/files/components/dialogs/MultiFileUploadDialog.tsx`, `FileUploadTree.tsx`, `ConflictTree.tsx`, `CreateDialog.tsx`, `RenameDialog.tsx`, `FileEditDialog.tsx`, `FileDiffDialog.tsx`, `FileDeepSearchDialog.tsx`, `CompressionConfirmDialog.tsx`, `CompressionResultDialog.tsx`
- `features/files/api.ts`, `features/files/queries.ts`, `features/files/commands.ts`
- `shared/hooks/usePageDragUpload.ts`
- `features/files/editingConfig.ts`, `features/files/search.ts`

## Feature controllers and completion

`features/files/contracts.ts`, `api.ts`, `queries.ts` and `commands.ts` own the file protocol and server-state behavior. `navigation.ts` builds shared file/search destinations and encoded URLs; `useFileNavigation` applies them while preserving path/query/regex navigation and browser history. `useFileEditor` owns draft lifetime; `useFileBrowser` coordinates CRUD, confirmations, directory drag/drop and task presentation. The route and progress dialogs do not own independent task completion.

`operationResources.ts` registers file/archive terminal effects with the app observer; `features/backups/operationResources.ts` owns snapshot/history refresh. Closing populate progress or leaving a compression/ownership view never cancels its backend task. File recovery uses an independent task through the common backups controller and retains its confirmed scope until a terminal result. Browser-owned upload cancellation preserves earlier writes and refreshes affected directories even after unmount.

Real QueryClient/MSW tests exercise empty-file writes, a rejected online write with draft preservation, recursive regex/size/date filters, per-file overwrite policy, a reusable 1001-file upload cancelled during the second batch, and closing independent-task presentation.

## Snapshot recovery integration

`FileSnapshotRecovery`, mounted once per server file page, owns captured path
arrays and common creation/preview/history UI. Row, toolbar and batch controls
request actions without owning a separate session. Pagination, disappearing rows
and asynchronous rule checks do not create duplicate recovery dialogs.

The toolbar's `/` scope means the server data directory; server-project backups
remain distinct. The [shared snapshot UI](snapshot-recovery.md) owns acceptance,
source eligibility, active discovery, history filters and rollback guards.
[File operations](file-operations.md) owns selected-path identity, control layout
and directory export. Backend writes remain authoritative.
