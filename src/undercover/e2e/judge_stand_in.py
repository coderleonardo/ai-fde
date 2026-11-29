"""A stand-in for OpenRouter's Decisions endpoint in the end-to-end tests.

It grades every explanation a B and costs a fraction of a cent, so no test reaches
the judge or spends anything.
"""

import sys

import uvicorn
from fastapi import FastAPI

app = FastAPI(title="Judge stand-in")


@app.post("/api/alpha/decisions")
def decide() -> dict:
    """Answer the judge's three questions as Jev does, the same way each time."""
    return {
        "answers": {
            "grade": {
                "type": "score",
                "score": 2.1,
                "probabilities": {"0": 0.05, "1": 0.15, "2": 0.45, "3": 0.35},
            },
            "same_grounds": {"type": "noul", "noul": 0.9},
            "same_section": {"type": "noul", "noul": 0.3},
        },
        "model": "typesafe/jev-1.13",
        "usage": {"input_tokens": 200, "output_tokens": 3, "cost": 0.00002},
    }


if __name__ == "__main__":
    uvicorn.run(app, port=int(sys.argv[1]))
