class AutonomousScheduler:

    def __init__(self):

        self.jobs = []

        print(
            "[AutonomousScheduler] Ready"
        )

    def add_job(
        self,
        job: str,
    ):

        self.jobs.append(job)

    def get_jobs(self):

        return self.jobs