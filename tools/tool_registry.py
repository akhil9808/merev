"""
Nexora AI OS — ToolRegistry (L4)
Single gateway for all tool execution.

Changes in this version:
  - Unknown tool creation now goes through SafeToolPipeline.run()
    instead of ToolCreator.create() directly.
  - SafeToolPipeline enforces: generate → validate → sandbox → stage → promote.
  - Production tools are loaded from disk after promotion.
  - Staging tools are NEVER loaded for execution — only post-promote.
  - ToolCreator is removed as a direct dependency.
"""
import traceback
import time
from core.runtime_profiler import profiler
from core.tool_factory import ToolFactory
from core.safe_tool_pipeline import SafeToolPipeline
from core.tool_index import ToolIndex

BUILTIN_TOOLS = {
    "calculator",
    "weather",
    "file_intelligence",
    "aifiles_bridge",
    "aifiles_file_write",
    "aifiles_file_read",
    "aifiles_organize",
    "storage_governance",
    "storage_auditor",
    "browser_agent",
    "desktop_control",
    "research",
    "job_agent",
    "task_manager",
}


class ToolRegistry:

    def __init__(self):
        self.factory  = ToolFactory()
        self.pipeline = SafeToolPipeline()
        self.index    = ToolIndex()

    def _get_mcp_bridge(self):
        try:
            from core.mcp.mcp_bridge_manager import MCPBridgeManager
            return MCPBridgeManager.get_instance()
        except Exception:
            return None


    def create_tool(
        self,
        tool_name: str,
        description: str = "",
    ) -> dict:
        """
        Governed tool creation boundary.

        Creates or stages a tool through the canonical
        SafeToolPipeline. The generated tool is not executed
        by this method.
        """

        if not tool_name or not tool_name.strip():
            return {
                "status": "error",
                "data": "Tool name cannot be empty",
                "mutation_performed": False,
            }

        name = tool_name.strip()

        if not description or not description.strip():
            description = (
                f"A tool that handles: "
                f"{name.replace('_', ' ')}"
            )

        try:
            success, result = self.pipeline.run(
                name,
                description.strip(),
            )

        except Exception as exc:
            return {
                "status": "error",
                "data": (
                    f"Governed tool creation failed: {exc}"
                ),
                "mutation_performed": False,
            }

        result_text = str(result)

        if not success:
            return {
                "status": "error",
                "data": result_text,
                "mutation_performed": False,
            }

        if result_text.startswith(
            "Tool staged only:"
        ):
            return {
                "status": "staged",
                "data": result_text,
                "mutation_performed": False,
                "promotion": (
                    "awaiting_manual_approval"
                ),
            }

        return {
            "status": "success",
            "data": result_text,
            "mutation_performed": True,
            "promotion": "production",
        }

    # ------------------------------------------------------------------
    # EXECUTE — universal dispatcher
    # ------------------------------------------------------------------

    def get_required_capability(self, tool_name: str) -> str | None:
        """
        Return the capability declared by the concrete tool provider.

        ToolRegistry exposes provider metadata only. It does not authorize
        callers and does not translate tool names into permission fields.
        """
        if not tool_name or not tool_name.strip():
            return None

        raw_name = tool_name.strip().lower().replace(" ", "_")

        # MCP tools are namespaced and mapped via trusted local config
        if raw_name.startswith("mcp__"):
            bridge = self._get_mcp_bridge()
            return bridge.get_required_capability(raw_name) if bridge else None

        # Exact built-in provider names always take precedence over
        # persisted similarity aliases.
        if raw_name in BUILTIN_TOOLS:
            canonical = raw_name
        else:
            canonical = self.index.resolve(raw_name)

        module = self.factory.load_tool(canonical)
        if module is None:
            return None

        capability = getattr(module, "required_capability", None)
        if capability is None:
            return None

        capability = str(capability).strip().lower()
        return capability or None

    def execute(self, tool_name: str, input_data: str, description: str = "") -> dict:
        if not tool_name or not tool_name.strip():
            return {"status": "error", "data": "Tool name cannot be empty"}

        raw_name = tool_name.strip().lower().replace(" ", "_")

        # MCP tool execution dispatch
        if raw_name.startswith("mcp__"):
            bridge = self._get_mcp_bridge()
            if not bridge or not bridge.has_mcp_tool(raw_name):
                return {
                    "status": "error",
                    "data": f"MCP Tool '{raw_name}' is not registered or its server is disabled",
                }
            adapter = bridge.get_adapter(raw_name)
            if not adapter:
                return {
                    "status": "error",
                    "data": f"Could not acquire adapter for MCP Tool '{raw_name}'",
                }
            result = adapter.run(input_data)
            if isinstance(result, dict):
                return result
            return {"status": "success", "data": str(result)}

        # Exact built-in provider names always take precedence over
        # persisted similarity aliases.
        if raw_name in BUILTIN_TOOLS:
            canonical = raw_name
        else:
            canonical = self.index.resolve(raw_name)

        try:
            module = self._get_module(canonical, description)
            if module is None:
                self.index.record_failure(canonical)
                return {
                    "status": "error",
                    "data": f"Tool '{canonical}' could not be loaded or created",
                }

            print(f"\n[DEBUG] Running tool: {canonical}")
            print(f"[DEBUG] Input: {input_data}")
            print(f"[DEBUG] Module: {module}")

            start_time = time.time()

            if self.factory.is_generated_tool(canonical):
                result = self._execute_isolated(canonical, str(input_data))
            else:
                result = module.run(str(input_data))

            duration = time.time() - start_time

            profiler.record_tool_execution(
                tool_name=canonical,
                duration=duration,
                success=not str(result).startswith("[ERROR]"),
                caller_component="tool_registry",
                error_message="" if not str(result).startswith("[ERROR]") else str(result)
            )

            print(f"[DEBUG] Raw Result: {result}")
            print(f"[DEBUG] Result Type: {type(result)}\n")

            # Tool already returned structured response
            if isinstance(result, dict):

                if result.get("status") == "error":
                    self.index.record_failure(canonical)

                else:
                    try:
                        self.index.record_success(canonical)
                    except Exception:
                        pass

                return result

            # String response
            if isinstance(result, str):

                if result.startswith("[ERROR]"):
                    self.index.record_failure(canonical)
                    return {"status": "error", "data": result}

                try:
                    self.index.record_success(canonical)
                except Exception:
                    pass

                return {"status": "success", "data": result}

            # Fallback
            return {
                "status": "success",
                "data": str(result)
            }

        except Exception as e:
            print("\n===== TOOL ERROR TRACE =====")
            traceback.print_exc()
            print("===== END TRACE =====\n")

            return {
                "status": "error",
                "data": f"[ERROR] {str(e)}"
            }

    # ------------------------------------------------------------------
    # GET MODULE
    # Load → built-in recreate → SafeToolPipeline generation.
    # ------------------------------------------------------------------

    def _get_module(self, tool_name: str, description: str = ""):

        # 1. Load from production disk (fastest path)
        module = self.factory.load_tool(tool_name)
        if module:
            if not self.index.get_metadata(tool_name):
                self.index.register(tool_name, description or tool_name)
            return module

        # 2. Built-in missing from production → recreate from template
        if tool_name in BUILTIN_TOOLS:
            print(f"[ToolRegistry] Recreating built-in: {tool_name}")
            ok = self.factory.create_tool(tool_name)
            if ok:
                self.index.register(tool_name, f"Built-in: {tool_name}")
                return self.factory.load_tool(tool_name)
            return None

        # 3. Unknown tool → go through full SafeToolPipeline
        #    This replaces the old direct ToolCreator.create() call.
        #    Pipeline: generate → validate → sandbox → stage → promote → production
        if not description:
            description = f"A tool that handles: {tool_name.replace('_', ' ')}"

        print(f"[ToolRegistry] Requesting pipeline creation: '{tool_name}'")
        success, result = self.pipeline.run(tool_name, description)

        if not success:
            print(f"[ToolRegistry] Pipeline rejected '{tool_name}': {result}")
            return None

        # After successful promotion, tool is in production — load it
        self.index.register(tool_name, description)
        return self.factory.load_tool(tool_name)

    # ------------------------------------------------------------------
    # ROLLBACK — restore previous production version
    # ------------------------------------------------------------------

    def rollback_tool(self, tool_name: str) -> dict:
        """
        Restore previous production version of a tool, or remove if unbacked.
        Called when an upgraded tool breaks in production.
        """
        success, msg = self.pipeline.rollback(tool_name)
        self.factory._invalidate_cache(tool_name)
        if not success:
            self.index.unregister(tool_name)
            return {"status": "error", "data": msg}
        reloaded = self.factory.load_tool(tool_name)
        if reloaded:
            self.index.register(tool_name, f"Restored tool: {tool_name}")
        else:
            self.index.unregister(tool_name)
        print(f"[ToolRegistry] Rolled back '{tool_name}'")
        return {"status": "success", "data": msg}

    def _execute_isolated(self, tool_name: str, input_data: str) -> str:
        """
        Execute generated tool inside IsolatedToolSandbox.
        Keeps arbitrary generated code out of the privileged Nexora process.
        """
        import sys
        import os
        from core.self_improvement.isolated_tool_sandbox import IsolatedToolSandbox
        tool_path = self.factory.get_tool_path(tool_name)
        if not tool_path or not os.path.exists(tool_path):
            return f"[ERROR] Tool file not found for '{tool_name}'"

        with open(tool_path, "r", encoding="utf-8") as f:
            tool_code = f.read()

        runner_script = f'''import sys
import {tool_name}

with open("input.txt", "r", encoding="utf-8") as f:
    input_data = f.read()

try:
    res = {tool_name}.run(input_data)
    sys.stdout.write(str(res))
except Exception as e:
    sys.stderr.write(f"[ERROR] {{e}}")
    sys.exit(1)
'''
        files = {
            f"{tool_name}.py": tool_code,
            "input.txt": input_data,
            "runner.py": runner_script,
        }
        sandbox = IsolatedToolSandbox(timeout_seconds=5.0)
        res = sandbox.execute_in_sandbox(
            files=files,
            entry_command=[sys.executable, "runner.py"],
        )
        if res.success:
            return res.stdout.strip()
        else:
            err = res.stderr.strip() or f"Execution failed with exit code {res.exit_code}"
            return err if err.startswith("[ERROR]") else f"[ERROR] {err}"

    # ------------------------------------------------------------------
    # LIST
    # ------------------------------------------------------------------

    def list_tools(self, include_test_artifacts: bool = False) -> list:
        disk_tools  = self.factory.list_tools()
        index_tools = self.index.list_tools()
        mcp_tools = []
        bridge = self._get_mcp_bridge()
        if bridge:
            try:
                mcp_tools = bridge.list_mcp_tools()
            except Exception:
                mcp_tools = []
        combined = sorted(set(disk_tools) | set(index_tools) | set(mcp_tools))
        if include_test_artifacts:
            return combined
        return [
            name for name in combined
            if not name.startswith(("test_", "nonexistent_"))
        ]

    def list_staging(self) -> list:
        """Tools awaiting promotion — for audit/inspection only."""
        return self.factory.list_staging()

    def list_backups(self) -> list:
        """Tools with rollback snapshots available."""
        return self.factory.list_backups()

    def has_tool(self, tool_name: str) -> bool:
        raw_name = tool_name.lower().replace(" ", "_")
        if raw_name.startswith("mcp__"):
            bridge = self._get_mcp_bridge()
            return bridge.has_mcp_tool(raw_name) if bridge else False
        canonical = self.index.resolve(raw_name)
        return self.factory.tool_exists(canonical)

    def tool_summary(self) -> str:
        return self.index.summary()