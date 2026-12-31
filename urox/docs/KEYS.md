# Container key design

Status: design only, nothing here is implemented. Findings were read from the 164.0a1 source at the pinned revision; none were tested in a running build. "Unconfirmed" marks anything not established from source. Independent review is required before real data is stored.

## Summary
- **Argon2id is not in the tree.** The only passphrase KDF available to native code is PBKDF2. A reviewed Argon2id library must be vendored first.
- **Lockstore (`security/lockstore`) is a usable base** for key records, unlock caching and atomic re-wrap. It lacks Argon2id, a key level between passphrase and data key, and binding of a wrapped key to its name.
- **Upstream encryption is per profile, file or origin, never per container**, and by default its keys are wrapped by a key stored in plaintext next to them.
- **Cookies, permissions, history, favicons, session restore, form history and logins share one file across all containers.** They must be split before a container can be locked independently. This is the largest part of the work.
- **OPFS has no persistent encryption**, even with the upstream storage encryption pref on.

## Key hierarchy
```
passphrase --Argon2id--> PK --wraps--> MK (master key, random)
recovery key RK (random) ----wraps--> MK
optional keyring / FIDO2 key -wraps--> MK          (off by default)

MK --wraps--> CK[c]                                normal container
MK --wraps--> ( EK[c] --wraps--> CK[c] )           sensitive container
extra passphrase --Argon2id--> EK[c]

CK[c] --wraps--> KD[c]  key for the container's private key database
KD[c] protects a database of SK[store]: one random key per SQLite file or blob
```

- Every key is 256 bits. MK, CK, KD, SK and RK are independent random values, never derived from a passphrase or from each other.
- One key has one use: MK, CK, PK, EK and RK only wrap keys. Only KD and SK encrypt data.
- Sensitive containers use two nested authenticated wraps, so both secrets are needed. Keys are never combined by XOR or concatenation.
- Store keys live in an encrypted per-container database because upstream key names contain the site origin (see Gaps).

## Cryptographic operations
All of these run in the parent process. Content processes never receive MK, CK, KD or EK.

| Operation | Use | Source |
| --- | --- | --- |
| Passphrase KDF | **Missing.** Vendor libsodium, call `crypto_pwhash` with `crypto_pwhash_ALG_ARGON2ID13` | Not in tree |
| KDF available today | PBKDF2-HMAC-SHA256, 600,000 iterations: `derive_kek`, which calls `nss_rs::pbkdf2::pbkdf2` | `security/lockstore/lockstore_rs/src/pbkdf2.rs` |
| Key wrap | AES-256-GCM: `Aead::new`, `Aead::encrypt`, `Aead::decrypt` with `AeadAlgorithms::Aes256Gcm`, passing the envelope header as `aad` | `third_party/rust/nss-rs/src/aead/mod.rs` |
| SQLite pages | ChaCha20-Poly1305 through the `obfsvfs` layer | `storage/ObfuscatingVFS.cpp`, `dom/quota/IPCStreamCipherStrategy.h` |
| Blobs and streams | `NSSCipherStrategy::Cipher` (`CKM_CHACHA20_POLY1305`, `PK11_AEADOp`) | `dom/quota/NSSCipherStrategy.cpp` |
| HTTP cache blocks | AES-256-GCM: `CacheCrypto::EncryptBlock`, `DecryptBlock` | `netwerk/cache2/CacheCrypto.cpp` |
| Random bytes | `generate_random_key`, `generate_random_bytes` (Rust); `PK11_GenerateRandom` (C++) | `security/lockstore/lockstore_rs/src/crypto.rs`, `security/nss/lib/pk11wrap/pk11pub.h` |
| Zeroising | `zeroize::Zeroizing`, `ZeroizeOnDrop` (Rust); `PORT_SafeZero`, `SECITEM_ZfreeItem` (NSS) | `third_party/rust/zeroize`, `security/lockstore/LockstoreService.cpp` |

`PK11_WrapSymKey` also exists. AEAD wrapping is preferred because it can authenticate the header.

