class DependencyRegistry:

    def __init__(self):

        self.dependencies = {}

        print(
            "[DependencyRegistry] Ready"
        )

    # ---------------------------------------------------------
    # REGISTER
    # ---------------------------------------------------------

    def register(
        self,
        name: str,
        dependency,
    ):

        self.dependencies[
            name
        ] = dependency

    # ---------------------------------------------------------
    # GET
    # ---------------------------------------------------------

    def get(
        self,
        name: str,
    ):

        return self.dependencies.get(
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
            name
            in
            self.dependencies
        )

    # ---------------------------------------------------------
    # SUMMARY
    # ---------------------------------------------------------

    def summary(
        self,
    ) -> dict:

        return {

            "dependencies":
                list(
                    self.dependencies.keys()
                ),

            "count":
                len(
                    self.dependencies
                ),
        }