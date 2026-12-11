from __future__ import annotations

import ast
import builtins
from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class SemanticCompatibilityResult:
    """Result produced by semantic compatibility validation."""

    compatible: bool
    reason: str
    target_names: tuple[str, ...]
    patch_definitions: tuple[str, ...]
    patch_imports: tuple[str, ...]
    referenced_names: tuple[str, ...]
    unresolved_names: tuple[str, ...]


class SemanticCompatibilityValidator:
    """Static semantic compatibility validator for candidate patches."""

    def validate(
        self,
        target_source: str,
        patch_code: str,
    ) -> SemanticCompatibilityResult:
        """Validate candidate patch references against target scope."""

        if not isinstance(target_source, str):
            return self._failure(
                "target_source must be a string"
            )

        if not isinstance(patch_code, str):
            return self._failure(
                "patch_code must be a string"
            )

        try:
            target_tree = ast.parse(
                target_source,
                filename="<target>",
            )
        except SyntaxError as exc:
            return self._failure(
                f"target source is syntactically invalid: {exc}"
            )

        try:
            patch_tree = ast.parse(
                patch_code,
                filename="<candidate-patch>",
            )
        except SyntaxError as exc:
            return self._failure(
                f"candidate patch is syntactically invalid: {exc}"
            )

        # ------------------------------------------------------------------
        # Target symbols
        # ------------------------------------------------------------------

        target_names = self._collect_target_names(
            target_tree
        )

        target_names.update(
            self._collect_attribute_names(
                target_tree,
                load_only=False,
            )
        )

        target_imports = self._collect_import_roots(
            target_tree
        )

        # ------------------------------------------------------------------
        # Patch-local symbols
        # ------------------------------------------------------------------

        patch_definitions = self._collect_patch_definitions(
            patch_tree
        )

        patch_imports = self._collect_patch_imports(
            patch_tree
        )

        # ------------------------------------------------------------------
        # References
        # ------------------------------------------------------------------

        referenced_names = self._collect_load_names(
            patch_tree
        )

        referenced_names.update(
            self._collect_attribute_names(
                patch_tree,
                load_only=True,
            )
        )

        builtin_names = set(
            dir(builtins)
        )

        allowed_names = (
            target_names
            | patch_definitions
            | patch_imports
            | builtin_names
        )

        # Imported modules are allowed to expose arbitrary static
        # attribute chains because Python module members cannot be
        # reliably resolved without importing/executing them.
        #
        # This allows:
        #
        #     import os
        #     os.path.join(...)
        #
        # while still rejecting:
        #
        #     self.does_not_exist
        #
        # because "self" is not an import root.
        import_roots = (
            target_imports
            | patch_imports
        )

        unresolved_names: set[str] = set()

        for reference in referenced_names:

            if reference in allowed_names:
                continue

            root = reference.split(
                ".",
                1,
            )[0]

            if (
                "." in reference
                and root in import_roots
            ):
                continue

            unresolved_names.add(
                reference
            )

        if unresolved_names:

            unresolved = tuple(
                sorted(unresolved_names)
            )

            return SemanticCompatibilityResult(
                compatible=False,
                reason=(
                    "candidate patch contains unresolved "
                    f"names: {', '.join(unresolved)}"
                ),
                target_names=tuple(
                    sorted(target_names)
                ),
                patch_definitions=tuple(
                    sorted(patch_definitions)
                ),
                patch_imports=tuple(
                    sorted(patch_imports)
                ),
                referenced_names=tuple(
                    sorted(referenced_names)
                ),
                unresolved_names=unresolved,
            )

        return SemanticCompatibilityResult(
            compatible=True,
            reason=(
                "candidate patch is semantically compatible"
            ),
            target_names=tuple(
                sorted(target_names)
            ),
            patch_definitions=tuple(
                sorted(patch_definitions)
            ),
            patch_imports=tuple(
                sorted(patch_imports)
            ),
            referenced_names=tuple(
                sorted(referenced_names)
            ),
            unresolved_names=(),
        )

    # ======================================================================
    # TARGET NAMES
    # ======================================================================

    @staticmethod
    def _collect_target_names(
        tree: ast.AST,
    ) -> set[str]:
        """Collect names defined/imported by the target."""

        names: set[str] = set()

        for node in getattr(
            tree,
            "body",
            [],
        ):

            if isinstance(
                node,
                (
                    ast.FunctionDef,
                    ast.AsyncFunctionDef,
                    ast.ClassDef,
                ),
            ):
                names.add(node.name)

            elif isinstance(
                node,
                ast.Import,
            ):
                for alias in node.names:
                    names.add(
                        alias.asname
                        or alias.name.split(".")[0]
                    )

            elif isinstance(
                node,
                ast.ImportFrom,
            ):
                for alias in node.names:

                    if alias.name == "*":
                        continue

                    names.add(
                        alias.asname
                        or alias.name
                    )

            elif isinstance(
                node,
                (
                    ast.Assign,
                    ast.AnnAssign,
                    ast.AugAssign,
                ),
            ):
                names.update(
                    SemanticCompatibilityValidator
                    ._assignment_names(node)
                )

        return names

    # ======================================================================
    # IMPORT ROOTS
    # ======================================================================

    @staticmethod
    def _collect_import_roots(
        tree: ast.AST,
    ) -> set[str]:
        """Collect root names introduced by imports."""

        names: set[str] = set()

        for node in ast.walk(tree):

            if isinstance(
                node,
                ast.Import,
            ):
                for alias in node.names:
                    names.add(
                        alias.asname
                        or alias.name.split(".")[0]
                    )

            elif isinstance(
                node,
                ast.ImportFrom,
            ):
                for alias in node.names:

                    if alias.name == "*":
                        continue

                    names.add(
                        alias.asname
                        or alias.name
                    )

        return names

    # ======================================================================
    # PATCH DEFINITIONS
    # ======================================================================

    @staticmethod
    def _collect_patch_definitions(
        tree: ast.AST,
    ) -> set[str]:
        """Collect names introduced by the candidate patch."""

        names: set[str] = set()

        for node in ast.walk(tree):

            if isinstance(
                node,
                (
                    ast.FunctionDef,
                    ast.AsyncFunctionDef,
                    ast.ClassDef,
                ),
            ):

                names.add(node.name)

                args = node.args

                for arg in (
                    list(args.posonlyargs)
                    + list(args.args)
                    + list(args.kwonlyargs)
                ):
                    names.add(arg.arg)

                if args.vararg is not None:
                    names.add(
                        args.vararg.arg
                    )

                if args.kwarg is not None:
                    names.add(
                        args.kwarg.arg
                    )

            elif isinstance(
                node,
                ast.alias,
            ):
                continue

            elif isinstance(
                node,
                (
                    ast.Assign,
                    ast.AnnAssign,
                    ast.AugAssign,
                    ast.NamedExpr,
                ),
            ):
                names.update(
                    SemanticCompatibilityValidator
                    ._assignment_names(node)
                )

            elif isinstance(
                node,
                ast.For,
            ):
                names.update(
                    SemanticCompatibilityValidator
                    ._target_names(node.target)
                )

            elif isinstance(
                node,
                ast.comprehension,
            ):
                names.update(
                    SemanticCompatibilityValidator
                    ._target_names(node.target)
                )

            elif isinstance(
                node,
                ast.ExceptHandler,
            ):
                if node.name:
                    names.add(node.name)

            elif isinstance(
                node,
                ast.withitem,
            ):
                if node.optional_vars:
                    names.update(
                        SemanticCompatibilityValidator
                        ._target_names(
                            node.optional_vars
                        )
                    )

        return names

    # ======================================================================
    # PATCH IMPORTS
    # ======================================================================

    @staticmethod
    def _collect_patch_imports(
        tree: ast.AST,
    ) -> set[str]:
        """Collect names explicitly imported by the patch."""

        names: set[str] = set()

        for node in ast.walk(tree):

            if isinstance(
                node,
                ast.Import,
            ):
                for alias in node.names:
                    names.add(
                        alias.asname
                        or alias.name.split(".")[0]
                    )

            elif isinstance(
                node,
                ast.ImportFrom,
            ):
                for alias in node.names:

                    if alias.name == "*":
                        continue

                    names.add(
                        alias.asname
                        or alias.name
                    )

        return names

    # ======================================================================
    # LOAD NAMES
    # ======================================================================

    @staticmethod
    def _collect_load_names(
        tree: ast.AST,
    ) -> set[str]:
        """Collect ordinary names read by the patch."""

        names: set[str] = set()

        for node in ast.walk(tree):

            if isinstance(
                node,
                ast.Name,
            ) and isinstance(
                node.ctx,
                ast.Load,
            ):
                names.add(node.id)

        return names

    # ======================================================================
    # ATTRIBUTE CHAINS
    # ======================================================================

    @staticmethod
    def _collect_attribute_names(
        tree: ast.AST,
        load_only: bool = False,
    ) -> set[str]:
        """Collect dotted attribute chains."""

        names: set[str] = set()

        def build_chain(
            node: ast.AST,
        ) -> Optional[str]:

            if isinstance(
                node,
                ast.Name,
            ):
                return node.id

            if isinstance(
                node,
                ast.Attribute,
            ):
                parent = build_chain(
                    node.value
                )

                if parent is None:
                    return None

                return (
                    f"{parent}.{node.attr}"
                )

            return None

        for node in ast.walk(tree):

            if not isinstance(
                node,
                ast.Attribute,
            ):
                continue

            if (
                load_only
                and not isinstance(
                    node.ctx,
                    ast.Load,
                )
            ):
                continue

            chain = build_chain(node)

            if chain is None:
                continue

            parts = chain.split(".")

            if len(parts) < 2:
                continue

            for index in range(
                2,
                len(parts) + 1,
            ):
                names.add(
                    ".".join(
                        parts[:index]
                    )
                )

        return names

    # ======================================================================
    # ASSIGNMENTS
    # ======================================================================

    @staticmethod
    def _assignment_names(
        node: ast.AST,
    ) -> set[str]:
        """Collect names introduced by assignment."""

        names: set[str] = set()

        if isinstance(
            node,
            ast.Assign,
        ):
            for target in node.targets:
                names.update(
                    SemanticCompatibilityValidator
                    ._target_names(target)
                )

        elif isinstance(
            node,
            (
                ast.AnnAssign,
                ast.AugAssign,
            ),
        ):
            names.update(
                SemanticCompatibilityValidator
                ._target_names(node.target)
            )

        return names

    # ======================================================================
    # ASSIGNMENT TARGETS
    # ======================================================================

    @staticmethod
    def _target_names(
        node: ast.AST,
    ) -> set[str]:
        """Collect names bound by an assignment target."""

        names: set[str] = set()

        if isinstance(
            node,
            ast.Name,
        ):
            names.add(node.id)

        elif isinstance(
            node,
            (
                ast.Tuple,
                ast.List,
            ),
        ):
            for element in node.elts:
                names.update(
                    SemanticCompatibilityValidator
                    ._target_names(element)
                )

        elif isinstance(
            node,
            ast.Starred,
        ):
            names.update(
                SemanticCompatibilityValidator
                ._target_names(node.value)
            )

        return names

    # ======================================================================
    # FAILURE
    # ======================================================================

    @staticmethod
    def _failure(
        reason: str,
    ) -> SemanticCompatibilityResult:
        """Create a failed validation result."""

        return SemanticCompatibilityResult(
            compatible=False,
            reason=reason,
            target_names=(),
            patch_definitions=(),
            patch_imports=(),
            referenced_names=(),
            unresolved_names=(),
        )