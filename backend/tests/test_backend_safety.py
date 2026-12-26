import unittest
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from zipfile import ZipFile
import json

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from app.services.pricing import calculate_pricing
from app.services.tracking import cancellation_allowed
from app.services.genie import apply_constraints, enforce_budget, genie_input, requested_allergens


BASE_URL = "http://127.0.0.1:8000"
DATA_PATH = Path(__file__).resolve().parents[2] / "data" / "1797832421911-twiggy_genie_v1.zip"


class PricingTests(unittest.TestCase):
    def test_delivery_thresholds(self):
        # subtotal, distance, expected delivery fee, expected full total
        cases = [
            (0, 0, 0, 0),
            (100, 3, 30, 140),
            (149, 7, 30, 191),
            (150, 7, 0, 163),
            (150, 9, 20, 183),
            (100, 9, 50, 160),
            (200, 7.5, 5, 220),
        ]
        for subtotal, distance, delivery_fee, total in cases:
            with self.subTest(subtotal=subtotal, distance=distance):
                quote = calculate_pricing(subtotal, distance)
                self.assertEqual(quote.delivery_fee, delivery_fee)
                self.assertEqual(quote.total, total)

    def test_cancellation_deadline(self):
        placed = datetime(2026, 1, 1, tzinfo=UTC)
        order = SimpleNamespace(status="PLACED", placed_at=placed)
        self.assertTrue(cancellation_allowed(order, placed + timedelta(seconds=14)))
        self.assertFalse(cancellation_allowed(order, placed + timedelta(seconds=15)))


class BudgetTests(unittest.TestCase):
    def test_budget_phrasing(self):
        examples = [
            ("something under 300", 300),
            ("food within ₹300", 300),
            ("no more than 300 rupees", 300),
            ("budget of 2,000", 2000),
            ("under 30 minutes", None),
            ("within 20 minutes and under ₹250", 250),
        ]
        for message, expected in examples:
            with self.subTest(message=message):
                self.assertEqual(genie_input(message).get("active_budget"), expected)

    def test_turn_restrictions_cannot_be_dropped(self):
        allergies = requested_allergens("No peanuts and soy. I am allergic to milk.")
        self.assertEqual(allergies, {"peanut", "soy", "dairy"})
        state = {"active_allergens": list(allergies), "active_budget": 300, "vegetarian": True}
        for name in ("search_restaurants", "get_menu", "add_to_cart", "update_cart_item", "preview_order"):
            call = {"name": name, "args": {"allergens": ["egg"], "veg_type": "nonveg", "max_total": 600}}
            args = apply_constraints(call, state)["args"]
            self.assertEqual(set(args["allergens"]), allergies | {"egg"})
            self.assertEqual(args["veg_type"], "veg")
            self.assertEqual(args["max_total"], 300)

    def test_tool_arguments_respect_active_budget(self):
        call = {"name": "add_to_cart", "args": {"dish_id": "example", "max_total": 900}}
        self.assertEqual(enforce_budget(call, 300)["args"]["max_total"], 300)
        call["args"]["max_total"] = 200
        self.assertEqual(enforce_budget(call, 300)["args"]["max_total"], 200)
        del call["args"]["max_total"]
        self.assertEqual(enforce_budget(call, 300)["args"]["max_total"], 300)


@asynccontextmanager
async def new_customer(**overrides):
    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.post(f"{BASE_URL}/api/eval/token", json={
            "diet": "veg",
            "allergens": ["peanut"],
            "city": "Bengaluru",
            "budget": 500,
            "address": "Independent test delivery address",
            "latitude": 12.97,
            "longitude": 77.59,
            **overrides,
        })
        response.raise_for_status()
        client.headers["Authorization"] = "Bearer " + response.json()["token"]
        async with streamable_http_client(f"{BASE_URL}/mcp", http_client=client) as (reader, writer, _):
            async with ClientSession(reader, writer) as session:
                await session.initialize()
                yield session


def load_catalog():
    with ZipFile(DATA_PATH) as archive:
        restaurants = json.loads(archive.read("twiggy_genie_v1/restaurants.json"))
        dishes = json.loads(archive.read("twiggy_genie_v1/dishes.json"))
    return {restaurant["id"]: restaurant for restaurant in restaurants}, dishes


