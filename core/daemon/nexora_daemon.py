import time
from datetime import datetime, timezone
from api.contracts import CanonicalAPIRequest
from core.kernel.kernel_interface import KernelInterface
from core.memory_hub import MemoryHub
from core.planning.planning_engine import PlanningEngine


class NexoraDaemon:
    def __init__(
        self,
        kernel_interface=None,
        planning_engine=None,
    ):
        self.running = True
        self.tasks = []
        self.memory = MemoryHub()


        if (
            kernel_interface is None
            or planning_engine is None
        ):
            from core.kernel.bootstrap.bootstrap import boot

            kernel = boot()

            if kernel_interface is None:
                kernel_interface = kernel.container.get(
                    "kernel_interface"
                )

            if planning_engine is None:
                planning_engine = kernel.container.get(
                    "planning_engine"
                )

        if kernel_interface is None:
            raise RuntimeError(
                "Canonical kernel_interface is unavailable."
            )

        if not callable(
            getattr(kernel_interface, "execute", None)
        ):
            raise TypeError(
                "kernel_interface must expose callable execute()."
            )

        if planning_engine is None:
            raise RuntimeError(
                "Canonical planning_engine is unavailable."
            )

        if not callable(
            getattr(planning_engine, "prepare_plan", None)
        ):
            raise TypeError(
                "planning_engine must expose callable prepare_plan()."
            )

        self.kernel_interface = kernel_interface
        self.planning_engine = planning_engine

    def add_task(self, task_name, interval_seconds):
        self.tasks.append({
            "task_name": task_name,
            "interval": interval_seconds,
            "last_run": None
        })

    def execute_task(self, task):
        print(f"[Daemon] Running task: {task['task_name']} at {datetime.now()}")

        goal = self.memory.get_personal(
            "professional",
            "goal"
        )

        preferences = self.memory.get_personal(
            "preferences",
            "likes"
        )

        wife = self.memory.get_personal(
            "personal",
            "wife"
        )

        if task["task_name"] == "Check personal goals":
            goals = [goal] if goal else []

            if goals:
                print("\n🎯 Current Goals:")
                for goal in goals:
                    print(f"- {goal}")

                    print("\n🧠 Generating execution plan...")
                    plan, plan_cost = (
                        self.planning_engine.prepare_plan(
                            goal,
                            original_query=goal,
                        )
                    )

                    print(plan)

                    recent_history = self.memory.get_personal(
                        "_history",
                        "events"
                    ) or []

                    latest_goal_event = None

                    for event in reversed(recent_history):
                        if goal in event.get("action", ""):
                            latest_goal_event = event
                            break

                    if latest_goal_event:
                        event_timestamp = latest_goal_event.get("timestamp")

                        try:
                            event_time_struct = time.strptime(
                                event_timestamp,
                                "%Y-%m-%dT%H:%M:%S"
                            )

                            event_epoch = time.mktime(
                                event_time_struct
                            )

                            current_epoch = time.time()

                            cooldown_seconds = 300

                            if current_epoch - event_epoch < cooldown_seconds:
                                print(
                                    "⏳ Goal executed recently. Waiting for cooldown..."
                                )
                                continue

                        except Exception as e:
                            print(
                                f"Cooldown parsing error: {e}"
                            )

                    already_executed = any(
                        goal in str(event)
                        for event in recent_history[-5:]
                    )

                    if already_executed:
                        print("⏳ Goal recently executed. Skipping duplicate run.")
                        continue

                    print(
                        f"\n🧠 Executing canonical plan "
                        f"{plan.plan_id} ({len(plan.steps)} steps)..."
                    )

                    step_results = {}

                    for step in plan.steps:
                        print(
                            f"\n[Daemon] Executing plan step "
                            f"{step.step_id}: {step.task}"
                        )

                        dependency_context = {}

                        for dependency_id in step.dependencies:
                            if dependency_id in step_results:
                                dependency_context[dependency_id] = (
                                    step_results[dependency_id]
                                )

                        query_parts = [
                            f"Original goal: {goal}",
                            f"Plan step: {step.task}",
                        ]

                        if dependency_context:
                            query_parts.append(
                                "Results from completed dependencies:\n"
                                + "\n".join(
                                    f"{dependency_id}: {result}"
                                    for dependency_id, result
                                    in dependency_context.items()
                                )
                            )

                        step_query = "\n\n".join(query_parts)

                        request = CanonicalAPIRequest(
                            query_string=step_query,
                            session_id="autonomous-daemon",
                            client_metadata={
                                "source": "NexoraDaemon",
                                "autonomous": True,
                                "goal": goal,
                                "original_query": step.original_query,
                                "plan_id": plan.plan_id,
                                "step_id": step.step_id,
                                "step_task": step.task,
                                "capability": step.capability,
                                "dependencies": list(step.dependencies),
                                "task_name": task["task_name"],
                            },
                            request_timestamp=datetime.now(
                                timezone.utc
                            ),
                        )

                        response = self.kernel_interface.execute(
                            request
                        )

                        result = response.result_payload

                        step_results[step.step_id] = result

                        print(
                            f"[Daemon] Step {step.step_id} completed."
                        )
                        print(result)

                        self.memory.store_history(
                            f"Executed autonomous plan step "
                            f"{step.step_id}: {step.task} "
                            f"for goal: {goal}"
                        )

                    print(
                        f"\n[Daemon] Canonical plan "
                        f"{plan.plan_id} completed."
                    )

                    self.memory.store_history(
                        f"Executed autonomous canonical plan "
                        f"{plan.plan_id} for goal: {goal}"
                    )
            else:
                print("No goals stored.")

        elif task["task_name"] == "Review preferences":
            preferences = [preferences] if preferences else []

            if preferences:
                print("\n⚙️ Preferences:")
                for pref in preferences:
                    print(f"- {pref}")
            else:
                print("No preferences stored.")

        elif task["task_name"] == "Review relationships":
            relationships = [wife] if wife else []

            if relationships:
                print("\n❤️ Relationships:")
                for relation in relationships:
                    print(f"- {relation}")
            else:
                print("No relationships stored.")

    def run(self):
        print("⚡ Nexora Daemon Started")

        while self.running:
            current_time = time.time()

            for task in self.tasks:
                if (
                    task["last_run"] is None
                    or current_time - task["last_run"] >= task["interval"]
                ):
                    self.execute_task(task)
                    task["last_run"] = current_time

            time.sleep(5)
