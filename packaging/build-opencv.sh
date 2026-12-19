#!/bin/bash
set -euo pipefail
root=$1
python=$2
deps="$root/build-deps"
archive="$root/opencv.tar.gz"
if [[ ! -f "$archive" ]]; then
    curl -fsSL --retry 2 https://codeload.github.com/opencv/opencv/tar.gz/refs/tags/4.8.1 -o "$archive.part"
    mv "$archive.part" "$archive"
fi
echo "62f650467a60a38794d681ae7e66e3e8cfba38f445e0bf87867e2f2cdc8be9d5  $archive" | shasum -a 256 -c -
[[ -f "$root/opencv-4.8.1/CMakeLists.txt" ]] || tar -xf "$archive" -C "$root"
uv pip install --target "$deps" cmake==3.31.6 ninja==1.13.2
cmake="$deps/cmake/data/bin/cmake"
export PYTHONPATH="$root/site-packages"
export MACOSX_DEPLOYMENT_TARGET=10.15
"$cmake" -S "$root/opencv-4.8.1" -B "$root/native" -G Ninja \
    -DCMAKE_MAKE_PROGRAM="$deps/bin/ninja" -DCMAKE_OSX_ARCHITECTURES=x86_64 \
    -DCMAKE_OSX_DEPLOYMENT_TARGET=10.15 -DCMAKE_BUILD_TYPE=Release \
    -DBUILD_LIST=core,imgproc,dnn,objdetect,python3 -DBUILD_SHARED_LIBS=OFF \
    -DBUILD_TESTS=OFF -DBUILD_PERF_TESTS=OFF -DBUILD_opencv_apps=OFF \
    -DWITH_IPP=OFF -DWITH_OPENCL=OFF -DWITH_FFMPEG=OFF -DWITH_AVFOUNDATION=OFF \
    -DWITH_OPENEXR=OFF -DWITH_ITT=OFF -DWITH_JASPER=OFF -DWITH_OPENJPEG=OFF \
    -DWITH_TIFF=OFF -DWITH_WEBP=OFF -DWITH_JPEG=OFF -DWITH_PNG=OFF -DWITH_VTK=OFF \
    -DBUILD_ZLIB=ON -DWITH_PROTOBUF=ON -DBUILD_PROTOBUF=ON -DWITH_EIGEN=OFF \
    -DCMAKE_DISABLE_FIND_PACKAGE_PkgConfig=ON -DCMAKE_IGNORE_PREFIX_PATH='/opt/local;/usr/local' \
    -DCPU_DISPATCH= -DPYTHON3_EXECUTABLE="$python" \
    -DPYTHON3_LIBRARY="$(dirname "$python")/../lib/libpython3.11.dylib" \
    -DPYTHON3_INCLUDE_DIR="$("$python" -c 'import sysconfig; print(sysconfig.get_path("include"))')" \
    -DPYTHON3_NUMPY_INCLUDE_DIRS="$("$python" -c 'import numpy; print(numpy.get_include())')" \
    -DOPENCV_SKIP_PYTHON_LOADER=ON
"$cmake" --build "$root/native" --target opencv_python3 -j 3
