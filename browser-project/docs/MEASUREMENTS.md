# Linux artifact build and measurements

CachyOS x86-64, Ryzen 5 7600, 12 logical CPUs, 30 GiB RAM (13 GiB available initially), 30 GiB swap. Project mount had 95 GiB available, home only 13 GiB. Limited mach to four jobs and kept the state and object directories on the project mount. Python 3.14.10, Git 2.56.1, psutil 7.2.2, Pillow 13.0.0, GTK 3, Clang, LLD and Rust 1.100.1 available. No system nasm, cbindgen or xvfb-run. Mach provisioned local tools. No system package changes.

The upstream Linux x86-64 shippable linux64-opt [task](https://firefox-ci-tc.services.mozilla.com/tasks/GWf-CxjJRJObYpyfH_RzbA) matches 9daa6d541590e6429e0c7479999f485ef509bc89. These builds combine its optimized native code with locally built resources. They exercise frontend changes only. Native changes will need a full compile. The explicit --enable-optimize flag failed in artifact mode. Sparse configure failed on missing js/src/tests/test/python.toml, so only the separate worktree was expanded. No benchmark used a real profile.

## Reproduce

Run in the fork checkout containing this document. BUILD was four levels above that checkout under AI/urox-build. Use a fresh path without spaces. The task must be updated when rebasing the engine.

```bash
export BUILD="$(realpath ../../../..)/urox-build"
export PROJECT="$PWD/browser-project"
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

Three separate fresh homes and profiles per variant, headless, ordinary OS caches, no cache flushing. Startup measures process launch through the first loopback page's onload callback reaching the server. One second later the browser loads 2,000 paragraphs over HTTP with no-store. Navigation Timing loadEventEnd measures that load. After five seconds, sample process-tree CPU for ten seconds (100% = one logical CPU), then Linux proportional set size including descendants. Exited processes can be missed by CPU sampling. These are short first-run samples, including background initialization. Server scheduling, disk cache, concurrent work and network activity vary. This does not establish interactive performance, cold startup, steady-state idle use or a speed advantage.

| Build / run | Startup ms | Page ms | Idle CPU % | PSS MiB |
| --- | ---: | ---: | ---: | ---: |
| Upstream 1 | 1432.9 | 20 | 4.08 | 662.2 |
| Upstream 2 | 811.4 | 24 | 3.78 | 629.6 |
| Upstream 3 | 769.7 | 14 | 3.78 | 639.5 |
| Upstream median | 811.4 | 20 | 3.78 | 639.5 |
