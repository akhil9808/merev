import ast
import os
from typing import Dict
from typing import List
from typing import Set


class ImportGraph:

    def __init__(
        self,
        root_path: str = "core",
    ):

        self.root_path = (
            os.path.abspath(
                root_path
            )
        )

        self.graph = {}

    # ---------------------------------------------------------
    # BUILD GRAPH
    # ---------------------------------------------------------

    def build(self):

        self.graph = {}

        for root, _, files in os.walk(
            self.root_path
        ):

            for file in files:

                if not file.endswith(".py"):
                    continue

                file_path = os.path.join(
                    root,
                    file
                )

                module_name = (
                    self._module_name(
                        file_path
                    )
                )

                imports = (
                    self._extract_imports(
                        file_path
                    )
                )

                self.graph[
                    module_name
                ] = imports

        return self.graph

    # ---------------------------------------------------------
    # MODULE NAME
    # ---------------------------------------------------------

    def _module_name(
        self,
        file_path: str,
    ):

        relative = os.path.relpath(
            file_path,
            self.root_path
        )

        relative = relative.replace(
            "\\",
            "."
        )

        relative = relative.replace(
            "/",
            "."
        )

        if relative.endswith(".py"):

            relative = relative[:-3]

        return relative

    # ---------------------------------------------------------
    # EXTRACT IMPORTS
    # ---------------------------------------------------------

    def _extract_imports(
        self,
        file_path: str,
    ) -> List[str]:

        imports = set()

        try:

            with open(
                file_path,
                "r",
                encoding="utf-8"
            ) as f:

                source = f.read()

            tree = ast.parse(source)

            for node in tree.body:

                # ---------------------------------------------
                # import x
                # ---------------------------------------------

                if isinstance(
                    node,
                    ast.Import
                ):

                    for alias in node.names:

                        imports.add(
                            alias.name
                        )

                # ---------------------------------------------
                # from x import y
                # ---------------------------------------------

                elif isinstance(
                    node,
                    ast.ImportFrom
                ):

                    if node.module:

                        imports.add(
                            node.module
                        )

        except Exception as e:

            print(
                "[ImportGraph] "
                f"Failed parsing "
                f"{file_path}: {e}"
            )

        return sorted(imports)

    # ---------------------------------------------------------
    # GET IMPORTS
    # ---------------------------------------------------------

    def get_imports(
        self,
        module_name: str,
    ):

        return self.graph.get(
            module_name,
            []
        )

    # ---------------------------------------------------------
    # MODULES
    # ---------------------------------------------------------

    def modules(self):

        return sorted(
            self.graph.keys()
        )

    # ---------------------------------------------------------
    # DEPENDENCIES
    # ---------------------------------------------------------

    def dependencies(self):

        deps = []

        for source, targets in (
            self.graph.items()
        ):

            for target in targets:

                deps.append({
                    "source": source,
                    "target": target,
                })

        return deps

    # ---------------------------------------------------------
    # SUMMARY
    # ---------------------------------------------------------

    def summary(self):

        edge_count = sum(
            len(v)
            for v in self.graph.values()
        )

        return {
            "modules": len(
                self.graph
            ),
            "dependencies": edge_count,
        }

    # ---------------------------------------------------------
    # FIND ROOT MODULES
    # ---------------------------------------------------------

    def root_modules(self):

        all_targets = set()

        for targets in (
            self.graph.values()
        ):

            all_targets.update(
                targets
            )

        roots = []

        for module in self.graph:

            if module not in all_targets:

                roots.append(module)

        return sorted(roots)

    # ---------------------------------------------------------
    # FIND LEAF MODULES
    # ---------------------------------------------------------

    def leaf_modules(self):

        leaves = []

        for module, imports in (
            self.graph.items()
        ):

            if not imports:

                leaves.append(module)

        return sorted(leaves)