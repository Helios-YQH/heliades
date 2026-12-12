"""One-way numeric feature worker. Invoked with isolated Python, no model credentials."""

import json
import math
import resource
import sys

import quickjs


def compute(script, images):
    if not isinstance(script, str) or not 1 <= len(script.encode()) <= 3500:
        raise ValueError("script length")
    size = None
    batch = []
    for pixels in images:
        vm = quickjs.Context()
        vm.set_memory_limit(16 * 1024**2)
        vm.set_max_stack_size(128 * 1024)
        vm.set_time_limit(0.12)
        js = (
            """'use strict';
globalThis.Date=undefined; Math.random=undefined;
const n=96;
JSON.stringify((function(p){
"""
            + script
            + "\n})("
            + json.dumps(pixels, separators=(",", ":"))
            + "))"
        )
        raw = vm.eval(js)
        if not isinstance(raw, str) or len(raw) > 12000:
            raise ValueError("return a small numeric array")
        features = json.loads(raw)
        if not isinstance(features, list) or not 1 <= len(features) <= 256:
            raise ValueError("return an Array of length 1..256")
        if size is None:
            size = len(features)
        if len(features) != size or not all(
            type(x) in (float, int) and abs(x) < 1e12 and math.isfinite(x) for x in features
        ):
            raise ValueError("expected fixed-length finite numeric features")
        batch.append(features)
    return batch


if __name__ == "__main__":
    resource.setrlimit(resource.RLIMIT_AS, (384 * 1024**2,) * 2)
    resource.setrlimit(resource.RLIMIT_CPU, (25, 26))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    try:
        task = json.load(sys.stdin)
        print(json.dumps(compute(task["script"], task["images"]), allow_nan=False))
    except (
        ValueError,
        TypeError,
        RuntimeError,
        quickjs.JSException,
        RecursionError,
        OverflowError,
        MemoryError,
    ) as exc:
        print(json.dumps({"error": str(exc)[:200]}))
