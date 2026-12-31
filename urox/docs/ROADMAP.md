# Urox 164 delivery gates

## Upstream tracking

Start at 164.0a1 (`9daa6d541590e6429e0c7479999f485ef509bc89`). The [official release calendar](https://whattrainisitnow.com/calendar/) and [164 schedule](https://whattrainisitnow.com/release/?version=164) checked on 31 December 2026 give these provisional dates.

| Date | Action |
| --- | --- |
| 3 December 2026 | Nightly cycle started. Merge upstream main approximately weekly while its version is 164. |
| 7 January 2027 | Expected beta merge. Follow upstream beta once it carries 164. Exclude main as soon as it advances to 165. |
| 19 January 2027 | Last scheduled beta. Watch for promotion to the release branch after this build. |
| 26 January 2027 | Expected stable release. Follow upstream release for 164 and take every security point release, including emergency updates. |
| 2 February 2027 | Scheduled maintenance window. Check actual shipped versions and advisories even outside this window. |

Select by upstream version and ancestry. A date alone never authorizes a branch transition. If no branch carries 164, pause for review. Keep upstream fetch-only. Leave origin/main untouched pending explicit approval. Use an integration branch and a draft PR, with no force pushes. Do not distribute or use real accounts before a supported release, implementation and independent review.

After each merge build locally and run the GUI smoke test and `python3 urox/scripts/isolation.py`. The latter runs upstream xpcshell coverage of subdomain matching and browser tests for direct and redirected referrer suppression, cookie selection and service-worker control after redirects. A missing suite, skipped file or failure blocks acceptance. The upstream browser tests explicitly enable navigation switching. Verify its effective Urox default separately at each promotion.

The local user timer `urox-164.timer` checks the train at 08:00 Europe/London, catching up after missed runs. The main branch check is throttled to six days to catch the final main revision before the expected Thursday promotion. Beta and release are checked daily. Each integration includes intervening commits since the last check. The first run found the existing pin on main and needed no merge.

The installed copy of `urox/scripts/track164.py` keeps its base branch and dedicated checkout under the build root's `tracking/` directory. It follows an open dependency, switches to `urox/dev` when merged, and creates a dependent draft for a passing update. It stops on conflicts, insufficient space, failed tests or a train mismatch. Inspect `journalctl --user -u urox-164.service` for the outcome. A conflict or failed test leaves the integration checkout for review. Pause with `systemctl --user disable --now urox-164.timer`.

## Progress

Desktop PR #1 has merged into `urox/dev`. Early artifact timings used different startup content. [Native build](NATIVE.md) and isolation regression checks are in PR #2. The optimized 164 build completed in 37 min 4 s. Native GUI smoke passed with sandbox level 6 and Fission. All 138 xpcshell checks and 140 browser checks passed on the native binary as well as in the artifact rehearsal. Temporary storage is approved ahead of update work. Saved storage and key handling remain design-only.

| Phase | Change | Evidence required |
| --- | --- | --- |
| 0 | Map upstream, risks and release strategy | Trace each requirement to source, record uncovered storage and review branch decision. |
| 1 | Unmodified optimized Linux baseline | Verify revision, launch with disposable profiles and record repeatable startup, memory, idle CPU and load samples. |
| 2 | Linux brand, telemetry and sponsorship defaults, container button | Launch built browser, inspect visible identity and adjacent button, exercise menu, verify effective preferences and repeat phase 1. Stop for key and storage approval. |
| 3 | [PR #3](https://github.com/xyozzz/Urox/pull/3) adds compact dark chrome and local home and new tab. Keyboard, narrow layout, high contrast, toolbar order and DuckDuckGo passed. [Host audit](NETWORK.md) complete. [Ten measured native pairs](NATIVE.md) completed. Median startup rose 7.5 ms, load medians matched and median PSS fell 30.8 MiB. | Keyboard, high contrast and narrow-window tests. Capture first run and idle requests. Search only on submit, verify local-only counters. |
| 4 | Signed updates and network policy | Install a signed test patch, reject invalid and stale packages. Verify revocation, malicious-site test fixtures and security list refresh. Review all remaining traffic including crash and shutdown. |
| 5 | WIP on urox/temporary. Linux launcher smoke confirmed a read-only host tree and private tmpfs mounts. Per-tab cleanup and canaries pending. | Exercise concurrent tabs, workers, redirects, sign-in, POST, back/forward and restore. Run every disk canary test in the threat model after close, kill and restart. |
| 6 | Reviewed saved storage and unlock broker | Isolate two identities, deny locked access, reject tampering, test suspend, backup recovery and wrong credentials. Review every backend before migration. |
| 7 | Key maintenance | Inject crashes and disk-full errors at each re-wrap and re-encryption boundary. Prove recovery and revoke live handles. Require independent review. |
| 8 | Breach alerts and local classifier | Mock range and email requests, assert exact transmitted fields and consent. Test rules offline, signed updates, broken-site exceptions and stale-list recovery. |
| 9 | AArch64 Linux cross-build and release qualification | Verify target ELF and run on a Pi and older ThinkPad. Compare paired cold and warm workloads with sandbox and site isolation verified, test upgrades and emergency patches. |

The always-visible downloads button caused the redirect suite to leave a panel open twice. The harness now suppresses automatic opening only during headless mochitests. Both download cases still run. All 278 checks passed on retest. The xpcshell log reports an unavailable bounce-tracking cleanup service in both the native and interface runs. These routing tests do not demonstrate data erasure.

Proceed through the temporary-storage tests and key design review before seeking further implementation approval.
