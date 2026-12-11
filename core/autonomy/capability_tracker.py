class CapabilityTracker:

    def __init__(self):

        self.capabilities = []

        print(
            "[CapabilityTracker] Ready"
        )

    # ---------------------------------------------------------
    # TRACK
    # ---------------------------------------------------------

    def track(
        self,
        capability: str,
    ):

        if capability not in self.capabilities:

            self.capabilities.append(
                capability
            )

    # ---------------------------------------------------------
    # SUMMARY
    # ---------------------------------------------------------

    def summary(self):

        return {
            "capabilities":
                self.capabilities,

            "count":
                len(
                    self.capabilities
                )
        }