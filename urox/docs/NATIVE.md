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