**Argon2id search.** No crate appears in `Cargo.lock` or `third_party/rust`, and there is nothing in `security/nss`. NSS has the BLAKE2b building block (`security/nss/lib/freebl/blake2b.c`) but not Argon2; do not build one from it. The only Argon2 files are WebCrypto conformance tests under `testing/web-platform/tests/WebCryptoAPI/modern-algos`, whose metadata expects failure.

**Library choice.** libsodium is widely deployed and has a maintained Argon2id interface. The RustCrypto `argon2` crate would fit lockstore more easily, but no published independent audit was found. Confirm the review history of the exact version before vendoring. PBKDF2 is the closest option already in the tree, but it is not memory-hard. Do not fall back to it silently.

**Parameters.** Start from libsodium's MODERATE limits (256 MiB) and calibrate on the slowest supported device. Never go below 64 MiB and 3 passes. Reject stored values above 1 GiB or 10 passes before running the KDF, since parameters are read before they can be authenticated.

### Gaps in lockstore
- `KekType` has `LocalKey`, `Pkcs11Token` and `Password` only. Add an Argon2id type and a type for a key wrapped by another key.
- `encrypt_with_symkey` authenticates only the cipher-suite byte. A wrapped key can be moved to another record without detection. Pass the full header as AAD.
- `LocalKekRecord` stores its key in plaintext. `storage/SQLiteEncryption.cpp` and `dom/quota/LockstoreStorageKeyProvider.cpp` both use it, so upstream encryption does not protect a copied profile. `GetActiveProfileKek` in `ProfileKek.cpp` also falls back to it. Urox containers must never use this type.
- `DekNameCodec` puts the origin, including the container suffix, in key names. `lockstore.keys.sqlite` is deliberately left unencrypted (`IsBootstrapDatabasePath`), so it would list visited sites.
- `getDek` returns raw keys to privileged script. The Urox broker must not expose this for container keys.
- `CipherKeyManager` caches keys in a plain hash table with no explicit zeroising. `Invalidate` clears it and can be called only once per manager.
- `NSSCipherStrategy::Cipher` passes no AAD, so `obfsvfs` does not bind a page to its position. Replacing or replaying valid pages within one file may go undetected.

## Envelope format
One record per wrapped key, stored as a versioned binary value in `lockstore.keys.sqlite`. All integers are little-endian and all fields have fixed order and length.

| Field | Size | Notes |
| --- | --- | --- |
| magic | 4 | `URXK` |
| format version | 2 | Unknown versions are refused |
| record type | 1 | master, container, container-inner, key database |
| wrap method | 1 | Argon2id, recovery, parent key, keyring, FIDO2 |
| cipher suite | 1 | 1 = AES-256-GCM |
| reserved | 3 | Must be zero |
| profile ID | 16 | Random, created at setup |
| object ID | 16 | Random container ID, not `userContextId`; zero for MK |
| key generation | 8 | Increases on each refresh |
| wrapping key ID | 16 | Random ID of the parent key or credential |
| KDF algorithm, passes, memory KiB, lanes | 1+4+4+4 | Zero when no passphrase is used |
| KDF salt | 16 | New for every wrap |
| nonce | 12 | New random value for every wrap |
| ciphertext and tag | 32+16 | A nested container record holds a complete inner record instead |

- **Authenticated:** every byte before the ciphertext is AAD. Changing the version, type, container, generation or KDF settings makes unwrap fail.
- **Encrypted elsewhere:** container names, icons, site assignments and store lists go in the container's encrypted database.
- **Still visible:** number of containers, unlock methods, whether a container has an extra passphrase, KDF cost, file sizes and times.
- **Not detected:** replacing the whole profile with an older valid copy. That needs a trusted counter outside the profile.
- A failed tag reports "wrong passphrase or damaged record". These cannot be told apart reliably.

## Flows
Each container's data lives in `<random ID>/<generation>/`. A single-row pointer in the keystore names the active generation. All state changes use one SQLite transaction with full synchronisation. Whether kvstore already sets that durability level is unconfirmed; set and test it explicitly.

**Setup.** Generate MK and the profile ID. Ask for a passphrase, write the master envelope, reopen it and compare. Offer the recovery key, then require the user to re-enter part of it.

