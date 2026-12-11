class RuntimeLimits:

    # ---------------------------------------------------------
    # DURATION LIMITS
    # ---------------------------------------------------------

    MAX_RUNTIME_DURATION_SECONDS: int = 3600

    DEFAULT_RUNTIME_TIMEOUT_SECONDS: int = 1800

    # ---------------------------------------------------------
    # HEARTBEAT LIMITS
    # ---------------------------------------------------------

    HEARTBEAT_TIMEOUT_SECONDS: int = 300

    HEARTBEAT_INTERVAL_SECONDS: int = 60

    # ---------------------------------------------------------
    # WORKSPACE LIMITS
    # ---------------------------------------------------------

    MAX_WORKSPACE_SIZE_BYTES: int = (
        512 * 1024 * 1024
    )

    MAX_WORKSPACE_FILES: int = 10000

    # ---------------------------------------------------------
    # RETRY LIMITS
    # ---------------------------------------------------------

    MAX_RETRIES: int = 3

    RETRY_DELAY_SECONDS: int = 10

    # ---------------------------------------------------------
    # CONCURRENCY LIMITS
    # ---------------------------------------------------------

    MAX_CONCURRENT_RUNTIMES: int = 5

    MAX_QUEUE_SIZE: int = 100

    # ---------------------------------------------------------
    # STALE DETECTION
    # ---------------------------------------------------------

    STALE_RUNTIME_MINUTES: int = 30

    STUCK_RUNTIME_MINUTES: int = 60

    # ---------------------------------------------------------
    # MONITOR LIMITS
    # ---------------------------------------------------------

    MONITOR_POLL_INTERVAL_SECONDS: int = 30

    MAX_WARNINGS_PER_RUNTIME: int = 5
