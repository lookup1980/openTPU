# Source at the root of the study checkout, after preparing build/venv.
source "$PWD/build/venv/bin/activate"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OTPU_BUILD_JOBS=3
export BEND_NO_TELEMETRY=1 HF_HUB_DISABLE_TELEMETRY=1
if [[ -d build/study/vl/bin ]]; then
    export PATH="$PWD/build/study/vl/bin:$PATH" VERILATOR_ROOT="$PWD/build/study/vl/share/verilator"
    # Use the system linker by default. One x2 test overrides MAKEFLAGS.
    export OBJCACHE="" MAKEFLAGS="CFG_LDFLAGS_VERILATED="
fi
if [[ -x build/study/mold/usr/bin/ld.mold ]]; then
    export PATH="$PWD/build/study/mold/usr/bin:$PATH"
    export LD_LIBRARY_PATH="$PWD/build/study/mold/usr/lib/x86_64-linux-gnu${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
fi
if [[ -x build/study/cache/usr/bin/ccache ]]; then
    export LD_LIBRARY_PATH="$PWD/build/study/cache/usr/lib/x86_64-linux-gnu${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
    export OBJCACHE="$PWD/build/study/cache/usr/bin/ccache" CCACHE_DIR="$PWD/build/study/ccache"
    export CCACHE_BASEDIR="$PWD" CCACHE_MAXSIZE=12G
fi
if [[ -f models/Qwen3-0.6B/model.safetensors ]]; then
    export OTPU_X2_QWEN3="$PWD/models/Qwen3-0.6B"
fi
