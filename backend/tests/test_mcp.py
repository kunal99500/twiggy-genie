import asyncio

import httpx

from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client


async def main():

    async with httpx.AsyncClient() as client:

        response = await client.post(
            "http://127.0.0.1:8000/api/eval/token",
            json={
                "diet": "veg",
                "allergens": ["peanut"],
                "city": "Bengaluru",
                "budget": 500
            }
        )

        response.raise_for_status()
        token = response.json()["token"]

    async with httpx.AsyncClient(
        headers={"Authorization": f"Bearer {token}"}
    ) as client:

        async with streamable_http_client(
            "http://127.0.0.1:8000/mcp",
            http_client=client
        ) as (reader, writer, _):

            async with ClientSession(reader, writer) as session:

                await session.initialize()

                tools = await session.list_tools()

                print("Available tools:", [
                    tool.name for tool in tools.tools
                ])

                result = await session.call_tool("view_cart", {})

                print(result.structuredContent)


if __name__ == "__main__":
    asyncio.run(main())