import json
import zipfile
from pathlib import Path

project_root = Path(__file__).resolve().parent.parent
data_path = project_root / "data" / "1797832421911-twiggy_genie_v1.zip"

with zipfile.ZipFile(data_path, "r") as archive:
    with archive.open("twiggy_genie_v1/restaurants.json") as file:
        restaurants = json.load(file)

    with archive.open("twiggy_genie_v1/dishes.json") as file:
        dishes = json.load(file)

def get_menu(
    dishes,
    restaurant_id,
    budget,
    *,
    name=None,
    min_rating=None,
    veg_type=None,
    jain_only=False,
    spice_level=None,
    allergens=()
):
    menu = []
    blocked = set(allergens)

    for dish in dishes:
        if dish["restaurant_id"] != restaurant_id or dish["price"] > budget:
            continue

        if name is not None and name.casefold() not in dish["name"].casefold():
            continue

        if min_rating is not None and dish["rating"] < min_rating:
            continue

        if veg_type is not None and dish["veg_type"] != veg_type:
            continue

        if jain_only and not dish["jain_friendly"]:
            continue

        if spice_level is not None and dish["spice_level"] != spice_level:
            continue

        if blocked.intersection(dish["allergens"]):
            continue

        menu.append(dish)

    return menu


filtered_menu = get_menu(
    dishes,
    restaurant_id="R001",
    budget=300,
    min_rating=4.5,
    veg_type="veg",
    allergens=["peanut"]
)

print(f"Total matching dishes: {len(filtered_menu)}")

for item in filtered_menu:
    print(f"- {item['name']} | ₹{item['price']} | Rating: {item['rating']}")


assert len(filtered_menu) == 1, "Expected exactly one dish"

assert filtered_menu[0]["id"] == "D0007", "Expected Medu Vada (D0007)"

cases = [
    (None, [], 15),
    ("veg", [], 13),
    ("veg", ["peanut"], 10),
    ("veg", ["gluten"], 11),
    ("veg", ["peanut", "gluten"], 8),
]

for diet, blocked, expected in cases:
    result = get_menu(
        dishes,
        "R001",
        300,
        veg_type=diet,
        allergens=blocked
    )

    actual = len(result)

    assert actual == expected, f"{diet}, {blocked}: expected {expected}, got {actual}"

    for dish in result:
        assert set(blocked).isdisjoint(dish["allergens"]), dish["id"]

print("All 6 menu tests passed.")