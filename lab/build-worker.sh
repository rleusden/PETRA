#!/usr/bin/env bash
# Build from tracked files only, leaving the operator's headless branch intact.
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd)
core=${1:-"$HOME/tuya-lab/TuyaOpen-Core"}
out=${2:-"$HOME/tuya-lab/runtime/petra-lab"}
rev=3e034c28e69e89b98ea3e0a4debb783ab0af01b7
unset TUYA_PRODUCT_ID TUYA_OPENSDK_UUID TUYA_OPENSDK_AUTHKEY
mkdir -p "$out"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
git -C "$core" archive "$rev" | tar -x -C "$work"
for lib in mbedtls cJSON coreHTTP coreMQTT backoffAlgorithm; do
    sha=$(git -C "$core" rev-parse "$rev:third_party/$lib")
    git -C "$core/third_party/$lib" archive "$sha" | tar -x -C "$work/third_party/$lib"
done
sub=third_party/coreHTTP/source/dependency/3rdparty/llhttp
git -C "$core/$sub" archive 4fce8cac9433aa4728428bb3b26880d32ad05c88 | tar -x -C "$work/$sub"
(cd "$work"; git apply --whitespace=nowarn "$here/native/worker.patch")
demo="$work/examples/linux/agent_demo"
cp "$here/native/consumer.c" "$demo/src/adapt/play_local_out.c"
cmake -S "$demo" -B "$work/build"
cmake --build "$work/build" -j "${JOBS:-4}"
install -m 700 "$work/build/agent_demo" "$out/petra-worker.new"
mv "$out/petra-worker.new" "$out/petra-worker"
