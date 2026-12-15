#!/usr/bin/env bash
# Linux x86-64, Ubuntu 24.04. Downloads public sources and builds in a NEW tree.
set -euo pipefail
if [[ $# != 1 || "$1" =~ [[:space:]] ]]; then
    echo "Usage: $0 NEW_DIRECTORY (no spaces)" >&2
    exit 2
fi
tools=$(cd "$(dirname "$0")" && pwd -P)
mkdir -- "$1"
cd "$1"
root=$(pwd -P)
export CMAKE_BUILD_PARALLEL_LEVEL=${CMAKE_BUILD_PARALLEL_LEVEL:-4}
export CFLAGS="-ffile-prefix-map=$root=/ias" CXXFLAGS="-ffile-prefix-map=$root=/ias"

fetch_commit() {
    git init -q "$1"
    git -C "$1" fetch -q --depth=1 "$2" "$3"
    git -C "$1" checkout -q --detach "$3"
    git -C "$1" rev-parse HEAD
}

fetch_commit steam https://github.com/ValveSoftware/steam-audio.git 0da18255cca520771f363ee01f100572b39a308e
# Keep upstream post-build integration copies inside the scratch tree.
git -C steam archive HEAD core | tar -x
cd core
curl -fsSL --retry 2 https://github.com/ispc/ispc/releases/download/v1.12.0/ispc-v1.12.0b-linux.tar.gz -o ispc.tar.gz
echo '7a2bdd5fff5c1882639cfbd66bca31dbb68c7177f3013e80b0813a37fe0fdc23  ispc.tar.gz' | sha256sum -c -
mkdir -p deps/ispc/bin/linux-x64
tar -xf ispc.tar.gz --strip-components=2 -C deps/ispc/bin/linux-x64 ispc-v1.12.0-linux/bin/ispc

# Stage the upstream pins in fresh checkouts. Valve's helper applies its patches
# and builds the libraries (including static Embree and the local zlib).
for dep in embree pffft zlib mysofa flatbuffers catch; do
    read -r url revision < <(python3 -c '
import json, sys
dep = json.load(open("build/dependencies.json"))[sys.argv[1]]["fetch"]
print(dep["git"], dep["tag"])' "$dep")
    src=deps-build/$dep/src/$dep
    fetch_commit "$src" "$url" "$revision"
    if [[ $dep == mysofa ]]; then
        # Fix the compiled default SOFA lookup, independent of the staging prefix.
        sed -i 's|${CMAKE_INSTALL_PREFIX}|/usr/local|' "$src/src/config.h.in"
    fi
    (
        cd build
        # The pinned flatc tool treats GCC 13 stringop-overflow warnings as errors.
        if [[ $dep == flatbuffers ]]; then export CXXFLAGS=-Wno-error=stringop-overflow; fi
        python3 get_dependencies.py --platform linux --dependency "$dep"
    )
done

cd "$root"
# Discard host-specific DWARF (including ISPC paths) at link time, before
# upstream derives the build ID and splits the debug companion.
export CXXFLAGS="$CXXFLAGS -ffile-prefix-map=$tools=/ias/native"
cmake -S core -B release -G 'Unix Makefiles' -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_SHARED_LINKER_FLAGS=-Wl,--strip-debug \
    -DSTEAMAUDIO_ENABLE_EMBREE=ON -DSTEAMAUDIO_ENABLE_AVX=OFF \
    -DSTEAMAUDIO_ENABLE_IPP=OFF -DSTEAMAUDIO_ENABLE_MKL=OFF \
    -DSTEAMAUDIO_BUILD_TESTS=OFF -DSTEAMAUDIO_BUILD_BENCHMARKS=OFF \
    -DSTEAMAUDIO_BUILD_SAMPLES=OFF
cmake --build release --target phonon
grep -q -- '-DIPL_USES_EMBREE' release/src/core/CMakeFiles/core.dir/flags.make
python3 "$tools/build_pathing.py" --source core --build release --output libias_pathing.so
sha256sum release/src/core/libphonon.so libias_pathing.so
# Compilation alone does not qualify a new runtime. Check both roles exactly.
PYTHONPATH="$tools/../../src" python3 - <<'PY'
import hashlib
from pathlib import Path
from isaac_audio_sensors.isaac.acoustic_scene import steam

for path, expected in (
    ("release/src/core/libphonon.so", steam.REPRODUCIBLE_LIBRARY_SHA256),
    ("libias_pathing.so", steam.REPRODUCIBLE_NLOS_SHA256),
):
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != expected:
        raise SystemExit(f"Unqualified {path}. Check the toolchain in the Geometry guide.")
    steam.SteamScene(path).close()
PY
