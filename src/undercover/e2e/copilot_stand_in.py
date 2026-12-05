"""A stand-in for the Copilot's AgentCore app in the end-to-end tests.

It plays one scripted turn through the app with the handler's sign-in, as the
Copilot does: a lookup, an action, a refusal and a confirmation; then, once the
handler signs off, it pays the claim and answers in markdown. It never calls a
model.
"""

import os
import sys
from threading import Thread

import httpx
import uvicorn
from fastapi import FastAPI, Request

app = FastAPI(title="Copilot stand-in")
CLAIM = "CLM-1005"
ANSWER = (
    "Paid. Here is what changed:\n\n"
    "| Claim | Paid |\n|---|---|\n| CLM-1005 | $1,250.00 |\n\n"
    "Nothing else needs you."
)


def call(sign_in: str, method: str, path: str, body: dict | None = None) -> dict:
    response = httpx.request(
        method,
        f"{os.environ['UNDERCOVER_API']}{path}",
        json=body,
        headers={"Authorization": f"Bearer {sign_in}"},
        timeout=10,
    )
    return response.json()


def card(sign_in: str, base: str, turn: str, step: dict, end: dict) -> None:
    started = call(sign_in, "POST", f"{base}/turns/{turn}/steps", step)
    call(sign_in, "POST", f"{base}/steps/{started['step_id']}/end", end)


def play_turn(conversation: str, turn: str, sign_in: str) -> None:
    base = f"/api/conversations/{conversation}"
    claim = call(sign_in, "GET", f"/api/claims/{CLAIM}")
    lookup = {"kind": "claims", "tool": "get_claim", "input": CLAIM, "detail": "x"}
    card(sign_in, base, turn, lookup, {"state": "done", "detail": "Asked", "reason": None})
    action = {"kind": "action", "tool": "start_dispatch", "input": "10", "detail": "x"}
    card(sign_in, base, turn, action, {"state": "done", "detail": "Asked", "reason": None})
    refused = {"kind": "action", "tool": "send_back_claim", "input": "CLM-1001", "detail": "x"}
    reason = "CLM-1001 is waiting, not awaiting_signoff"
    card(sign_in, base, turn, refused, {"state": "refused", "detail": "x", "reason": reason})
    customer = call(sign_in, "GET", f"/api/customers/{claim['customer_id']}")
    confirmation = {
        "claim_id": CLAIM,
        "customer": customer["name"],
        "amount": claim["payout"],
        "reason": claim["reasons"],
    }
    call(sign_in, "POST", f"{base}/turns/{turn}/pause", confirmation)


def answer(conversation: str, turn: str, choice: str, sign_in: str) -> None:
    base = f"/api/conversations/{conversation}"
    if choice == "sign_off":
        call(sign_in, "POST", f"/api/claims/{CLAIM}/sign-off")
    call(sign_in, "POST", f"{base}/turns/{turn}/finish", {"answer": ANSWER})


@app.post("/invocations")
async def invoke(request: Request) -> dict[str, bool]:
    """Take a turn or an answer, and play it out after answering."""
    payload = await request.json()
    ids = (payload["conversation_id"], payload["turn_id"])
    if payload["operation"] == "turn":
        work = Thread(target=play_turn, args=(*ids, payload["sign_in"]))
    else:
        args = (*ids, payload["answer"], payload["sign_in"])
        work = Thread(target=answer, args=args)
    work.start()
    return {"accepted": True}


@app.get("/ping")
def ping() -> dict[str, str]:
    return {"status": "Healthy"}


if __name__ == "__main__":
    uvicorn.run(app, port=int(sys.argv[1]))
