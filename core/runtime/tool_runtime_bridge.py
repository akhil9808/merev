import traceback
from typing import Callable, Dict

from core.runtime.runtime_context import (
    RuntimeContext
)


class ToolRuntimeBridge:

    def __init__(self):

        self._tools: Dict[
            str,
            Callable
        ] = {}

    # ---------------------------------------------------------
    # REGISTER TOOL
    # ---------------------------------------------------------

    def register_tool(
        self,
        tool_name: str,
        callable_fn: Callable,
    ):

        self._tools[
            tool_name
        ] = callable_fn

        print(
            "[ToolRuntimeBridge] "
            f"Registered tool: "
            f"{tool_name}"
        )

    # ---------------------------------------------------------
    # EXECUTE TOOL
    # ---------------------------------------------------------

    def execute_tool(
        self,
        context: RuntimeContext,
        tool_name: str,
        *args,
        **kwargs,
    ):

        tool = self._tools.get(
            tool_name
        )

        if not tool:

            return {
                "success": False,
                "error": (
                    f"Unknown tool: "
                    f"{tool_name}"
                )
            }

        try:

            context.register_tool(
                tool_name
            )

            result = tool(
                context,
                *args,
                **kwargs,
            )

            return {
                "success": True,
                "tool": tool_name,
                "result": result,
            }

        except Exception as e:

            traceback.print_exc()

            return {
                "success": False,
                "error": str(e),
            }

    # ---------------------------------------------------------
    # LIST TOOLS
    # ---------------------------------------------------------

    def list_tools(self):

        return sorted(
            self._tools.keys()
        )

    # ---------------------------------------------------------
    # EXISTS
    # ---------------------------------------------------------

    def tool_exists(
        self,
        tool_name: str,
    ):

        return (
            tool_name
            in self._tools
        )

    # ---------------------------------------------------------
    # STATUS
    # ---------------------------------------------------------

    def status(self):

        return {
            "registered_tools": len(
                self._tools
            ),
            "tools": self.list_tools(),
        }