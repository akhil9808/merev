import os
import re

# Canonical capability required by this provider.
required_capability = "file_read"




def run(input_data):
    try:
        command = str(input_data).strip()
        lower = command.lower()

        # ---------------------------------
        # SEARCH TEXT IN FILE
        # Supports:
        # search for X in file.py
        # search X in file.py
        # find X in file.py
        # lookup X in file.py
        # ---------------------------------
        if (
            lower.startswith("search ")
            or lower.startswith("find ")
            or lower.startswith("lookup ")
        ):

            match = re.search(
                r"(?:search(?:\s+for)?|find|lookup)\s+(.+?)\s+in\s+(.+)",
                command,
                re.IGNORECASE
            )

            if not match:
                return "[ERROR] Invalid syntax"

            needle = match.group(1).strip()
            filename = match.group(2).strip()

            if not os.path.exists(filename):
                return f"[ERROR] File not found: {filename}"

            matches = []

            with open(
                filename,
                "r",
                encoding="utf-8",
                errors="ignore"
            ) as f:

                for line_no, line in enumerate(f, start=1):

                    if needle.lower() in line.lower():

                        matches.append(
                            f"{line_no}: {line.rstrip()}"
                        )

            if not matches:
                return f"No matches found for '{needle}'"

            return "\n".join(matches[:50])

        # --------------------------
        # PWD
        # --------------------------

        if lower.startswith("pwd"):
            return os.getcwd()

        # --------------------------
        # READ FILE
        # --------------------------

        if (
            lower.startswith("read ")
            or lower.startswith("type ")
            or lower.startswith("cat ")
        ):

            filename = command.split(" ", 1)[1].strip()

            if not os.path.exists(filename):
                return f"[ERROR] File not found: {filename}"

            with open(
                filename,
                "r",
                encoding="utf-8",
                errors="ignore"
            ) as f:
                return f.read()

        # --------------------------
        # FIRST N LINES
        # --------------------------

        match = re.search(
            r"show first\s+(\d+)\s+lines\s+of\s+(.+)",
            command,
            re.IGNORECASE
        )

        if match:

            count = int(match.group(1))
            filename = match.group(2).strip()

            with open(
                filename,
                "r",
                encoding="utf-8",
                errors="ignore"
            ) as f:
                return "".join(f.readlines()[:count])

        # --------------------------
        # LAST N LINES
        # --------------------------

        match = re.search(
            r"show last\s+(\d+)\s+lines\s+of\s+(.+)",
            command,
            re.IGNORECASE
        )

        if match:

            count = int(match.group(1))
            filename = match.group(2).strip()

            with open(
                filename,
                "r",
                encoding="utf-8",
                errors="ignore"
            ) as f:
                return "".join(f.readlines()[-count:])

        # --------------------------
        # SHOW LINE RANGE
        # --------------------------

        match = re.search(
            r"show lines\s+(\d+)\s*-\s*(\d+)\s+of\s+(.+)",
            command,
            re.IGNORECASE
        )

        if match:

            start_line = int(match.group(1))
            end_line = int(match.group(2))
            filename = match.group(3).strip()

            with open(
                filename,
                "r",
                encoding="utf-8",
                errors="ignore"
            ) as f:
                lines = f.readlines()

            return "".join(
                lines[start_line - 1:end_line]
            )

        # --------------------------
        # COUNT LINES
        # --------------------------

        match = re.search(
            r"count lines in\s+(.+)",
            command,
            re.IGNORECASE
        )

        if match:

            filename = match.group(1).strip()

            with open(
                filename,
                "r",
                encoding="utf-8",
                errors="ignore"
            ) as f:
                return f"Lines: {len(f.readlines())}"

        
        return "[ERROR] Unsupported file command"

    except Exception as e:
        return f"[ERROR] {str(e)}"