**Unlock.**
1. Validate the header and limits, run Argon2id off the main thread, unwrap MK and wipe PK.
2. Unwrap CK for a container when it is first opened. Sensitive containers ask for their extra passphrase then.
3. Finish or roll back any interrupted refresh before opening stores.
4. Fail closed on any error. Never create a replacement key for existing data.

**Lock** (manual or automatic).
1. Block new loads, channels and workers for the container and hide its tabs.
2. Close pages, back/forward cache, service workers, downloads and streams. Flush and close databases.
3. After a short deadline, kill remaining content processes and cancel I/O.
4. Invalidate key managers, wipe CK, KD and SK, clear memory caches. Locking the browser also wipes MK.
5. Reject late work by checking a lock counter on every key request.

`lockKek` alone is not a lock: it drops lockstore's cached key, not keys already held by open stores.

**Automatic lock triggers.**

| Trigger | Current support | Needed |
| --- | --- | --- |
| Inactivity | `nsIUserIdleService` | Timer setting. Suggested default 15 minutes |
| Suspend | `sleep_notification`, sent on Linux by `nsAppShell::DBusSessionSleepCallback` | No sleep inhibitor was found there, so wiping may not finish before suspend. Add a delay inhibitor and lock again on wake |
| Screen lock, Linux | No listener found in `widget/gtk` | Watch the login session's lock state, with desktop screensaver signals as fallback |
| Screen lock, Windows and macOS | `WinEventObserver.cpp`, `nsToolkit.mm` receive it | Forward to the key broker |

**Change passphrase (re-wrap).** Verify the old passphrase, wrap the same MK under a new salt and nonce, replace the record in one transaction and reopen it. No site data is touched. A crash leaves either the old or new record. Anyone holding an old profile copy and the old passphrase can still recover MK, so offer a refresh if the old passphrase may be known.

**Refresh keys (re-encrypt).** Refreshing one container:
1. Check free space for a full second copy plus a margin. Lock the container.
2. Record state `copying` with the new generation number. Create new CK, KD and SK values, wrapped but not active.
3. Copy each database into a new file with its new key; re-encrypt blobs as streams. `obfsvfs` cannot change a key in place. Discard the HTTP cache instead of copying it.
4. Sync files and directories, reopen everything with the new keys, run integrity checks and compare counts.
5. In one transaction switch the active generation and set state `cleanup`.
6. Delete old wrapped keys, then old files, then clear the state.

| Interrupted during | Next start |
| --- | --- |
| Steps 1 to 4, including disk full | Old generation is active. Delete the partial copy and report failure |
| Step 5 | The transaction either happened or did not. Follow the active pointer |
| Step 6 | New generation is active. Finish deletion |

"Refresh all" also creates a new MK and a new recovery key. It handles containers one at a time and keeps both MKs wrapped until the last one finishes, so it can resume. A single-container refresh does not help if MK itself was exposed.

**Recovery.** RK is 256 random bits shown once as grouped text with a checksum. It wraps MK directly; no KDF is needed at that strength. After use, require a new passphrase and issue a new RK. Losing both the passphrase and RK means the data is lost. RK does not open sensitive containers unless the user chooses that (question 3).

**Delete container.** Lock, delete its wrapped keys in a transaction, checkpoint the write-ahead log, then delete files and shared-store rows. `ContextualIdentityService.remove` and `ClearDataService` are starting points, but not every cleaner supports deletion by container. SSDs, snapshots and backups may keep old wrapped keys, which MK can still open. "Refresh all" is needed for stronger assurance.

**Temporary containers.** Keys exist only in memory, with no envelope. Prefer memory-only stores. Large storage may use disk with an ephemeral key, as private browsing does through `CipherKeyManager::CreateEphemeral`. Losing the key makes leftovers unreadable; delete them at next start. Swap and hibernation can still capture keys, so recommend encrypted swap.

## Alternative unlock methods
Both are off by default. **Each added method is another complete way in, so the weakest enabled method becomes the effective protection.** A strong passphrase does not compensate for an unlocked keyring.

