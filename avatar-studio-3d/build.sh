#!/usr/bin/env bash
# Avatar Studio 3D — build one crew member's model + renders.
#   ./build.sh [member] [still|turntable|all]
# Defaults: blue-manager, all. Blender must be on PATH (apt install blender)
# or extracted under ~/workspace/blender-*/.
# The turntable renders as a PNG sequence in 24-frame chunks (one long
# Cycles render would run ~40 min on this CPU box) and is stitched to mp4
# with ffmpeg at the end.
set -euo pipefail
cd "$(dirname "$0")"

MEMBER="${1:-blue-manager}"
MODE="${2:-all}"

# Prefer the durable workspace copy (~/workspace/blender-*): system
# packages live outside ~ and can vanish when the VM is replaced.
BLENDER="$(ls -d ~/workspace/blender-*/blender 2>/dev/null | head -1 || true)"
if [ -z "$BLENDER" ]; then
  BLENDER="$(command -v blender || true)"
fi
if [ -z "$BLENDER" ]; then
  echo "Blender not found. Extract the official tarball under ~/workspace" >&2
  echo "(e.g. blender-4.2.3-linux-x64.tar.xz from a Blender mirror), or:" >&2
  echo "  sudo apt-get install -y blender" >&2
  exit 1
fi

run_blender() {
  "$BLENDER" -b --factory-startup -noaudio \
    --python model_robot_head.py -- \
    --member "$MEMBER" --outdir renders --modeldir models "$@"
}

if [ "$MODE" = "still" ] || [ "$MODE" = "all" ]; then
  run_blender --mode still
fi

if [ "$MODE" = "turntable" ] || [ "$MODE" = "all" ]; then
  mkdir -p renders/turntable_frames
  for range in 1-24 25-48 49-72 73-96; do
    run_blender --mode turntable --framerange "$range"
  done
  ffmpeg -y -v error -framerate 24 \
    -i renders/turntable_frames/frame_%04d.png \
    -c:v libx264 -pix_fmt yuv420p -crf 18 \
    "renders/${MEMBER}_turntable.mp4"
  echo "TURNTABLE -> renders/${MEMBER}_turntable.mp4"
fi
echo "Done: renders/${MEMBER}_still.png / renders/${MEMBER}_turntable.mp4 / models/${MEMBER}.blend"
