import os

from locust import (
    HttpUser,
    task,
    constant_pacing,
    LoadTestShape,
)


MAX_USERS = int(os.getenv("MAX_USERS", "8"))

if MAX_USERS < 2:
    raise ValueError("MAX_USERS must be at least 2")


class WorkloadUser(HttpUser):

    wait_time = constant_pacing(1)

    @task
    def compute(self):

        self.client.get(
            "/compute",
            params={"iterations": 1000000},
            headers={"Connection": "close"},
            name="/compute",
            timeout=10,
        )


class TelemetryLoadShape(LoadTestShape):

    # Time in minutes, desired concurrent users.
    profile = [
        (0, 2),
        (10, 2),
        (15, 4),
        (20, 8),
        (30, 8),
        (35, 3),
        (40, 3),
        (42, 8),
        (45, 8),
        (47, 2),
        (50, 2),
        (52, 7),
        (55, 7),
        (57, 2),
        (60, 2),
    ]

    def tick(self):

        elapsed = self.get_run_time() / 60

        if elapsed >= self.profile[-1][0]:
            return None

        for i in range(len(self.profile) - 1):

            start, users_start = self.profile[i]
            end, users_end = self.profile[i + 1]

            if start <= elapsed < end:

                progress = (
                    (elapsed - start) / (end - start)
                )

                users = round(
                    users_start
                    + progress * (users_end - users_start)
                )

                users = min(users, MAX_USERS)

                return users, 2

        return None