- **OS keyring:** `OSKeyStore` (`security/manager/ssl/OSKeyStore.cpp`, `LibSecret.cpp`, `toolkit/modules/OSKeyStore.sys.mjs`). On Linux an unlocked login keyring is normally readable by other programs of the same user. If it is missing, refuse; never use the `NSSKeyStore` fallback.
- **FIDO2:** needs the PRF extension with user verification. `dom/webauthn/authrs_bridge/src/lib.rs` returns PRF results to web pages (`get_prf_results_first`). A suitable path for browser-internal use is unconfirmed. A signature is not a key.

## Storage backends
"Isolated" means separated by `userContextId`. "Encryptable" means with a key belonging to that container alone. QuotaManager stores can use per-origin keys and the origin includes the container suffix, but one profile-wide key wraps them all, so they are marked partial.

| Backend | Isolated today | Encryptable per container today | Missing |
| --- | --- | --- | --- |
| Cookies (`CookiePersistentStorage.cpp`) | Yes, `originAttributes` column | No, one `cookies.sqlite` and backups | Separate database per container |
| HTTP cache (`CacheFileUtils::AppendKeyPrefix`) | Yes, by key | No, one `httpcache` key | Key selection per entry; index and file metadata review. Simplest: memory only |
| Media cache (`MediaCache.cpp`, `FileBlockCache.cpp`) | Unconfirmed | No, anonymous temporary file | Force memory backing |
| IndexedDB (`DatabaseFileManager::CreateCipherKeyManager`) | Yes, by origin | Partial | Container key provider, hidden directory names, migration |
| Cache API (`CacheQuotaClient::GetOrCreateCipherKeyManager`) | Yes, by origin | Partial | Same |
| localStorage (`dom/localstorage/ActorsParent.cpp`) | Yes, by origin | Partial | Same, plus legacy `webappsstore.sqlite` and `ls-archive.sqlite` |
| OPFS (`FileSystemQuotaClient::GetOrCreateCipherKeyManager`) | Yes, by origin | **No**, returns no key unless private | Persistent encryption, then same |
| Quota index (`storage.sqlite`, directory names, metadata) | Rows only | No, origins are readable | Separate storage root per container |
| sessionStorage (`SessionStorageManager.cpp`) | Yes | Memory, but session restore can save it | Filter or encrypt session restore |
| Service worker registrations (`ServiceWorkerRegistrar.cpp`) | Yes, by suffix | No, one text file | Separate encrypted file; scripts follow Cache API |
| Push (`PushDB.sys.mjs`) | Yes, `originAttributes` | No, shared database | Separate database or disable |
| Notifications (`NotificationDB.sys.mjs`) | By origin; container suffix unconfirmed | No, `notificationstore.json` | Suppress or separate |
| Permissions (`PermissionManager.cpp`) | Only if `permissions.isolateBy.userContext` is on. **Default is Nightly only.** Six types are always shared, including `cookie` | No, one `permissions.sqlite` | Force the pref, handle shared types, separate database |
| Site settings such as zoom (`ContentPrefService2.sys.mjs`) | No container field found | No | Add container field, separate database |
| HSTS (`nsSiteSecurityService.cpp`, `GetStorageKey`) | **No**, container ID deliberately removed | No, one `.bin` file | Decide policy (question 6) |
| Alt-Svc (`AlternateServices.cpp`) | Yes, attributes in key | No, shared data storage | Memory only |
| TLS session tickets (`SSLTokensCache.cpp`) | Yes, attributes in peer ID | No; saved to disk by default on Nightly | Turn persistence off |
| Certificate exceptions (`nsCertOverrideService.cpp`) | Yes, attributes in entry | No, `cert_override.txt` | Separate encrypted store |
| Client certificate choices (`nsClientAuthRemember.cpp`) | Yes, attributes in key | No, shared data storage | Separate encrypted store |
| DNS and HTTP login caches (`nsHostResolver.cpp`, `nsHttpAuthCache.cpp`) | Yes, origin suffix | Memory only | Clear on lock |
| History (`nsPlacesTables.h`) | Visits carry `userContextId`; the URL table is shared | No, `places.sqlite` | Separate database or no history |
| Favicons (`nsFaviconService.cpp`) | No container separation found | No, `favicons.sqlite` | Separate database or memory only |
| Thumbnails (`PageThumbs.sys.mjs`) | No container separation found | No, image files | Disable for containers |
| Session restore (`SessionFile.sys.mjs`, `TabState.sys.mjs`) | Tabs carry `userContextId` | No, shared compressed files and backups | Per-container encrypted session, removed from the shared file before writing |
| Form history (`FormHistory.sys.mjs`) | No | No, shared database | Add container field and separate, or disable |
| Saved logins (`storage-json.sys.mjs`, `crypto-SDR.sys.mjs`) | No, matched by base origin | No. Username and password use the profile key; site address is readable | Per-container login store |
| Autofill (`FormAutofillStorageBase.sys.mjs`) | No container field confirmed | Card numbers use the OS keystore; other fields unconfirmed | Per-container store or disable |
| Download list (`DownloadCore.sys.mjs`) | Entries carry `userContextId` | No, `downloads.json` | Separate list |
| Downloaded files and partial files | No | No, ordinary user files | Outside protection; warn the user |
| Bounce tracking, identity credentials | Yes, attributes stored | No, shared databases | Separate or memory only |
| Media device IDs (`MediaParent.cpp`) | Yes, suffix in key | No, `enumerate_devices.txt` | Memory only |
| Container list (`ContextualIdentityService.sys.mjs`) | Not applicable | No, `containers.json` | Placeholder IDs only; names in encrypted database |
| Extension storage | No container separation; uses a reserved internal container | No | Extensions can record container data; document or restrict |
| Crash reports, startup cache, logs, telemetry | Unconfirmed | No | Disk audit from the threat model |

