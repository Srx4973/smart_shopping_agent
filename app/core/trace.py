import json
import pathlib
import time

BASE_DIR = pathlib.Path(__file__).resolve().parents[2]
TRACE_PATH = BASE_DIR / "logs" / "trace.jsonl"


def traced(node_name, fn):
    def wrapper(state):
        t0 = time.time()
        result = None
        error = None
        try:
            result = fn(state)
            return result
        except Exception as e:
            error = f"{type(e).__name__}: {e}"
            raise
        finally:
            TRACE_PATH.parent.mkdir(parents=True, exist_ok=True)
            record = {
                "ts": time.time(),
                "node": node_name,
                "duration_ms": int((time.time() - t0) * 1000),
                "error": error,
                "input_keys": list(state.keys()) if isinstance(state, dict) else None,
                "output_keys": list(result.keys()) if isinstance(result, dict) else None,
            }
            with TRACE_PATH.open("a", encoding="utf-8") as f:
                f.write(json.dumps(record, ensure_ascii=False) + "\n")

    return wrapper