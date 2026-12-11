import os

IGNORE_FOLDERS = ["venv", "__pycache__", ".git", "node_modules"]


class SystemAnalyzer:

    def scan(self, path):

        structure = {}

        for root, dirs, files in os.walk(path):

            # 🔥 ignore junk folders
            dirs[:] = [d for d in dirs if d not in IGNORE_FOLDERS]

            for file in files:
                if file.endswith(".py"):

                    full_path = os.path.join(root, file)

                    try:
                        with open(full_path, "r", encoding="utf-8") as f:
                            content = f.read()

                        structure[full_path] = content

                    except:
                        continue

        return structure

    def analyze(self, structure):

        components = []

        for path, content in structure.items():

            name = os.path.basename(path)

            if "agent" in name:
                components.append(f"{name} → Core execution engine")

            elif "memory" in name:
                components.append(f"{name} → Memory system")

            elif "tool" in name:
                components.append(f"{name} → Tool layer")

            elif "main" in name:
                components.append(f"{name} → Entry point")

            else:
                components.append(f"{name} → Support module")

        result = "\n".join(components)

        result += "\n\nFLOW:\nUser → AgentLoop → Tools/LLM → Memory → Output"

        return result