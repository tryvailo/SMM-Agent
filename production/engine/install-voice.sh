#!/bin/sh
# Install prebuilt CPU inference dependencies for this project only.
set -eu
HERE=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
cd "$HERE/../.."
mkdir -p .local/voice
cp "$HERE/package.json" "$HERE/package-lock.json" .local/voice/
cd .local/voice
npm ci --no-audit --no-fund --ignore-scripts
set -e
mkdir -p model/onnx
for key in config.json tokenizer.json tokenizer_config.json onnx/model_quantized.onnx; do
 curl -fsSL --retry 2 --max-time 150 "https://huggingface.co/onnx-community/Kokoro-82M-v1.0-ONNX/resolve/1939ad2a8e416c0acfeecc08a694d14ef25f2231/$key" -o "model/$key"
done
echo 'fbae9257e1e05ffc727e951ef9b9c98418e6d79f1c9b6b13bd59f5c9028a1478  model/onnx/model_quantized.onnx' | shasum -a 256 -c -
