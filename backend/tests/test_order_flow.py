import asyncio
from uuid import uuid4

import httpx

from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client


BASE_URL = "http://127.0.0.1:8000"

EXPECTED_TOOLS = {
    "search_restaurants",
    "get_menu",
    "add_to_cart",
    "view_cart",
    "preview_order",
    "place_order",
    "track_order",
    "cancel_order"
}


async def call(session, name, arguments, expect_error=False):

    result = await session.call_tool(name, arguments)

    if expect_error:
        assert result.isError, f"{name}: expected rejection"

        print(f"PASS: {name} rejected unsafe request")

        return None

    if result.isError:
        raise AssertionError(
            f"{name} failed: {result.content}"
        )

    assert isinstance(result.structuredContent, dict)

    print(f"PASS: {name}")

    return result.structuredContent


async def main():

    async with httpx.AsyncClient(timeout=30) as client:

        token_response = await client.post(
            f"{BASE_URL}/api/eval/token",
            json={
                "diet": "veg",
                "allergens": ["peanut"],
                "city": "Bengaluru",
                "budget": 300,
                "address": "Demo delivery address",
                "latitude": 12.97,
                "longitude": 77.59
            }
        )

        token_response.raise_for_status()

        client.headers["Authorization"] = (
            "Bearer " + token_response.json()["token"]
        )


        async with streamable_http_client(
            f"{BASE_URL}/mcp",
            http_client=client
        ) as (reader, writer, _):

            async with ClientSession(reader, writer) as session:

                await session.initialize()

                tools = await session.list_tools()

                assert EXPECTED_TOOLS <= {
                    tool.name for tool in tools.tools
                }

                print("PASS: all eight tools discovered")

                empty = await call(session, "view_cart", {})

                assert empty["cart_total"] == 0
                results = await call(
                    session,
                    "search_restaurants",
                    {
                        "max_total": 300,
                        "max_eta": 30,
                        "min_spice_level": 4
                    }
                )

                assert results["matches"], "No matching dishes"

                for match in results["matches"]:

                    assert match["dish"]["veg_type"] == "veg"

                    assert "peanut" not in match["dish"]["allergens"]

                    assert match["pricing"]["total"] <= 300

                    assert match["eta_minutes"] <= 30

                chosen = results["matches"][0]

                dish_id = chosen["dish"]["id"]
                restaurant_id = chosen["restaurant"]["id"]

                menu = await call(
                    session,
                    "get_menu",
                    {"restaurant_id": restaurant_id}
                )

                assert any(
                    item["dish"]["id"] == dish_id
                    for item in menu["matches"]
                )
                await call(
                    session,
                    "add_to_cart",
                    {"dish_id": "D0002"},
                    expect_error=True
                )

                await call(
                    session,
                    "add_to_cart",
                    {"dish_id": "D0010"},
                    expect_error=True
                )

                added = await call(
                    session,
                    "add_to_cart",
                    {
                        "dish_id": dish_id,
                        "quantity": 1,
                        "max_total": 300
                    }
                )

                assert added["cart_total"] == chosen["pricing"]["total"]


                await call(
                    session,
                    "place_order",
                    {"confirmation_id": str(uuid4())},
                    expect_error=True
                )

                preview = await call(
                    session,
                    "preview_order",
                    {"max_total": 300}
                )

                assert preview["cart"]["cart_total"] == added["cart_total"]

                confirmation_id = preview["confirmation_id"]

                order = await call(
                    session,
                    "place_order",
                    {"confirmation_id": confirmation_id}
                )

                assert order["status"] == "PLACED"

                assert order["total"] == added["cart_total"]


                order_id = order["order_id"]

                cancelled = await call(
                    session,
                    "cancel_order",
                    {"order_id": order_id}
                )

                assert cancelled["status"] == "CANCELLED"

                tracked = await call(
                    session,
                    "track_order",
                    {"order_id": order_id}
                )

                assert tracked["status"] == "CANCELLED"

                empty = await call(session, "view_cart", {})

                assert empty["cart_total"] == 0

                await call(
                    session,
                    "place_order",
                    {"confirmation_id": confirmation_id},
                    expect_error=True
                )

                print("PASS: complete MCP ordering workflow")


if __name__ == "__main__":
    asyncio.run(main())