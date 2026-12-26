import asyncio
import json

import httpx


async def main():

    base_url = "http://127.0.0.1:8000"

    async with httpx.AsyncClient(timeout=120) as client:

        response = await client.post(
            f"{base_url}/api/eval/token",
            json={
                "diet": "veg",
                "allergens": ["peanut"],
                "city": "Bengaluru",
                "budget": 500
            }
        )

        response.raise_for_status()

        client.headers["Authorization"] = (
            "Bearer " + response.json()["token"]
        )

        conversation_id = None

        while True:

            message = input("\nYou: ")

            if message.lower() == "exit":
                break

            async with client.stream(
                "POST",
                f"{base_url}/api/genie/chat",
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
                            conversation_id = data["conversation_id"]

                        elif event == "tool_call":
                            print(f"Tool: {data['name']}")

                        elif event == "final":
                            print(f"\nGenie: {data['message']}")

                        elif event == "error":
                            print(data["message"])


if __name__ == "__main__":
    asyncio.run(main())