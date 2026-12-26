from app.models import Dish


def apply_menu_filters(
    stmt,
    *,
    max_price=None,
    min_rating=0,
    veg_type=None,
    jain_only=False,
    spice_level=None,
    allergens=None,
    avoid_ingredients=None
):
    stmt = stmt.where(Dish.rating >= min_rating)

    if max_price is not None:
        stmt = stmt.where(Dish.price <= max_price)

    if veg_type is not None:
        stmt = stmt.where(Dish.veg_type == veg_type)

    if jain_only:
        stmt = stmt.where(
            Dish.jain_friendly.is_(True),
            Dish.veg_type == "veg"
        )

    if spice_level is not None:
        stmt = stmt.where(Dish.spice_level == spice_level)

    if allergens:
        stmt = stmt.where(~Dish.allergens.overlap(allergens))

    if avoid_ingredients:
        avoided = [
            ingredient.strip().lower()
            for ingredient in avoid_ingredients
        ]

        stmt = stmt.where(
            Dish.ingredients.is_not(None),
            ~Dish.ingredients.overlap(avoided)
        )

    return stmt