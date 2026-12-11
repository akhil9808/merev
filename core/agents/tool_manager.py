class ToolManager:

    def __init__(self):

        self.tools = {}

        print(
            "[ToolManager] Ready"
        )

    def register(
        self,
        name: str,
        tool,
    ):

        self.tools[name] = tool

    def available(self):

        return list(
            self.tools.keys()
        )
