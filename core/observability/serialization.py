from dataclasses import asdict, is_dataclass


def safe_serialize(value):

    if value is None:
        return None

    if isinstance(
        value,
        (
            str,
            int,
            float,
            bool,
        )
    ):
        return value

    if isinstance(value, list):

        return [
            safe_serialize(v)
            for v in value
        ]

    if isinstance(value, dict):

        return {
            str(k): safe_serialize(v)
            for k, v in value.items()
        }

    if is_dataclass(value):

        return safe_serialize(
            asdict(value)
        )

    if hasattr(value, "to_dict"):

        try:

            return safe_serialize(
                value.to_dict()
            )

        except Exception:

            return str(value)

    return str(value)