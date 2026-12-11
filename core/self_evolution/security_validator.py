import os
import re


class SecurityValidator:
    """
    Detect dangerous patterns in generated code.
    """

    DANGEROUS_PATTERNS = [
        r"os\.system\(",
        r"subprocess\.Popen\(",
        r"subprocess\.call\(",
        r"eval\(",
        r"exec\(",
        r"shutil\.rmtree\(",
        r"rm -rf",
    ]

    def validate_file(self, file_path: str) -> dict:

        result = {
            "safe": True,
            "issues": [],
        }

        if not os.path.exists(file_path):
            result["safe"] = False
            result["issues"].append("File does not exist")
            return result

        with open(file_path, "r", encoding="utf-8") as f:
            content = f.read()

        for pattern in self.DANGEROUS_PATTERNS:
            if re.search(pattern, content):
                result["safe"] = False
                result["issues"].append(
                    f"Dangerous pattern detected: {pattern}"
                )

        return result