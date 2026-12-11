import os


class CodeAnalyzer:

    def scan_project(self, project_dir):

        ignore_folders = [
            "venv",
            "__pycache__",
            ".git",
            "site-packages"
        ]

        files = []

        for root, dirs, filenames in os.walk(project_dir):

            # 🔥 REMOVE BAD FOLDERS
            dirs[:] = [d for d in dirs if d not in ignore_folders]

            for f in filenames:
                if f.endswith(".py"):
                    full_path = os.path.join(root, f)
                    files.append(full_path)

        return files

    def read_files(self, files):

        data = []
        file_names = []

        for f in files:
            try:
                with open(f, "r", encoding="utf-8", errors="ignore") as file:
                    content = file.read()

                    data.append(content)
                    file_names.append(f)

            except:
                continue

        return data, file_names

    def analyze_codebase(self, code_data, file_names):

        summary = f"""
Project Files:
{file_names}

Code Size:
{len(code_data)} files

Analyze for:
- issues
- improvements
- missing features
"""

        return summary