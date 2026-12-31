# Protection goals and limits

Phase 2 uses ordinary browser containers. Assume a person with profile access can read them. The following is a target design pending independent review.

Protect sites from accidental sharing of state across contexts and protect locked data from an offline profile copy, lost device and stale files after a crash. Keep upstream sandboxing, site isolation and certificate checks. Containers do not hide the IP, device fingerprint, DNS, traffic timing or shared logins. A hostile extension with broad privileges, a compromised parent process, administrator or compromised OS can defeat these boundaries.

**Malware running as the same user while unlocked can read pages, steal cookies, capture input or drive the browser.** It may also invoke a login-unlocked keyring, replace the executable or wait for the next unlock. Keep keys outside renderers, constrain IPC by principal and generation, minimize copies, use reviewed zeroizing buffers and lock on explicit request, inactivity, suspend and screen lock. Lock must tear down live pages, workers, caches and outstanding I/O. Memory locking and dump exclusions are best effort. Consider a separate OS account or VM for stronger isolation.

## Disk audit checklist

Trace profile, local cache, temporary directories, application state and OS writes. Include SQLite WAL, SHM, rollback journals, temporary sorts, backups, corruption copies, migration and crash recovery paths for every store.

| Surface | Required treatment and test |
| --- | --- |
| cookies.sqlite, cookie backups, HTTP cache2 entries, index, doomed files, offline data, range requests, media cache | Use RAM for temporary state. Inspect keys, headers, bodies, redirects and cache metadata after eviction and kill. |
| storage.sqlite, storage/default, temporary, permanent and private repositories, origin directories and metadata, localStorage, sessionStorage, legacy webappsstore, IndexedDB, blobs, Cache API, OPFS, file handles, extension storage | Cover names, sidecars, quota and timestamps as well as content. Encrypt saved namespaces and hide origins. |
| permissions.sqlite, content-prefs.sqlite, exceptions, zoom, site settings, handlers.json, device IDs, serviceworker.txt, registrations, scripts, push subscriptions, notifications and background sync | Prevent shared writes and persistent temporary registrations. Test activity after last close and restart. |
| places.sqlite, history, bookmarks, typed URLs, input history, redirects, downloads and annotations, favicons.sqlite, thumbnails, shortcut tiles, previews, reading lists, search and form history | Suppress automatic retention or partition it. Bookmarks and explicitly pinned items need clear export semantics. See toolkit/components/places/nsNavHistory.cpp and nsFaviconService.cpp. |
| sessionstore.jsonlz4, sessionstore-backups, closed tabs and windows, pinned tabs, form snapshots, undo, startup cache, new tab caches and tab groups | Filter before serialization in browser/components/sessionstore/SessionStore.sys.mjs. Test crash recovery before unlock. |
| containers.json, assignments, identity names, prefs.js, UI state, Sync queues, accounts, logins.json, key4.db, cert9.db, autofill, primary-password backups and breach results | Encrypt sensitive mappings and secrets separately. Never sync or save temporary identities. Audit even when credentials are encrypted because origins may be readable. |
| TLS sessions, client cert choices, HSTS, certificate overrides, DNS and resolver caches, proxy auth, HTTP auth, Alt-Svc, connection state, security and tracking reports, block counts | Partition caches without bypassing security policy. Check OS resolver logs and shared network state too. |
| Download files, .part and helper files, quarantine attributes and source URL, recent documents, print spool, PDF saves, screenshots, clipboard managers, drag and drop, OS thumbnails and search index | Explicit exports can outlive locks. Require clear user action and minimize automatic metadata. Audit browser/components/downloads/DownloadsCommon.sys.mjs. |
| Telemetry queues, pending pings, studies, browser console and debug files, profiler traces, network logs, crash reports, minidumps, core dumps, GPU and shader caches, accessibility tools | Suppress sensitive logging and dumping, inspect pending reports and crash metadata. Include child processes. |
| Swap, hibernation, filesystem journals, SSD remapping, snapshots, cloud backup, OS diagnostic reports, temporary files and deleted blocks | Require encrypted swap and disk for stronger host protection. A browser cannot guarantee erasure of plaintext once written. Size, timing and access patterns can remain visible. |

Use unique URL, cookie, body, permission and filename canaries. Inspect decoded and compressed records, filesystem operations while running, clean close, forced termination, restart and locked state. Verify another container remains functional. A negative string scan alone proves little.

## Proposed key design

Generate an independent random data key per saved container with a reviewed library. Use an audited authenticated envelope implementation and bind container identity, format and generation. Separate data and wrapping keys. Never derive a data key directly from a password. Use a privileged broker with narrow operations and fail closed on unavailable keys, corruption or unsupported versions.

* Default to explicit per-container passphrase unlock with salted [Argon2id](https://www.rfc-editor.org/rfc/rfc9106.html), calibrated and bounded on the slowest device. Store versioned parameters. Weak phrases permit offline guessing. A shared unlock secret trades compartmentalization for convenience.
* Offer OS keyring convenience only by choice. Bind access to platform authentication where supported, report missing or session-wide protection and never silently fall back to plaintext. A second independent wrapper makes the weakest unlock path sufficient.
* Evaluate device-bound FIDO2 [PRF](https://www.w3.org/TR/webauthn-3/#prf-extension) with user verification via a reviewed platform integration. Ordinary signatures are unsuitable key material. Check support, enroll a spare and test recovery. Require a reviewed multi-factor design before promising two-factor unlock. A lost sole credential means lost data.

Re-wrapping changes the protector of the same data key. Write and sync a new authenticated envelope, verify by reopening, atomically switch the manifest and sync its directory. Retain the previous generation through validation. An old wrapper plus its credential can still expose the data key.

Re-encryption replaces the data key. Quiesce writes, budget space for a second generation, copy and authenticate all data and metadata under the fresh key, verify, sync, then atomically publish the generation. Restart must select a complete authenticated generation or stop. Test power loss at each transition, low disk, concurrent locks and interrupted retries. Retire the old wrapper only after durable success. Old backups remain exposed to old keys. Detecting malicious rollback needs an independent trusted freshness anchor. Neither operation recalls stolen plaintext.
