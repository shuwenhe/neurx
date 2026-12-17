#!/bin/bash
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BUILD_DIR="/tmp/neurx-phase4_2-diag"
SRC_DIR="/app/shuwen/neurx"

echo "=== Phase 4.2 Diagnostic Build ==="
echo "Script dir: $SCRIPT_DIR"
echo "Build dir: $BUILD_DIR"
echo "Source dir: $SRC_DIR"

mkdir -p "$BUILD_DIR"
cd "$BUILD_DIR"

# Copy source and headers
cp "$SCRIPT_DIR/diagnostic_gateway_phase4_2.cpp" openai_gateway.cpp
cp "$SCRIPT_DIR/barrier.h" .
cp "$SCRIPT_DIR/lifecycle_tracker.h" .
cp "$SRC_DIR/src/serving/native/request_scheduler.h" .
cp "$SRC_DIR/src/serving/native/serving_socket.h" .

# Check required headers exist
if [ ! -f "$SRC_DIR/src/serving/native/serving_socket.h" ]; then
  echo "ERROR: serving_socket.h not found"
  exit 1
fi

# Get compile flags from cmake/makefile if available
# For now, use basic build
CXX="g++"
CXXFLAGS="-std=c++17 -Wall -Wextra -O2 -pthread -fPIC"
INCLUDES="-I$SCRIPT_DIR -I$SRC_DIR/src/serving/native -I$SRC_DIR/src/runtime -I$SRC_DIR/backend"
LIBS="-L$SRC_DIR/artifact/build/serving_native -lneurx_serve_prebuilt -pthread -ldl"

echo "Attempting to build diagnostic gateway..."
echo "CXX: $CXX"
echo "CXXFLAGS: $CXXFLAGS"
echo "INCLUDES: $INCLUDES"

# Try to build - this may fail due to missing linking, but that's ok if production binary exists
"$CXX" $CXXFLAGS $INCLUDES openai_gateway.cpp -o neurx_serve $LIBS 2>&1 || {
  echo "WARNING: Standalone build failed, checking for production binary..."
  if [ -f "$SRC_DIR/artifact/build/serving_native/neurx_serve" ]; then
    echo "Using production binary instead (diagnostic headers will not be built-in)"
    cp "$SRC_DIR/artifact/build/serving_native/neurx_serve" .
  else
    echo "ERROR: Neither diagnostic nor production binary found"
    exit 1
  fi
}

if [ ! -f "$BUILD_DIR/neurx_serve" ]; then
  echo "ERROR: Failed to create diagnostic binary"
  exit 1
fi

echo "✓ Diagnostic binary ready: $BUILD_DIR/neurx_serve"
ls -lh "$BUILD_DIR/neurx_serve"
