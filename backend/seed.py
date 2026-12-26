import json
import zipfile
from pathlib import Path

from sqlalchemy import select, func
from sqlalchemy.dialects.postgresql import insert

from app.database import engine
from app.models import Restaurant, Dish


project_root = Path(__file__).resolve().parent.parent

data_path = project_root / "data" / "1797832421911-twiggy_genie_v1.zip"


def load_data():
    with zipfile.ZipFile(data_path, "r") as archive:
        restaurants = json.loads(
            archive.read("twiggy_genie_v1/restaurants.json")
        )

        dishes = json.loads(
            archive.read("twiggy_genie_v1/dishes.json")
        )

    return restaurants, dishes


def seed():
    restaurants, dishes = load_data()

    with engine.begin() as connection:
        restaurant_stmt = insert(Restaurant.__table__)
        restaurant_stmt = restaurant_stmt.on_conflict_do_nothing(
            index_elements=["id"]
        )

        connection.execute(restaurant_stmt, restaurants)

        dish_stmt = insert(Dish.__table__)
        dish_stmt = dish_stmt.on_conflict_do_nothing(
            index_elements=["id"]
        )

        connection.execute(dish_stmt, dishes)

        restaurant_count = connection.scalar(
            select(func.count()).select_from(Restaurant.__table__)
        )

        dish_count = connection.scalar(
            select(func.count()).select_from(Dish.__table__)
        )

    print(f"Total restaurants in database: {restaurant_count}")
    print(f"Total dishes in database: {dish_count}")
    print("Database seeding completed successfully.")


if __name__ == "__main__":
    seed()