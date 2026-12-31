# Urox 164 native Linux build

Use a dedicated worktree without spaces. The parent of this worktree holds the object directory, downloaded toolchains and temporary files. Choose an empty build root on a volume with enough space for those plus a 30 GB reserve. This checkout used 87 GiB free at the start and 13 GiB available RAM out of 30 GiB.

```bash
git worktree add --detach "$BUILD/src" urox/native
cd "$BUILD/src"
git sparse-checkout disable
python3 urox/scripts/build.py
export MOZBUILD_STATE_PATH="$BUILD/state" MOZCONFIG="$BUILD/src/urox/native.mozconfig"
export TMPDIR="$BUILD/tmp" MACH_TELEMETRY_NO_SUBMIT=1
python3 urox/scripts/isolation.py
./mach python urox/scripts/smoke.py ../native/dist/bin/urox
```

The wrapper generates the Linux brand with Pillow, clears inherited artifact options and runs `./mach build -j4` with incremental Rust compilation off. The config requests optimization and omits debug symbols. The build stops if the source drive falls below 33 GiB free, allowing headroom for in-flight writes. The first build used the same mozconfig at `$BUILD/native.mozconfig` and an external disk guard. Use the checked-in path above for subsequent builds. Toolchain and sysroot downloads are expected.

Use disposable profiles. The smoke test creates its own temporary home, cache, configuration, data and profile directories. It enables privileged Marionette commands only for that process. For a manual launch create a new empty profile directory and use `../native/dist/bin/urox -no-remote -profile "$PROFILE"`. Keep development profiles separate from everyday browsing.

## 31 December 2026 run

Linux x86-64, Ryzen 5 7600, Clang 23.1.8 and Rust 1.100.1. The Urox build completed in 37 min 4 s while sharing the host with the control build. The generated configuration reports -O2 and MOZ_SANDBOX=1. Compiler warnings included Rust cfg(retpoline), SWGL floating point flags and WebRTC packing. The GUI smoke test reported Urox, site routing on, effective content sandbox level 6, Fission on, packaged settings, recording off and no failed pref checks. Menu selection passed. The native upstream suites passed 138 xpcshell and 140 browser checks with zero unexpected results. No update installation was exercised.

For the control checkout use the same state directory and temporary directory as above. The actual build invocations used a local guard that checks the same 33 GiB reserve every two seconds as build.py. The checked-in equivalents are shown below. The two processes ran concurrently after verifying capacity again. No artifact task was set.

```bash
git worktree add --detach "$BUILD/baseline-src" 9daa6d541590e6429e0c7479999f485ef509bc89
git -C "$BUILD/baseline-src" sparse-checkout disable
cd "$BUILD/src"
python3 urox/scripts/brand.py
cp urox/native.mozconfig ../native.mozconfig
sed -e '/branding/d' -e 's|/native$|/baseline|' -e 's/j4$/j3/' ../native.mozconfig > ../baseline.mozconfig
export CARGO_INCREMENTAL=0
python3 urox/scripts/build.py
cd "$BUILD/baseline-src"
MOZCONFIG="$BUILD/baseline.mozconfig" python3 ../src/urox/scripts/build.py --control
```