class CommerceTests(unittest.IsolatedAsyncioTestCase):
    async def call(self, session, tool, arguments, rejected=False):
        result = await session.call_tool(tool, arguments)
        self.assertEqual(bool(result.isError), rejected, f"{tool}: {result.content}")
        return result.structuredContent

    async def test_mcp_security_and_checkout(self):
        restaurants, dishes = load_catalog()

        def in_open_city(dish):
            restaurant = restaurants[dish["restaurant_id"]]
            return restaurant["city"] == "Bengaluru" and restaurant["is_open"]

        nonveg = next(d for d in dishes if in_open_city(d) and d["veg_type"] == "nonveg")
        peanut = next(d for d in dishes if in_open_city(d) and d["veg_type"] == "veg" and "peanut" in d["allergens"])
        closed = next(d for d in dishes if restaurants[d["restaurant_id"]]["city"] == "Bengaluru" and not restaurants[d["restaurant_id"]]["is_open"] and d["veg_type"] == "veg" and "peanut" not in d["allergens"])
        other_city = next(d for d in dishes if restaurants[d["restaurant_id"]]["city"] != "Bengaluru" and restaurants[d["restaurant_id"]]["is_open"] and d["veg_type"] == "veg" and "peanut" not in d["allergens"])

        async with new_customer() as alice, new_customer() as bob:
            for forbidden in (nonveg, peanut, closed, other_city):
                await self.call(alice, "add_to_cart", {"dish_id": forbidden["id"]}, rejected=True)
            self.assertEqual((await self.call(alice, "view_cart", {}))["items"], [])
            print("PASS: diet, allergy, closed restaurant, city isolation")

            search = await self.call(alice, "search_restaurants", {"max_total": 500})
            self.assertTrue(search["matches"])
            for match in search["matches"]:
                self.assertEqual(match["dish"]["veg_type"], "veg")
                self.assertNotIn("peanut", match["dish"]["allergens"])
                self.assertLessEqual(match["pricing"]["total"], 500)
                self.assertEqual(match["restaurant"]["city"], "Bengaluru")
                self.assertTrue(match["restaurant"]["is_open"])
                self.assertNotIn("description", match["restaurant"])
            chosen = max(search["matches"], key=lambda match: match["dish"]["price"])
            dish_id = chosen["dish"]["id"]
            await self.call(alice, "add_to_cart", {"dish_id": dish_id, "max_total": 1}, rejected=True)
            self.assertEqual((await self.call(alice, "view_cart", {}))["items"], [])
            print("PASS: complete price budget and rejected-add rollback")

            added = await self.call(alice, "add_to_cart", {"dish_id": dish_id})
            item_id = added["item_id"]
            self.assertEqual((await self.call(bob, "view_cart", {}))["items"], [])
            await self.call(bob, "update_cart_item", {"item_id": item_id, "quantity": 2}, rejected=True)
            await self.call(bob, "remove_cart_item", {"item_id": item_id}, rejected=True)
            first = await self.call(alice, "preview_order", {})
            await self.call(bob, "place_order", {"confirmation_id": first["confirmation_id"]}, rejected=True)
            print("PASS: per-user cart and confirmation isolation")

            await self.call(alice, "update_cart_item", {"item_id": item_id, "quantity": 2, "max_total": 1}, rejected=True)
            cart = await self.call(alice, "view_cart", {})
            self.assertEqual(cart["items"][0]["quantity"], 1)
            self.assertEqual(cart["cart_version"], added["cart_version"])
            quantity = 2000 // chosen["dish"]["price"] + 1
            await self.call(alice, "update_cart_item", {"item_id": item_id, "quantity": quantity})
            await self.call(alice, "place_order", {"confirmation_id": first["confirmation_id"]}, rejected=True)
            print("PASS: rejected-update rollback and stale preview")

            preview = await self.call(alice, "preview_order", {})
            self.assertGreater(preview["cart"]["cart_total"], 2000)
            confirmation = {"confirmation_id": preview["confirmation_id"], "extra_confirmed": True}
            challenge = await self.call(alice, "place_order", confirmation)
            self.assertEqual(challenge["status"], "REQUIRES_EXTRA_CONFIRMATION")
            self.assertIsNone(challenge["order_id"])
            order = await self.call(alice, "place_order", confirmation)
            self.assertEqual(order["status"], "PLACED")
            self.assertEqual(order["total"], preview["cart"]["cart_total"])
            order_id = order["order_id"]
            cancelled = await self.call(alice, "cancel_order", {"order_id": order_id})
            self.assertEqual(cancelled["status"], "CANCELLED")
            await self.call(bob, "track_order", {"order_id": order_id}, rejected=True)
            await self.call(bob, "cancel_order", {"order_id": order_id}, rejected=True)
            await self.call(alice, "place_order", confirmation, rejected=True)
            print("PASS: extra confirmation, final price, cancellation, order isolation, replay protection")


if __name__ == "__main__":
    unittest.main(verbosity=2)
