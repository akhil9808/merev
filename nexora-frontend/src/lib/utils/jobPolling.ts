/**
 * Bounded, single-flight polling helpers for MEREV Durable Background Jobs.
 */

export const TERMINAL_JOB_STATES = new Set(["completed", "failed", "cancelled"]);

export function isTerminalJobStatus(status?: string | null): boolean {
  if (!status) return false;
  return TERMINAL_JOB_STATES.has(status.toLowerCase());
}

export function extractSessionJobIds(
  messages: Array<{ artifacts?: Array<{ type?: string; job_id?: string }> }> | undefined | null
): string[] {
  if (!messages || messages.length === 0) return [];
  const seen = new Set<string>();
  const ids: string[] = [];
  for (const msg of messages) {
    for (const art of msg.artifacts || []) {
      if (art.type === "job_reference" && art.job_id && !seen.has(art.job_id)) {
        seen.add(art.job_id);
        ids.push(art.job_id);
      }
    }
  }
  return ids;
}

export interface PolledJobLike {
  job_id: string;
  status: string;
}

export interface JobPollerOptions<T extends PolledJobLike> {
  jobIds: string[];
  fetchJob: (jobId: string) => Promise<T>;
  onUpdate: (job: T) => void;
  onError?: (jobId: string, error: Error) => void;
  intervalMs?: number;
  maxAttempts?: number;
  initialStates?: Record<string, T | undefined>;
}

/**
 * Starts a bounded single-flight polling loop for non-terminal jobs.
 * Each next poll is scheduled only after the current cycle finishes,
 * preventing overlapping requests, duplicate loops, or leaks after stop().
 */
export function startBoundedJobPoller<T extends PolledJobLike>(
  options: JobPollerOptions<T>
): { stop: () => void } {
  const intervalMs = options.intervalMs ?? 3000;
  const maxAttempts = options.maxAttempts ?? 240;
  let stopped = false;
  let timer: ReturnType<typeof setTimeout> | null = null;
  let attempts = 0;

  const activeIds = new Set(
    options.jobIds.filter((id) => !isTerminalJobStatus(options.initialStates?.[id]?.status))
  );

  const stop = () => {
    stopped = true;
    if (timer !== null) {
      clearTimeout(timer);
      timer = null;
    }
  };

  const runCycle = async () => {
    if (stopped || activeIds.size === 0 || attempts >= maxAttempts) {
      stop();
      return;
    }

    attempts += 1;
    const batch = Array.from(activeIds);

    await Promise.all(
      batch.map(async (jobId) => {
        try {
          const job = await options.fetchJob(jobId);
          if (stopped) return;
          options.onUpdate(job);
          if (isTerminalJobStatus(job.status)) {
            activeIds.delete(jobId);
          }
        } catch (err: unknown) {
          const errorObj = err instanceof Error ? err : new Error(String(err));
          // Stop polling missing jobs (404); transient errors remain bounded by maxAttempts
          if (errorObj.message.includes("404")) {
            activeIds.delete(jobId);
            if (!stopped) options.onError?.(jobId, errorObj);
          }
        }
      })
    );

    if (!stopped && activeIds.size > 0 && attempts < maxAttempts) {
      timer = setTimeout(runCycle, intervalMs);
    } else {
      if (!stopped && activeIds.size > 0 && attempts >= maxAttempts) {
        const timeoutErr = new Error("Job status polling timed out before reaching a terminal state");
        for (const jobId of activeIds) {
          options.onError?.(jobId, timeoutErr);
        }
      }
      stop();
    }
  };

  if (activeIds.size > 0) {
    // Immediate initial sync so reopening an older session updates right away
    void runCycle();
  }

  return { stop };
}
