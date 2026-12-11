class ServiceContainer:

    def __init__(self):

        self._services = {}

        print(
            "[ServiceContainer] Ready"
        )

    # ---------------------------------------------------------
    # REGISTER
    # ---------------------------------------------------------

    def register(
        self,
        name: str,
        service,
    ):

        self._services[
            name
        ] = service

    # ---------------------------------------------------------
    # GET
    # ---------------------------------------------------------

    def get(
        self,
        name: str,
    ):

        return self._services.get(
            name
        )

    # ---------------------------------------------------------
    # EXISTS
    # ---------------------------------------------------------

    def exists(
        self,
        name: str,
    ) -> bool:

        return (
            name in self._services
        )

    # ---------------------------------------------------------
    # SUMMARY
    # ---------------------------------------------------------

    def summary(
        self,
    ) -> dict:

        return {
            "registered_services":
                list(
                    self._services.keys()
                ),

            "count":
                len(
                    self._services
                ),
        }