#!/usr/bin/env bash
# Build the three images and push them. Usage: deploy/build_and_push.sh <repository-url> <tag>
set -euo pipefail
repo="$1" tag="$2"
root="$(cd "$(dirname "$0")/.." && pwd)"
samples="$(mktemp -d)"
trap 'rm -rf "$samples"' EXIT
for id in 0 1 2; do cp "$root/data/raw/wtbd/images/$id.jpg" "$samples/"; done
cat > "$samples/ATTRIBUTION.md" <<'EOF'
Images 0.jpg, 1.jpg and 2.jpg are from WTBD, "Multiclass Dataset for Intelligent Detection of
Wind Turbine Blade Defects Using Drone Imagery", doi:10.6084/m9.figshare.30210175, CC BY 4.0.
Unchanged. They are not images of any asset in this project.
EOF
docker build --platform linux/amd64 -f "$root/Dockerfile.vision" -t turbine-vision:base "$root"
docker build --platform linux/amd64 -f "$root/deploy/Dockerfile.samples" \
  --build-arg BASE=turbine-vision:base -t "$repo/vision:$tag" "$samples"
docker build --platform linux/amd64 -f "$root/Dockerfile.mcp" -t "$repo/mcp:$tag" "$root"
docker build --platform linux/amd64 -f "$root/Dockerfile.workflow" -t "$repo/workflow:$tag" "$root"
docker push "$repo/vision:$tag"
docker push "$repo/workflow:$tag"
docker push "$repo/mcp:$tag"
