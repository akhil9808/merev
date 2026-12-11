import subprocess
import tempfile
import os


class ToolSandbox:

    def __init__(self):
        self.max_attempts = 3

    # ======================
    # RUN TOOL SAFELY
    # ======================
    def run_code(self, code: str):

        with tempfile.NamedTemporaryFile(delete=False, suffix=".py", mode="w", encoding="utf-8") as f:
            f.write(code)
            temp_path = f.name

        try:
            result = subprocess.run(
                ["python", temp_path],
                capture_output=True,
                text=True,
                timeout=10
            )

            return {
                "success": result.returncode == 0,
                "stdout": result.stdout,
                "stderr": result.stderr
            }

        except Exception as e:
            return {
                "success": False,
                "stdout": "",
                "stderr": str(e)
            }

        finally:
            try:
                os.remove(temp_path)
            except:
                pass

    # ======================
    # TEST + FIX LOOP
    # ======================
    def test_and_fix(self, code, fixer_llm):

        for attempt in range(self.max_attempts):

            result = self.run_code(code)

            if result["success"]:
                print(f"✅ Sandbox success (attempt {attempt+1})")
                return True, code, result

            print(f"❌ Sandbox failed (attempt {attempt+1})")
            print(result["stderr"])

            # 🔥 Ask LLM to fix
            fix_prompt = f"""
Fix this Python code.

Error:
{result['stderr']}

Code:
{code}

STRICT:
- Return only fixed code
- No explanation
"""

            response = fixer_llm(fix_prompt)

            code = response.strip()

        return False, code, result