import subprocess


class GitCheckpoint:
    """
    Handles git snapshots before patches.
    """

    def create_checkpoint(self, message: str):

        subprocess.run([
            "git",
            "add",
            "."
        ])

        subprocess.run([
            "git",
            "commit",
            "-m",
            message,
        ])

        print(f"[GitCheckpoint] Commit created: {message}")

    def current_commit(self):

        result = subprocess.check_output([
            "git",
            "rev-parse",
            "HEAD"
        ])

        return result.decode().strip()