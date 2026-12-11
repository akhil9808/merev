"""
Canonical Nexora Configuration System.

IMP-014 defines this module as the centralized runtime configuration
gateway. The manager resolves configuration values using the canonical
precedence order:

    CLI/runtime overrides
        >
    environment variables
        >
    selected profile configuration
        >
    default configuration
        >
    built-in constants

The manager is read-only with respect to configuration profile files.
Reloading re-reads configuration sources but never writes configuration
changes back to disk.

Secret values are not loaded from configuration files. They may only
enter the effective configuration through environment variables or
explicit caller-provided overrides.
"""

from __future__ import annotations

import copy
import os
import threading
from pathlib import Path
from typing import Any, Dict, Mapping, Optional

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None


_MISSING = object()


class ConfigurationError(RuntimeError):
    """Raised when canonical configuration loading or validation fails."""


class ConfigurationSystem:
    """
    Canonical configuration manager defined by IMP-014.

    Public interface:

        load_configuration(profile, overrides) -> bool
        get_value(key)
        get_sub_config(subsystem)
        reload_configuration() -> bool

    Configuration precedence, highest to lowest:

        overrides
        environment variables
        profile configuration
        defaults configuration
        built-in constants
    """

    ENV_PREFIX = "NEXORA_"

    SECRET_TOKENS = (
        "api_key",
        "apikey",
        "password",
        "passwd",
        "secret",
        "token",
        "private_key",
        "signing_key",
    )

    def __init__(
        self,
        *,
        profiles_dir: Optional[Path | str] = None,
        built_in_constants: Optional[Mapping[str, Any]] = None,
        schema: Any = None,
        env_prefix: str = ENV_PREFIX,
    ) -> None:
        self._profiles_dir = (
            Path(profiles_dir)
            if profiles_dir is not None
            else Path(__file__).resolve().parent / "profiles"
        )

        self._built_in_constants: Dict[str, Any] = copy.deepcopy(
            dict(built_in_constants or {})
        )

        self._schema = schema
        self._env_prefix = env_prefix

        self._lock = threading.RLock()

        self._configuration: Dict[str, Any] = {}
        self._profile: Optional[str] = None
        self._overrides: Dict[str, Any] = {}

        self._loaded = False

    # =====================================================
    # PUBLIC INTERFACE
    # =====================================================

    def load_configuration(
        self,
        profile: str,
        overrides: Mapping[str, Any],
    ) -> bool:
        """
        Load and validate the canonical configuration.

        The operation builds a new configuration snapshot first. The
        active configuration is replaced only after all loading,
        precedence resolution, and validation steps succeed.
        """

        if not isinstance(profile, str) or not profile.strip():
            raise ConfigurationError(
                "profile must be a non-empty string"
            )

        if not isinstance(overrides, Mapping):
            raise ConfigurationError(
                "overrides must be a mapping"
            )

        normalized_profile = self._normalize_profile(profile)
        normalized_overrides = copy.deepcopy(dict(overrides))

        with self._lock:
            candidate = self._build_configuration(
                profile=normalized_profile,
                overrides=normalized_overrides,
            )

            validated = self._validate_configuration(candidate)

            self._configuration = validated
            self._profile = normalized_profile
            self._overrides = normalized_overrides
            self._loaded = True

        return True

    def get_value(self, key: str) -> Any:
        """
        Return one configuration value.

        Dotted keys are supported, for example:

            nexora.runtime.thread_pool_size
        """

        if not isinstance(key, str) or not key.strip():
            raise KeyError("Configuration key must be a non-empty string")

        with self._lock:
            self._require_loaded()

            value = self._get_dotted_value(
                self._configuration,
                key,
                default=_MISSING,
            )

            if value is _MISSING:
                raise KeyError(
                    f"Configuration key not found: {key}"
                )

            return copy.deepcopy(value)

    def get_sub_config(self, subsystem: str) -> Dict[str, Any]:
        """
        Return an isolated copy of a subsystem configuration.

        Both forms are accepted:

            runtime
            nexora.runtime
        """

        if not isinstance(subsystem, str) or not subsystem.strip():
            raise KeyError(
                "Subsystem must be a non-empty string"
            )

        normalized = subsystem.strip()

        if not normalized.startswith("nexora."):
            normalized = f"nexora.{normalized}"

        with self._lock:
            self._require_loaded()

            value = self._get_dotted_value(
                self._configuration,
                normalized,
                default=_MISSING,
            )

            if value is _MISSING:
                raise KeyError(
                    f"Configuration subsystem not found: {subsystem}"
                )

            if not isinstance(value, Mapping):
                raise ConfigurationError(
                    f"Configuration subsystem is not a mapping: "
                    f"{subsystem}"
                )

            return copy.deepcopy(dict(value))

    def reload_configuration(self) -> bool:
        """
        Reload the previously selected profile.

        The existing explicit overrides are retained.

        Configuration files are re-read from disk. No profile file is
        modified by this operation.
        """

        with self._lock:
            self._require_loaded()

            profile = self._profile
            overrides = copy.deepcopy(self._overrides)

        if profile is None:
            raise ConfigurationError(
                "No configuration profile has been loaded"
            )

        return self.load_configuration(
            profile=profile,
            overrides=overrides,
        )

    # =====================================================
    # CONFIGURATION BUILDING
    # =====================================================

    def _build_configuration(
        self,
        *,
        profile: str,
        overrides: Mapping[str, Any],
    ) -> Dict[str, Any]:
        """
        Build the effective configuration using canonical precedence.
        """

        built_ins = copy.deepcopy(
            self._built_in_constants
        )

        defaults = self._load_profile_file(
            "defaults",
            required=False,
        )

        profile_config = self._load_profile_file(
            profile,
            required=False,
        )

        environment = self._bind_env_vars(
            base_layers=(
                built_ins,
                defaults,
                profile_config,
                overrides,
            )
        )

        return self._resolve_precedence(
            built_ins=built_ins,
            defaults=defaults,
            profile_config=profile_config,
            environment=environment,
            overrides=overrides,
        )

    def _resolve_precedence(
        self,
        *,
        built_ins: Mapping[str, Any],
        defaults: Mapping[str, Any],
        profile_config: Mapping[str, Any],
        environment: Mapping[str, Any],
        overrides: Mapping[str, Any],
    ) -> Dict[str, Any]:
        """
        Resolve configuration precedence.

        Merge order is lowest precedence to highest precedence:

            built-ins
            defaults
            profile
            environment
            overrides
        """

        resolved: Dict[str, Any] = {}

        for layer in (
            built_ins,
            defaults,
            profile_config,
            environment,
            overrides,
        ):
            self._deep_merge(
                resolved,
                layer,
            )

        return resolved

    # =====================================================
    # PROFILE LOADING
    # =====================================================

    def _normalize_profile(self, profile: str) -> str:
        value = profile.strip().lower()

        aliases = {
            "development": "dev",
            "testing": "test",
            "production": "prod",
            "local": "local",
            "dev": "dev",
            "test": "test",
            "prod": "prod",
        }

        try:
            return aliases[value]
        except KeyError as exc:
            raise ConfigurationError(
                f"Unsupported configuration profile: {profile}"
            ) from exc

    def _load_profile_file(
        self,
        profile: str,
        *,
        required: bool,
    ) -> Dict[str, Any]:
        """
        Load one YAML configuration source.

        This method never writes to the source file.
        """

        path = self._profiles_dir / f"{profile}.yaml"

        if not path.exists():
            if required:
                raise ConfigurationError(
                    f"Configuration profile not found: {path}"
                )

            return {}

        if yaml is None:
            raise ConfigurationError(
                "PyYAML is required to load YAML configuration profiles"
            )

        try:
            with path.open(
                "r",
                encoding="utf-8-sig",
            ) as handle:
                loaded = yaml.safe_load(handle)
        except Exception as exc:
            raise ConfigurationError(
                f"Failed to load configuration profile: {path}"
            ) from exc

        if loaded is None:
            return {}

        if not isinstance(loaded, Mapping):
            raise ConfigurationError(
                f"Configuration profile must contain a mapping: {path}"
            )

        data = copy.deepcopy(dict(loaded))

        self._assert_no_file_secrets(
            data,
            source=str(path),
        )

        return data

    # =====================================================
    # ENVIRONMENT BINDING
    # =====================================================

    def _bind_env_vars(
        self,
        *,
        base_layers: tuple[Mapping[str, Any], ...],
    ) -> Dict[str, Any]:
        """
        Bind NEXORA_* environment variables.

        Environment names use double underscores as hierarchy
        separators.

        Example:

            NEXORA_NEXORA__RUNTIME__THREAD_POOL_SIZE=8

        maps to:

            nexora.runtime.thread_pool_size

        Type casting is inferred from the lower-precedence configuration
        value when available.
        """

        type_reference: Dict[str, Any] = {}

        for layer in base_layers:
            self._deep_merge(
                type_reference,
                layer,
            )

        environment: Dict[str, Any] = {}

        for env_name, raw_value in os.environ.items():
            if not env_name.startswith(self._env_prefix):
                continue

            suffix = env_name[
                len(self._env_prefix):
            ]

            if not suffix:
                continue

            parts = [
                part.strip().lower()
                for part in suffix.split("__")
                if part.strip()
            ]

            if not parts:
                continue

            dotted_key = ".".join(parts)

            reference = self._get_dotted_value(
                type_reference,
                dotted_key,
                default=_MISSING,
            )

            cast_value = self._cast_environment_value(
                raw_value,
                reference,
            )

            self._set_dotted_value(
                environment,
                dotted_key,
                cast_value,
            )

        return environment

    def _cast_environment_value(
        self,
        raw_value: str,
        reference: Any,
    ) -> Any:
        """
        Cast an environment value using the declared/lower-layer type.
        """

        if reference is _MISSING or reference is None:
            return raw_value

        if isinstance(reference, bool):
            normalized = raw_value.strip().lower()

            if normalized in {
                "1",
                "true",
                "yes",
                "on",
            }:
                return True

            if normalized in {
                "0",
                "false",
                "no",
                "off",
            }:
                return False

            raise ConfigurationError(
                f"Cannot cast environment value "
                f"{raw_value!r} to bool"
            )

        if isinstance(reference, int) and not isinstance(
            reference,
            bool,
        ):
            try:
                return int(raw_value)
            except ValueError as exc:
                raise ConfigurationError(
                    f"Cannot cast environment value "
                    f"{raw_value!r} to int"
                ) from exc

        if isinstance(reference, float):
            try:
                return float(raw_value)
            except ValueError as exc:
                raise ConfigurationError(
                    f"Cannot cast environment value "
                    f"{raw_value!r} to float"
                ) from exc

        if isinstance(reference, str):
            return raw_value

        return raw_value

    # =====================================================
    # VALIDATION
    # =====================================================

    def _validate_configuration(
        self,
        configuration: Mapping[str, Any],
    ) -> Dict[str, Any]:
        """
        Validate the effective configuration.

        The schema object is optional at the manager foundation stage.
        When supplied, common Pydantic validation interfaces are
        supported.
        """

        candidate = copy.deepcopy(
            dict(configuration)
        )

        if self._schema is None:
            return candidate

        schema = self._schema

        try:
            if hasattr(
                schema,
                "model_validate",
            ):
                validated = schema.model_validate(
                    candidate
                )

                if hasattr(
                    validated,
                    "model_dump",
                ):
                    return validated.model_dump()

                return copy.deepcopy(
                    dict(validated)
                )

            if hasattr(
                schema,
                "parse_obj",
            ):
                validated = schema.parse_obj(
                    candidate
                )

                if hasattr(
                    validated,
                    "dict",
                ):
                    return validated.dict()

                return copy.deepcopy(
                    dict(validated)
                )

            validated = schema(
                **candidate
            )

            if hasattr(
                validated,
                "model_dump",
            ):
                return validated.model_dump()

            if hasattr(
                validated,
                "dict",
            ):
                return validated.dict()

        except Exception as exc:
            raise ConfigurationError(
                "Configuration schema validation failed"
            ) from exc

        raise ConfigurationError(
            "Unsupported configuration schema interface"
        )

    # =====================================================
    # SECRET BOUNDARY
    # =====================================================

    def _assert_no_file_secrets(
        self,
        configuration: Mapping[str, Any],
        *,
        source: str,
        prefix: str = "",
    ) -> None:
        """
        Reject secret-like keys found in profile configuration files.

        IMP-014 requires secrets to come from environment variables,
        rather than raw-text configuration profiles.
        """

        for key, value in configuration.items():
            normalized_key = str(key).lower()

            dotted_key = (
                f"{prefix}.{normalized_key}"
                if prefix
                else normalized_key
            )

            normalized_key = normalized_key.replace("-", "_")
            key_parts = normalized_key.split("_")

            if (
                normalized_key in self.SECRET_TOKENS
                or any(
                    token == part
                    for part in key_parts
                    for token in self.SECRET_TOKENS
                    if "_" not in token
                )
            ):
                raise ConfigurationError(
                    "Secret-like configuration key "
                    f"{dotted_key!r} is not permitted "
                    f"in profile file {source}"
                )

            if isinstance(value, Mapping):
                self._assert_no_file_secrets(
                    value,
                    source=source,
                    prefix=dotted_key,
                )

    # =====================================================
    # DICTIONARY HELPERS
    # =====================================================

    @classmethod
    def _deep_merge(
        cls,
        target: Dict[str, Any],
        source: Mapping[str, Any],
    ) -> None:
        for key, value in source.items():
            if (
                key in target
                and isinstance(
                    target[key],
                    dict,
                )
                and isinstance(
                    value,
                    Mapping,
                )
            ):
                cls._deep_merge(
                    target[key],
                    value,
                )
            else:
                target[key] = copy.deepcopy(
                    value
                )

    @staticmethod
    def _get_dotted_value(
        mapping: Mapping[str, Any],
        key: str,
        *,
        default: Any,
    ) -> Any:
        current: Any = mapping

        for part in key.split("."):
            if not isinstance(
                current,
                Mapping,
            ):
                return default

            if part not in current:
                return default

            current = current[part]

        return current

    @staticmethod
    def _set_dotted_value(
        mapping: Dict[str, Any],
        key: str,
        value: Any,
    ) -> None:
        parts = key.split(".")
        current = mapping

        for part in parts[:-1]:
            child = current.get(part)

            if not isinstance(
                child,
                dict,
            ):
                child = {}
                current[part] = child

            current = child

        current[parts[-1]] = value

    def _require_loaded(self) -> None:
        if not self._loaded:
            raise ConfigurationError(
                "Configuration has not been loaded"
            )


__all__ = [
    "ConfigurationError",
    "ConfigurationSystem",
]