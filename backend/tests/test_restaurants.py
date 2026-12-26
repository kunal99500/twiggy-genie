"""Regression checks for the HTTP catalogue, separate from MCP."""

import unittest

import httpx

from tests.test_backend_safety import BASE_URL, load_catalog


class RestaurantApiTests(unittest.TestCase):
    def test_menu_returns_filtered_dishes(self):
        restaurants, dishes = load_catalog()
        restaurant = next(row for row in restaurants.values() if row["is_open"])
        rid = restaurant["id"]
        rows = [dish for dish in dishes if dish["restaurant_id"] == rid]
        response = httpx.get(f"{BASE_URL}/api/restaurants/{rid}/menu", timeout=30)
        response.raise_for_status()
        self.assertEqual({dish["id"] for dish in response.json()}, {dish["id"] for dish in rows})

        filtered = httpx.get(
            f"{BASE_URL}/api/restaurants/{rid}/menu",
            params={"veg_type": "veg", "max_price": 300, "allergens": "peanut"},
            timeout=30,
        )
        filtered.raise_for_status()
        expected = {d["id"] for d in rows if d["veg_type"] == "veg"
                    and d["price"] <= 300 and "peanut" not in d["allergens"]}
        self.assertEqual({dish["id"] for dish in filtered.json()}, expected)

    def test_invalid_restaurant_returns_404(self):
        response = httpx.get(f"{BASE_URL}/api/restaurants/missing/menu", timeout=30)
        self.assertEqual(response.status_code, 404)

    def test_search_filters_and_eta(self):
        response = httpx.get(f"{BASE_URL}/api/restaurants/search", params={
            "city": "Bengaluru", "latitude": 12.97, "longitude": 77.59,
            "max_price": 300, "veg_type": "veg", "allergens": "peanut",
            "max_eta": 30, "min_rating": 4,
        }, timeout=30)
        response.raise_for_status()
        rows = response.json()
        self.assertTrue(rows)
        for match in rows:
            dish, restaurant = match["dish"], match["restaurant"]
            self.assertEqual(restaurant["city"], "Bengaluru")
            self.assertTrue(restaurant["is_open"])
            self.assertGreaterEqual(restaurant["rating"], 4)
            self.assertNotIn("description", restaurant)
            self.assertEqual(dish["veg_type"], "veg")
            self.assertLessEqual(dish["price"], 300)
            self.assertNotIn("peanut", dish["allergens"])
            self.assertLessEqual(match["eta_minutes"], 30)
            self.assertGreaterEqual(match["eta_minutes"], dish["prep_minutes"])
