"""Read-only FastAPI server for the single-run shop trace and static dashboard."""

import argparse
import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
import uvicorn

from twin.codec import shop_to_dict
from twin.scenario_a import SCENARIO_NAME, run_default_scenario
from twin.scenario_b import SCENARIO_NAME as SCENARIO_B_NAME, run_scenario_b

WEB_DIR = Path(__file__).resolve().parent.parent / "web"
DEFAULT_SCENARIO = "b"

SCENARIOS = {
    "a": (SCENARIO_NAME, run_default_scenario),
    "b": (SCENARIO_B_NAME, run_scenario_b),
}


def create_app(scenario: str | None = None) -> FastAPI:
    key = (scenario or os.environ.get("TWIN_SCENARIO") or DEFAULT_SCENARIO).strip().lower()
    if key not in SCENARIOS:
        raise ValueError(f"Unknown scenario {key!r}; expected one of {sorted(SCENARIOS)}")
    name, runner = SCENARIOS[key]
    shop = runner()
    trace = shop_to_dict(shop, name=name)

    app = FastAPI(title="Twin Shop Dashboard", docs_url=None, redoc_url=None)

    @app.get("/api/trace")
    def get_trace():
        return JSONResponse(content=trace)

    @app.get("/api/health")
    def get_health():
        return JSONResponse(
            content={
                "status": "ok",
                "name": trace.get("name"),
                "events": len(trace["timeline"]),
                "t0": trace["t0"],
                "t1": trace["t1"],
            }
        )

    if WEB_DIR.is_dir():
        app.mount("/", StaticFiles(directory=str(WEB_DIR), html=True), name="web")

    return app


app = create_app() if __name__ != "__main__" else None


def main():
    parser = argparse.ArgumentParser(description="Serve the read-only twin shop dashboard.")
    parser.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8000, help="Bind port (default: 8000)")
    parser.add_argument(
        "--scenario",
        choices=sorted(SCENARIOS),
        default=os.environ.get("TWIN_SCENARIO", DEFAULT_SCENARIO).strip().lower(),
        help=f"Scenario to run and serve (default: {DEFAULT_SCENARIO})",
    )
    args = parser.parse_args()
    uvicorn.run(create_app(args.scenario), host=args.host, port=args.port, reload=False)


if __name__ == "__main__":
    main()
