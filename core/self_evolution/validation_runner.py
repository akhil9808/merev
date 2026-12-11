import importlib.util
import os
import traceback


class ValidationRunner:
    """
    Runs safety validation before any patch can be applied.
    """

    def validate_python_file(self, file_path: str) -> dict:

        result = {
            "success": False,
            "file": file_path,
            "errors": [],
        }

        try:
            with open(file_path, "r", encoding="utf-8") as f:
                source = f.read()

            compile(source, file_path, "exec")

            result["success"] = True

        except Exception:
            result["errors"].append(traceback.format_exc())

        return result

    def validate_import(self, file_path: str) -> dict:

        result = {
            "success": False,
            "file": file_path,
            "errors": [],
        }

        try:
            spec = importlib.util.spec_from_file_location(
                "temp_module",
                file_path,
            )

            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)

            result["success"] = True

        except Exception:
            result["errors"].append(traceback.format_exc())

        return result