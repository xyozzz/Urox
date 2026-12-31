# Urox Linux artifact build and measurements

Historical Phase 2 record. Use the version of measure.py at db6d901ffe for the old commands below. These mismatched runs cannot establish relative performance. See [the matched native comparison](NATIVE.md) for current builds.

CachyOS x86-64, Ryzen 5 7600, 12 logical CPUs, 30 GiB RAM (13 GiB available initially), 30 GiB swap. Project mount had 95 GiB available, home only 13 GiB. Limited mach to four jobs and kept the state and object directories on the project mount. Python 3.14.10, Git 2.56.1, psutil 7.2.2, Pillow 13.0.0, GTK 3, Clang, LLD and Rust 1.100.1 available. No system nasm, cbindgen or xvfb-run. Mach provisioned local tools. No system package changes.

The upstream Linux x86-64 shippable linux64-opt [task](https://firefox-ci-tc.services.mozilla.com/tasks/GWf-CxjJRJObYpyfH_RzbA) matches 9daa6d541590e6429e0c7479999f485ef509bc89. These builds combine its optimized native code with locally built resources. They exercise frontend changes only. Native changes will need a full compile. The explicit --enable-optimize flag failed in artifact mode. Sparse configure failed on missing js/src/tests/test/python.toml, so only the separate worktree was expanded. No benchmark used a real profile.

## Reproduce

Run in the fork checkout containing this document. BUILD was four levels above that checkout under AI/urox-build. Use a fresh path without spaces. The task must be updated when rebasing the engine.

```bash
export BUILD="$(realpath ../../../..)/urox-build"
export PROJECT="$PWD/urox"
git worktree add --detach "$BUILD/src" 9daa6d541590e6429e0c7479999f485ef509bc89
cd "$BUILD/src"
git sparse-checkout disable
mkdir -p ../state ../tmp ../profiles
cat > ../mozconfig <<'EOF'
ac_add_options --enable-artifact-builds
ac_add_options --disable-artifact-build-symbols
mk_add_options MOZ_OBJDIR=@TOPSRCDIR@/../obj
mk_add_options MOZ_MAKE_FLAGS=-j4
EOF
export MOZBUILD_STATE_PATH="$BUILD/state" MOZCONFIG="$BUILD/mozconfig" TMPDIR="$BUILD/tmp"
export MOZ_ARTIFACT_TASK=GWf-CxjJRJObYpyfH_RzbA MACH_TELEMETRY_NO_SUBMIT=1
./mach build -j4 > ../build.log 2>&1
TMPDIR="$BUILD/profiles" python3 "$PROJECT/scripts/measure.py" "$BUILD/obj/dist/bin/firefox" > ../baseline.jsonl 2> ../baseline.stderr
```

## Method

These historical runs used different startup content. They cannot establish a speed improvement for Urox. Three separate fresh homes and profiles per variant, headless, ordinary OS caches, no cache flushing. Startup measures process launch through the first loopback page's onload callback reaching the server. One second later the browser loads 2,000 paragraphs over HTTP with no-store. Navigation Timing loadEventEnd measures that load. After five seconds, sample process-tree CPU for ten seconds (100% = one logical CPU), then Linux proportional set size including descendants. Exited processes can be missed by CPU sampling. These are short first-run samples, including background initialization. Server scheduling, disk cache, concurrent work and network activity vary. This does not establish interactive performance, cold startup, steady-state idle use or a speed advantage.

| Build / run | Startup ms | Page ms | Idle CPU % | PSS MiB |
| --- | ---: | ---: | ---: | ---: |
| Upstream 1 | 1432.9 | 20 | 4.08 | 662.2 |
| Upstream 2 | 811.4 | 24 | 3.78 | 629.6 |
| Upstream 3 | 769.7 | 14 | 3.78 | 639.5 |
| Upstream median | 811.4 | 20 | 3.78 | 639.5 |
| Prototype 1 | 706.1 | 15 | 0.70 | 490.9 |
| Prototype 2 | 745.3 | 14 | 0.90 | 485.4 |
| Prototype 3 | 725.9 | 15 | 0.60 | 485.7 |
| Prototype median | 725.9 | 15 | 0.70 | 485.7 |

## Urox desktop build

Run from the same shell in the separate worktree after the upstream run. The commands below reproduce the final variant using its committed source. During development the modified files were staged in this worktree incrementally, then matched against the desktop commit. Use the launcher produced by the last Python command. The product name lives in scripts/brand.py. The Linux artifact still ships with upstream native defaults compiled in, so the launcher uses the supported -app path with locally generated application metadata. A full native build and installer branding audit are pending.

```bash
git switch --detach urox/desktop
python3 urox/scripts/brand.py
cat > ../urox.mozconfig <<'EOF'
ac_add_options --enable-artifact-builds
ac_add_options --disable-artifact-build-symbols
mk_add_options MOZ_OBJDIR=@TOPSRCDIR@/../urox-obj
mk_add_options MOZ_MAKE_FLAGS=-j4
. "$topsrcdir/urox/branding/mozconfig"
EOF
export MOZCONFIG="$BUILD/urox.mozconfig"
./mach build -j4 > ../desktop.log 2>&1
binary="$(python3 urox/scripts/artifact_launcher.py ../urox-obj)"
./mach python urox/scripts/smoke.py "$binary" --screenshot ../ui.png
TMPDIR="$BUILD/profiles" python3 "$PROJECT/scripts/measure.py" "$binary" > ../desktop.jsonl 2> ../desktop.stderr
```

The UI smoke test uses the in-tree Marionette driver and enables privileged automation only in the disposable test process. It checks name, vendor, Fission, recording flags, locked preferences, Labs policy, button visibility and position, icon outline, new-tab identity, current selection and create/manage entries. Choosing a container opens a new tab. The original page stays in its original context. Verify the presence of container controls on a regular page, since the bookmark star can be hidden on empty pages. The screenshot's striped URL bar indicates automation.

The tests exposed a request for experiment recipes with studies disabled. The desktop now uses the existing UserMessaging policy to disable Labs. This can display a managed-browser indicator. Remote rollout delivery is also off, so incident response must track urgent mitigations separately. A toolbar onboarding badge requested missing session metadata with recording disabled. Disabling promotional message providers removed that observed error. The built-in feed produced an empty root during an exploratory new-tab test. This phase explicitly defaults to empty startup and new-tab surfaces pending the local page.

Observed warnings included a missing search icon attachment, startup cache interruption during test teardown and upstream Python and Sass warnings. An early UI test assumed the star stayed first in document order. Runtime placement moves it. The final test checks adjacency on either side, uses native menu activation and follows the new tab explicitly. The browser reported pending update processing suppressed under automation. No end-to-end update, certificate revocation, Safe Browsing, network egress, private-window, full upstream test suite, ARM cross-build, Pi or ThinkPad validation was performed. The artifact setup reported no Google Safe Browsing API key. Verify upstream service access and release credentials before distribution.

The baseline ran first, followed by the desktop build with a warmer filesystem cache and different startup content. Treat both as compatibility smoke data. Measurements do not isolate individual causes. The project mount had about 86 GiB free after both builds.

## Urox warning investigation

The missing attachment was the bundled 16px Google search icon. Marionette sets a dummy Remote Settings URL in remote/shared/RecommendedPreferences.sys.mjs. On this development channel, services/settings/Utils.sys.mjs only allows packaged dumps for a recognized production URL or a test running with MOZ_DISABLE_NONLOCAL_CONNECTIONS=1. The smoke test now sets that flag for its child process and verifies LOAD_DUMPS. Keep this offline test separate from traffic measurements.

browser/components/newtab/AboutHomeStartupCache.sys.mjs reports a pending cache request when the privileged content process exits before its reply. The smoke test terminates the process soon after tab selection. Urox uses an empty home page, so it disables only that unused about:home startup cache. The smoke test verifies the effective setting. Both warnings disappeared on repeat runs.
