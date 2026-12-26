import asyncio

from app.services.genie import get_genie_model


async def main():
    model = get_genie_model()

    response = await model.ainvoke(
        "Reply with exactly these words: Genie is ready."
    )

    print(response.text)


if __name__ == "__main__":
    asyncio.run(main())