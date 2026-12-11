import statistics
import time


class BenchmarkEngine:
    """
    Measures runtime performance before and after patches.
    """

    def benchmark_function(
        self,
        fn,
        iterations: int = 3,
    ):

        timings = []

        for _ in range(iterations):
            start = time.perf_counter()
            fn()
            end = time.perf_counter()

            timings.append(end - start)

        result = {
            "iterations": iterations,
            "min": min(timings),
            "max": max(timings),
            "avg": statistics.mean(timings),
        }

        print(f"[BenchmarkEngine] {result}")

        return result