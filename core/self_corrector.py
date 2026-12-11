from core.llm_wrapper import safe_llm_call


class SelfCorrector:

    def validate(self, user_goal, step, result):

        prompt = f"""
User Goal:
{user_goal}

Step:
{step}

Result:
{result}

Check:
1. Is result relevant to USER GOAL?
2. Is it specific (not generic)?
3. Is it based on real data?

Reply ONLY:
VALID
or
INVALID
"""

        response = safe_llm_call(
            prompt
        ).strip().upper()

        return response == "VALID"

    def improve(self, user_goal, step, result):

        prompt = f"""
User Goal:
{user_goal}

Step:
{step}

Current Result:
{result}

Fix it:
- Make it more accurate
- Remove generic content
- Stay aligned with goal

Return improved result only.
"""

        improved = safe_llm_call(
            prompt
        ).strip()

        return improved