from core.llm_wrapper import safe_llm_call


class GoalPlanner:

    def generate_plan(self, goal):
        prompt = f"""
You are Nexora's architecture planner.

Current Nexora architecture already has:

COMPLETED:
- MemoryHub (unified memory)
- Personal memory
- Knowledge memory
- Episodic memory
- Autonomous daemon
- Browser automation
- Local Ollama reasoning
- Learning engine
- Tool creation system
- Safe tool pipeline
- Self-improvement system

Current goal:
{goal}

Your job:
ONLY identify the NEXT missing architecture layer.

Allowed future layers:
- desktop control
- voice layer
- mobile companion
- better context memory
- multi-agent orchestration
- local file automation
- autonomous coding
- proactive scheduling

STRICT RULES:
DO NOT suggest:
- hiring teams
- partnerships
- monetization
- business strategy
- market research
- generic security recommendations
- broad infrastructure advice

Return EXACTLY this format:

NEXT PRIORITY:
<one missing layer>

WHY:
<why this is next>

IMPLEMENTATION:
<3 highly specific implementation steps based on current architecture>
"""

        return safe_llm_call(prompt)