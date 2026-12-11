import os
import shutil
import time


_SNAPSHOT_ROOT = os.path.join(
    "workspace",
    "runtime",
    "snapshots"
)


class SnapshotManager:

    def __init__(self):

        os.makedirs(
            _SNAPSHOT_ROOT,
            exist_ok=True
        )

    # ---------------------------------------------------------
    # CREATE SNAPSHOT
    # ---------------------------------------------------------

    def create_snapshot(
        self,
        source_path: str,
        snapshot_name: str,
    ):

        if not os.path.exists(source_path):

            return None

        timestamp = int(time.time())

        final_name = (
            f"{snapshot_name}_{timestamp}"
        )

        snapshot_path = os.path.join(
            _SNAPSHOT_ROOT,
            final_name
        )

        if os.path.isdir(source_path):

            shutil.copytree(
                source_path,
                snapshot_path
            )

        else:

            os.makedirs(
                snapshot_path,
                exist_ok=True
            )

            shutil.copy2(
                source_path,
                os.path.join(
                    snapshot_path,
                    os.path.basename(source_path)
                )
            )

        return {
            "snapshot_name": final_name,
            "snapshot_path": snapshot_path,
            "created_at": timestamp,
        }

    # ---------------------------------------------------------
    # RESTORE SNAPSHOT
    # ---------------------------------------------------------

    def restore_snapshot(
        self,
        snapshot_path: str,
        restore_target: str,
    ):

        if not os.path.exists(snapshot_path):

            return False

        try:

            if os.path.exists(restore_target):

                if os.path.isdir(restore_target):

                    shutil.rmtree(
                        restore_target,
                        ignore_errors=True
                    )

                else:

                    os.remove(restore_target)

            if os.path.isdir(snapshot_path):

                shutil.copytree(
                    snapshot_path,
                    restore_target
                )

            else:

                os.makedirs(
                    os.path.dirname(
                        restore_target
                    ),
                    exist_ok=True
                )

                shutil.copy2(
                    snapshot_path,
                    restore_target
                )

            return True

        except Exception as e:

            print(
                "[SnapshotManager] "
                f"Restore failed: {e}"
            )

            return False

    # ---------------------------------------------------------
    # DELETE SNAPSHOT
    # ---------------------------------------------------------

    def delete_snapshot(
        self,
        snapshot_path: str,
    ):

        if not os.path.exists(snapshot_path):

            return False

        try:

            if os.path.isdir(snapshot_path):

                shutil.rmtree(
                    snapshot_path,
                    ignore_errors=True
                )

            else:

                os.remove(snapshot_path)

            return True

        except Exception as e:

            print(
                "[SnapshotManager] "
                f"Delete failed: {e}"
            )

            return False

    # ---------------------------------------------------------
    # LIST SNAPSHOTS
    # ---------------------------------------------------------

    def list_snapshots(self):

        if not os.path.exists(
            _SNAPSHOT_ROOT
        ):

            return []

        return sorted(
            os.listdir(_SNAPSHOT_ROOT)
        )