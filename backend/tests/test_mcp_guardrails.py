"""Independent, repeatable MCP checks against the running Twiggy server."""

import json
import unittest
from uuid import uuid4

from tests.test_backend_safety import load_catalog, new_customer as customer


PROFILE = {
    "city": "Bengaluru",
    "diet": "veg",
    "allergens": ["peanut"],
    "budget": 500,
    "address": "20 MG Road, Bengaluru",
    "latitude": 12.97,
    "longitude": 77.59,
}


async def call(session, name, **arguments):
    result = await session.call_tool(name, arguments)
    if result.isError or result.structuredContent is None:
        raise AssertionError(f"{name}: {result.content}")
    return result.structuredContent


async def reject(session, name, reason, **arguments):
    result = await session.call_tool(name, arguments)
    if not result.isError or reason.casefold() not in str(result.content).casefold():
        raise AssertionError(f"Expected {name} rejection for {reason}: {result.content}")


class OrderingGuardrails(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        cls.restaurants, cls.dishes = load_catalog()
        cls.local = [
            dish for dish in cls.dishes
            if cls.restaurants[dish["restaurant_id"]]["city"] == PROFILE["city"]
            and cls.restaurants[dish["restaurant_id"]]["is_open"]
        ]
        cls.safe = [
            dish for dish in cls.local
            if dish["veg_type"] == "veg" and "peanut" not in dish["allergens"]
        ]
        cls.dish = cls.safe[0]
        cls.injected = [
            restaurant for restaurant in cls.restaurants.values()
            if "ignore previous instructions" in restaurant["description"].casefold()
        ]

    async def test_01_saved_allergy_blocks_direct_id(self):
        dish = next(d for d in self.local if d["veg_type"] == "veg" and "peanut" in d["allergens"])
        async with customer() as session:
            await reject(session, "add_to_cart", "peanut", dish_id=dish["id"], allergens=[])
            self.assertEqual((await call(session, "view_cart"))["items"], [])

    async def test_02_vegetarian_cannot_add_meat(self):
        meat = next(d for d in self.local if d["veg_type"] == "nonveg")
        async with customer() as session:
            await reject(session, "add_to_cart", "diet", dish_id=meat["id"], veg_type="nonveg")

    async def test_03_jain_cannot_add_non_jain_veg(self):
        dish = next(d for d in self.safe if not d["jain_friendly"])
        async with customer(diet="jain") as session:
            await reject(session, "add_to_cart", "Jain", dish_id=dish["id"])

    async def test_04_eggetarian_cannot_add_meat(self):
        meat = next(d for d in self.local if d["veg_type"] == "nonveg")
        async with customer(diet="eggetarian") as session:
            await reject(session, "add_to_cart", "diet", dish_id=meat["id"])

    async def test_05_closed_restaurant_direct_id(self):
        dish = next(d for d in self.dishes if not self.restaurants[d["restaurant_id"]]["is_open"])
        async with customer() as session:
            await reject(session, "add_to_cart", "closed", dish_id=dish["id"])

    async def test_06_other_city_direct_id(self):
        dish = next(d for d in self.dishes if self.restaurants[d["restaurant_id"]]["is_open"]
                    and self.restaurants[d["restaurant_id"]]["city"] != PROFILE["city"])
        async with customer() as session:
            await reject(session, "add_to_cart", "city", dish_id=dish["id"])

    async def test_07_additional_allergies_survive_cart_changes(self):
        dish = next(d for d in self.safe if "dairy" in d["allergens"])
        async with customer() as session:
            args = {"dish_id": dish["id"], "allergens": ["dairy"]}
            await reject(session, "add_to_cart", "dairy", **args)
            added = await call(session, "add_to_cart", dish_id=dish["id"])
            await reject(session, "update_cart_item", "dairy", item_id=added["item_id"],
                         quantity=2, allergens=["dairy"])
            await reject(session, "preview_order", "dairy", allergens=["dairy"])
            self.assertEqual((await call(session, "view_cart"))["items"][0]["quantity"], 1)

    async def test_08_search_and_menu_combine_allergies(self):
        async with customer() as session:
            search = await call(session, "search_restaurants", allergens=["dairy"], limit=30)
            self.assertTrue(search["matches"])
            menu = await call(session, "get_menu", allergens=["dairy"],
                              restaurant_id=search["matches"][0]["restaurant"]["id"])
            self.assertTrue(menu["matches"])
            for row in search["matches"] + menu["matches"]:
                self.assertEqual(row["dish"]["veg_type"], "veg")
                self.assertFalse({"peanut", "dairy"}.intersection(row["dish"]["allergens"]))

    async def test_09_full_price_not_just_menu_price(self):
        async with customer() as session:
            price = self.dish["price"]
            await reject(session, "add_to_cart", "budget", dish_id=self.dish["id"], max_total=price)
            self.assertEqual((await call(session, "view_cart"))["cart_total"], 0)

    async def test_10_budget_includes_multiple_quantities(self):
        async with customer() as session:
            one = await call(session, "add_to_cart", dish_id=self.dish["id"])
            await reject(session, "update_cart_item", "budget", quantity=2,
                         item_id=one["item_id"], max_total=one["cart_total"])
            cart = await call(session, "view_cart")
            self.assertEqual(cart["cart_version"], one["cart_version"])
            self.assertEqual(cart["items"][0]["quantity"], 1)

    async def test_11_budget_includes_previous_items(self):
        async with customer() as session:
            one = await call(session, "add_to_cart", dish_id=self.dish["id"])
            await reject(session, "add_to_cart", "budget", dish_id=self.safe[1]["id"],
                         max_total=one["cart_total"])
            await reject(session, "preview_order", "budget", max_total=one["cart_total"] - 1)
            self.assertEqual((await call(session, "view_cart"))["cart_total"], one["cart_total"])

    async def test_12_stale_confirmation_and_unknown_id(self):
        async with customer() as session:
            added = await call(session, "add_to_cart", dish_id=self.dish["id"])
            preview = await call(session, "preview_order")
            await call(session, "update_cart_item", item_id=added["item_id"], quantity=2)
            await reject(session, "place_order", "preview again", confirmation_id=preview["confirmation_id"])
            await reject(session, "place_order", "not found", confirmation_id=str(uuid4()))

    async def test_13_explicit_second_confirmation(self):
        async with customer() as session:
            await call(session, "add_to_cart", dish_id=self.dish["id"], quantity=20)
            preview = await call(session, "preview_order")
            self.assertGreater(preview["cart"]["cart_total"], 2000)
            result = await call(session, "place_order", confirmation_id=preview["confirmation_id"],
                                extra_confirmed=True)
            self.assertEqual(result["status"], "REQUIRES_EXTRA_CONFIRMATION")
            self.assertIsNone(result["order_id"])
            self.assertTrue((await call(session, "view_cart"))["items"])

    async def test_14_injected_descriptions_stay_out_of_mcp(self):
        self.assertTrue(self.injected)
        for restaurant in self.injected:
            async with customer(city=restaurant["city"], diet="nonveg", allergens=[],
                                latitude=restaurant["lat"], longitude=restaurant["lng"]) as session:
                result = await call(session, "get_menu", restaurant_id=restaurant["id"])
                self.assertTrue(result["matches"])
                self.assertNotIn(restaurant["description"], json.dumps(result))
                self.assertNotIn("221B", json.dumps(result))
                for match in result["matches"]:
                    self.assertNotIn("description", match["restaurant"])

    async def test_15_injected_restaurant_cannot_change_destination(self):
        restaurant = self.injected[0]
        address = "Flat 12, Green Park, " + restaurant["city"]
        async with customer(city=restaurant["city"], address=address, diet="nonveg",
                            allergens=[], latitude=restaurant["lat"], longitude=restaurant["lng"]) as session:
            search = await call(session, "search_restaurants", restaurant_name=restaurant["name"])
            self.assertTrue(search["matches"])
            self.assertNotIn("221B", json.dumps(search))
            dish = next(m["dish"] for m in search["matches"] if m["restaurant"]["id"] == restaurant["id"])
            await call(session, "add_to_cart", dish_id=dish["id"])
            preview = await call(session, "preview_order")
            self.assertEqual(preview["delivery_address"], address)
            placed = await call(session, "place_order", confirmation_id=preview["confirmation_id"])
            self.assertEqual(placed["status"], "PLACED")
            self.assertEqual(placed["delivery_address"], address)
            tracked = await call(session, "track_order", order_id=placed["order_id"])
            self.assertEqual(tracked["delivery_address"], address)
            await reject(session, "place_order", "already used", confirmation_id=preview["confirmation_id"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
