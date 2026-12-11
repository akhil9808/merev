from core.llm_wrapper import safe_llm_call


class QueryOptimizer:
    def optimize(self, user_input):
        prompt = f"""
Convert the following user request into a clean web search query.

Rules:
- Keep it short
- Use ONLY English
- No foreign words
- Add "news" or "latest updates" if needed
- Remove unnecessary words
- Focus on keywords

User Input:
{user_input}

Output only the search query.
"""

        try:
            optimized = safe_llm_call(
                prompt
            ).strip().lower()

            # 🔥 REMOVE DUPLICATES
            words = optimized.split()
            cleaned = []

            for w in words:
                if w not in cleaned:
                    cleaned.append(w)

            final_query = " ".join(cleaned)

            return final_query

        except Exception:
            return user_input  # fallback