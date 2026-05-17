import os
import google.generativeai as genai
from dotenv import load_dotenv

load_dotenv()

class IcebreakerEngine:
    def __init__(self):
        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key:
            raise ValueError("GEMINI_API_KEY not found in environment.")
        genai.configure(api_key=api_key)
        # Using a stable, high-performance model
        self.model = genai.GenerativeModel('models/gemini-flash-latest')

    async def generate_icebreaker(self, topic: str):
        """
        Generates a funny, high-signal icebreaker or debate topic for a lunch match.
        """
        prompt = f"""
        Generate a funny, thought-provoking icebreaker or debate topic for a lunch meeting between two people interested in:
        Topic: {topic}
        
        Constraints:
        1. Speak like a witty but brilliant community moderator.
        2. Keep it under 3 sentences.
        3. Make it relevant to 'Science', 'Education', or 'Civic Action' if possible.
        4. Include a funny 'Actionable Challenge' (e.g., 'Try to explain this using only napkins').
        
        Output format:
        Title: [Funny Title]
        Icebreaker: [The content]
        """
        
        try:
            response = self.model.generate_content(prompt)
            return response.text
        except Exception as e:
            print(f"AI Icebreaker Error: {e}")
            return "Icebreaker: Try talking about why lunch is the most important meal for high-signal talk!"

if __name__ == "__main__":
    # Local test
    import asyncio
    async def test():
        engine = IcebreakerEngine()
        print(await engine.generate_icebreaker("Quantum Computing and Taxes"))
    # asyncio.run(test())
