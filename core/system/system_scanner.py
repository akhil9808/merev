import os
import time

from core.file_intelligence.analyzer import (
    FileAnalyzer,
)

from core.memory.memory_pipeline import (
    MemoryPipeline,
)

from core.system.scan_checkpoint import (
    ScanCheckpoint,
)

from core.system.scan_policy import (
    ScanPolicy,
)


class SystemScanner:

    def __init__(
        self,
        root_path: str = "tests/datasets/test_pipeline",
        policy: ScanPolicy = None,
        checkpoint: ScanCheckpoint = None,
    ):

        self.policy = policy or ScanPolicy()
        self.checkpoint = checkpoint or ScanCheckpoint()

        # root_path is the scan root for scan_all().
        # When a policy is provided its default_scan_path is used;
        # the explicit root_path argument overrides that only when
        # no policy is passed (preserving backward compat with the
        # test that calls SystemScanner(policy=policy)).
        if policy is not None:
            self.root_path = self.policy.default_scan_path
        else:
            self.root_path = root_path

        self.pipeline = MemoryPipeline()

        # FileAnalyzer is the bridge between raw files and MemoryPipeline.
        # MemoryPipeline.index_from_analysis() requires a FileAnalysisResult;
        # there is no process_file() shortcut on the pipeline.
        self.analyzer = FileAnalyzer()

        self.checkpoint = ScanCheckpoint()

        print("[SystemScanner] Ready")

    # ---------------------------------------------------------
    # SCAN FILE
    # ---------------------------------------------------------

    def scan_file(
        self,
        file_path: str,
    ) -> bool:
        """
        Analyze a single file and index it into memory.

        Uses FileAnalyzer.analyze() to produce a FileAnalysisResult, then
        passes that to MemoryPipeline.index_from_analysis().  This is the
        correct two-step integration contract — there is no process_file()
        shortcut on MemoryPipeline.

        Returns True on successful indexing, False on any failure.
        On success the file path is registered in the checkpoint so
        subsequent scan_all() calls skip it.
        """

        try:

            print()
            print(
                "[SystemScanner] "
                f"Analyzing: "
                f"{os.path.basename(file_path)}"
            )

            # Step 1 — Produce structured analysis
            analysis_result = self.analyzer.analyze(file_path)

            # Step 2 — Index into memory pipeline
            result = self.pipeline.index_from_analysis(
                analysis_result
            )

            if result and result.success:

                self.checkpoint.mark_scanned(file_path)

                print(
                    "[SystemScanner] "
                    f"Indexed: "
                    f"{os.path.basename(file_path)}"
                )

                return True

            # Skipped records (unchanged files) are treated as success
            # from the scanner's perspective — the file is already current.
            if result and result.skipped:

                self.checkpoint.mark_scanned(file_path)

                print(
                    "[SystemScanner] "
                    f"Skipping (unchanged): "
                    f"{os.path.basename(file_path)}"
                )

                return True

            error_detail = ""

            if result:
                error_detail = (
                    getattr(result, "error", "")
                    or getattr(result, "skip_reason", "")
                    or str(getattr(result, "errors", ""))
                )

            print(
                "[SystemScanner] "
                f"Failed indexing: "
                f"{os.path.basename(file_path)} "
                f"— {error_detail}"
            )

            return False

        except Exception as e:

            print(
                "[SystemScanner] "
                f"Exception scanning "
                f"{os.path.basename(file_path)}: {e}"
            )

            return False

    # ---------------------------------------------------------
    # SCAN ALL
    # ---------------------------------------------------------

    def scan_all(self) -> dict:
        """
        Walk root_path, apply policy + checkpoint filters, and index
        all eligible new files.

        Filter order (cheapest checks first):
          1. policy.should_scan()   — extension, size, excluded dirs
          2. checkpoint.already_scanned() — skip previously indexed files

        Excluded directories are pruned from the os.walk traversal in-place
        so the scanner never descends into __pycache__, .git, etc.

        Returns a summary dict:
            indexed, skipped, failed, duration_seconds
        """

        print()
        print(
            "[SystemScanner] "
            f"Scanning: "
            f"{self.root_path}"
        )

        started = time.time()

        indexed = 0
        skipped = 0
        failed  = 0

        for root, dirs, files in os.walk(self.root_path):

            # Prune excluded directories so os.walk never descends into them.
            # Modifying dirs[:] in-place is the standard os.walk pruning idiom.
            dirs[:] = [
                d for d in dirs
                if not self.policy.is_excluded_directory(d)
            ]

            for file_name in files:

                file_path = os.path.join(root, file_name)

                # Gate 1 — policy (extension / size / excluded dir check)
                if not self.policy.should_scan(file_path):

                    skipped += 1
                    continue

                # Gate 2 — checkpoint (already indexed on a previous run)
                if self.checkpoint.already_scanned(file_path):

                    print(
                        "[SystemScanner] "
                        f"Skipping (already scanned): "
                        f"{file_name}"
                    )

                    skipped += 1
                    continue

                success = self.scan_file(file_path)

                if success:
                    indexed += 1
                else:
                    failed += 1

        duration = round(time.time() - started, 2)

        result = {
            "indexed":          indexed,
            "skipped":          skipped,
            "failed":           failed,
            "duration_seconds": duration,
        }

        print()
        print("[SystemScanner] COMPLETE")
        print(result)

        return result

    # ---------------------------------------------------------
    # SUMMARY
    # ---------------------------------------------------------

    def summary(self) -> dict:

        return {
            "root_path":  self.root_path,
            "checkpoint": self.checkpoint.summary(),
            "policy":     self.policy.summary(),
        }