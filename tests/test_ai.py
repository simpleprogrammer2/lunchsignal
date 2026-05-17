import asyncio
import os
from src.core.icebreaker import IcebreakerEngine
from dotenv import load_dotenv

load_dotenv()

async def test_icebreaker():
    print("Testing Icebreaker Engine...")
    try:
        engine = IcebreakerEngine()
        result = await engine.generate_icebreaker("The future of distributed scientific computing")
        print("\n--- AI Result ---")
        print(result)
        print("--- End of Result ---\n")
    except Exception as e:
        print(f"Test Failed: {e}")

if __name__ == "__main__":
    asyncio.run(test_icebreaker())