Do not enable `security.storage.encryption.sqlite.enabled`: upstream warns it corrupts existing profiles, and it uses a plaintext-stored key. `dom.quotaManager.encryption.enabled` covers new origins only.

## What malware can still do while unlocked
Software running as the same user can read browser memory where the OS allows it, take MK and every open container key, copy cookies and pages, record the passphrase as it is typed, control the browser, replace its files or read an unlocked keyring. It can then decrypt any profile copy offline, including older copies wrapped by the same MK.

Unlocking the browser puts MK in memory, so **all containers without an extra passphrase are exposed together**, open or not. A sensitive container stays protected until its own passphrase is entered. Locking limits later exposure but cannot recall stolen data. Zeroising is best effort: copies may remain in script strings, NSS, swap or crash dumps.

## Decisions for the user
1. **Argon2id library.** Recommend vendoring libsodium and blocking encryption work until its version and history are reviewed.
2. **Forgotten extra passphrase.** Recommend that it is unrecoverable by default, with a clear warning.
3. **Recovery key and sensitive containers.** Recommend a separate optional recovery key per sensitive container, so the main one does not bypass the extra passphrase.
4. **Lock defaults.** Recommend 15 minutes idle for the browser, 5 for sensitive containers, and always on suspend and screen lock.
5. **Active downloads and calls.** Recommend that suspend and screen lock always win, while idle lock waits for a visible call or download up to a limit.
6. **HSTS.** Recommend keeping it shared and readable at first, because losing it weakens HTTPS protection. It reveals some visited sites. Temporary containers should never write to it.
7. **History, favicons, thumbnails, form history.** Recommend turning them off inside encrypted containers for the first version.
8. **Saved logins.** Recommend disabling saving inside encrypted containers until a per-container store exists.
9. **HTTP cache.** Recommend memory only for encrypted containers, at the cost of slower first loads after restart.
10. **Tabs outside containers.** Recommend stating clearly that they are not encrypted, and offering a default encrypted container.
11. **Existing containers.** Recommend creating new encrypted containers and copying data in by choice. Old plaintext may remain on disk after migration.
12. **First version scope.** Recommend cookies, localStorage, IndexedDB and Cache API, with every other backend off or in memory and OPFS blocked. An alternative is a separate browser profile per encrypted container: much less storage work and a simple lock, but no mixed tabs in one window.
