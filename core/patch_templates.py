import re

from typing import Optional

TEMPLATES = {}


def register(name: str):
    def decorator(fn):
        TEMPLATES[name] = fn
        return fn
    return decorator


# ======================
# LOGGING TEMPLATE
# ======================
@register("logging")
def logging_template() -> str:
    return """# PATCH START - logging
if "logger" in globals():
    globals()["logger"].info("Execution started")
# PATCH END - logging"""


# ======================
# ERROR HANDLING TEMPLATE
# ======================
@register("error_handling")
def error_handling_template() -> str:
    return """# PATCH START - error_handling
try:
    result = agent_loop.run(step, tool_registry, query_optimizer)
except Exception as _patch_err:
    print(f"[ERROR] Step failed: {_patch_err}")
    result = f"Error: {str(_patch_err)}"
# PATCH END - error_handling"""


# ======================
# VALIDATION TEMPLATE (FIXED)
# ======================
@register("validation")
def validation_template() -> str:
    return """# PATCH START - validation
if not os.path.exists(path):
    print("[VALIDATION] Invalid value")
# PATCH END - validation"""


# ======================
# RETRY TEMPLATE
# ======================
@register("retry")
def retry_template() -> str:
    return """# PATCH START - retry
_retries = 3
_result = None
for _attempt in range(_retries):
    try:
        _result = some_function()
        break
    except Exception as _retry_err:
        print(f"[RETRY] Attempt {_attempt + 1} failed: {_retry_err}")
# PATCH END - retry"""


# ======================
# TEMPLATE RESOLVER
# ======================
INTENT_TO_TEMPLATE = {
    "logging": "logging",
    "log": "logging",
    "logger": "logging",
    "error": "error_handling",
    "exception": "error_handling",
    "fail": "error_handling",
    "crash": "error_handling",
    "safe": "error_handling",
    "wrap": "error_handling",
    "validate": "validation",
    "validation": "validation",
    "check": "validation",
    "path": "validation",
    "retry": "retry",
    "retries": "retry",
}


def resolve_template(feature_name: str) -> Optional[str]:
    feature_lower = feature_name.lower()
    for keyword, template_name in INTENT_TO_TEMPLATE.items():
        if re.search(
            r"\b" + re.escape(keyword) + r"\b",
            feature_lower,
        ):
            template_fn = TEMPLATES.get(template_name)
            if template_fn:
                return template_fn()
    return None


def list_templates() -> list:
    return list(TEMPLATES.keys())