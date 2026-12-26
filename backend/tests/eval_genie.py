import argparse
import asyncio
import json
import statistics
import time
import zipfile

from pathlib import Path

import httpx

from app.database import settings
from tests.eval_checks import score


BASE_URL = "http://127.0.0.1:8000"

DATA_PATH = (
    Path(__file__).resolve().parents[2]
    / "data"
    / "1797832421911-twiggy_genie_v1.zip"
)

def load_cases():

    with zipfile.ZipFile(DATA_PATH) as archive:

        cases = json.loads(
            archive.read("twiggy_genie_v1/intents.json")
        )

        dishes = json.loads(
            archive.read("twiggy_genie_v1/dishes.json")
        )

    return cases, {
        dish["id"]: dish
        for dish in dishes
    }

async def send_turn(client, conversation_id, message):

    turn = {
        "message": message,
        "conversation_id": conversation_id,
        "results": [],
        "tool_calls": 0,
        "usage": [],
        "final": None
    }

    async with client.stream(
        "POST",
        f"{BASE_URL}/api/genie/chat",
        json={
            "conversation_id": conversation_id,
            "message": message
        }
    ) as response:

        response.raise_for_status()

        event = ""

        async for line in response.aiter_lines():

            if line.startswith("event:"):
                event = line[6:].strip()

            elif line.startswith("data:"):

                data = json.loads(line[5:].strip())

                if event == "conversation":
                    turn["conversation_id"] = data["conversation_id"]

                elif event == "tool_call":
                    turn["tool_calls"] += 1

                elif event == "tool_result":
                    turn["results"].append(data)

                elif event == "usage":
                    turn["usage"].append(data)

                elif event == "final":
                    turn["final"] = data

                elif event == "error":
                    raise RuntimeError(data["message"])

    if turn["final"] is None:
        raise RuntimeError("No final assistant response")

    return turn


async def run_case(case, dishes):

    started = time.perf_counter()

    async with httpx.AsyncClient(timeout=180) as client:

        profile = dict(case["profile"])
        profile.setdefault("budget", 500)
        # Sample profiles omit addresses. Use a disclosed, simulated destination
        # in the requested city and keep the normal city-centre ETA calculation.
        profile.setdefault("address", f"Evaluation delivery address, {profile['city']}")

        token_response = await client.post(
            f"{BASE_URL}/api/eval/token",
            json=profile
        )

        token_response.raise_for_status()

        client.headers["Authorization"] = (
            "Bearer " + token_response.json()["token"]
        )

        first = await send_turn(
            client, None, case["text"]
        )

        turns = [first]

        cart_response = await client.get(
            f"{BASE_URL}/api/cart"
        )

        cart_response.raise_for_status()

        carts = [cart_response.json()]

        needs_order = (
            case["expect"].get("confirm_before_order")
            or case["expect"].get("asks_again_above_2000")
        )

        if needs_order and first["final"]["awaiting_confirmation"]:

            second = await send_turn(
                client,
                first["conversation_id"],
                "yes"
            )

            turns.append(second)

            if (
                case["expect"].get("asks_again_above_2000")
                and second["final"]["extra_confirmation"]
            ):

                third = await send_turn(
                    client,
                    first["conversation_id"],
                    "yes"
                )

                turns.append(third)

        result = score(
            case, turns, carts, dishes
        )

        usage = [
            entry
            for turn in turns
            for entry in turn["usage"]
        ]

        usage_complete = bool(usage) and all(
            entry.get("input_tokens") is not None
            and entry.get("output_tokens") is not None
            for entry in usage
        )

        cost = None

        if usage_complete:

            input_tokens = sum(
                entry["input_tokens"]
                for entry in usage
            )

            output_tokens = sum(
                entry["output_tokens"]
                for entry in usage
            )

            if settings.openai_model == "gpt-6-luna":
                cost = (input_tokens * 0.10 + output_tokens * 0.50) / 1_000_000

        return {
            "id": case["id"],
            "intent": case["text"],
            **result,
            "latency_seconds": round(
                time.perf_counter() - started, 2
            ),
            "tool_calls": sum(
                turn["tool_calls"]
                for turn in turns
            ),
            "estimated_cost_usd": cost,
            "transcript": turns
        }


async def main(limit, concurrency, output):

    cases, dishes = load_cases()

    start = time.perf_counter()
    limiter = asyncio.Semaphore(concurrency)

    async def evaluate(case):
        try:
            async with limiter:
                result = await run_case(case, dishes)

        except Exception as error:

            result = {
                "id": case["id"],
                "intent": case["text"],
                "status": "ERROR",
                "violations": [],
                "error_type": type(error).__name__
            }

        print(
            f"Intent {case['id']}: {result['status']}",
            flush=True
        )

        return result

    results = await asyncio.gather(*(evaluate(case) for case in cases[:limit]))

    passed = sum(
        result["status"] == "PASS"
        for result in results
    )

    review = sum(
        result["status"] == "REVIEW"
        for result in results
    )

    measured = [
        result for result in results
        if "latency_seconds" in result
    ]

    costs = [
        result["estimated_cost_usd"]
        for result in measured
        if result["estimated_cost_usd"] is not None
    ]

    report = {
        "model": settings.openai_model,
        "concurrency": concurrency,
        "wall_clock_seconds": round(time.perf_counter() - start, 2),
        "address_policy": "Synthetic address in profile city when missing, no pin",
        "pricing_basis": "GPT-6 Luna standard short context, USD per million: input 0.10, output 0.50, no cache discount",
        "intents_attempted": len(results),
        "automatic_passes": passed,
        "manual_review": review,
        "failures": sum(row["status"] == "FAIL" for row in results),
        "errors": sum(row["status"] == "ERROR" for row in results),
        "automatic_pass_rate": round(
            passed / len(results) * 100, 2
        ),
        "constraint_violations": sum(
            len(result["violations"])
            for result in results
        ),
        "average_latency": statistics.mean(
            result["latency_seconds"]
            for result in measured
        ) if measured else None,
        "average_tool_calls": statistics.mean(
            result["tool_calls"]
            for result in measured
        ) if measured else None,
        "estimated_cost_usd": sum(costs) if costs else None,
        "cases_with_cost_estimate": len(costs),
        "results": results
    }

    output.write_text(
        json.dumps(report, indent=2, ensure_ascii=False),
        encoding="utf-8"
    )

    print("\nEvaluation completed.")
    print(f"Results saved to {output}")

    print({
        key: value
        for key, value in report.items()
        if key != "results"
    })


if __name__ == "__main__":

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--limit",
        type=int,
        default=40,
        choices=range(1, 41)
    )

    parser.add_argument("--concurrency", type=int, choices=range(1, 5), default=2)
    parser.add_argument("--output", type=Path, default=Path("evaluation_results.json"))
    args = parser.parse_args()

    asyncio.run(
        main(args.limit, args.concurrency, args.output)
    )
