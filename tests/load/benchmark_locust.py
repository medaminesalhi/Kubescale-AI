
from locust import (
    HttpUser,
    LoadTestShape,
    constant_pacing,
    task,
)


class WorkloadUser(HttpUser):

    wait_time = constant_pacing(1)

    @task
    def compute(self):

        self.client.get(
            "/compute?iterations=1000000",
            name="/compute",
            headers={
                "Connection": "close",
            },
            timeout=10,
        )


class BenchmarkShape(LoadTestShape):

    stages = [
        {"duration": 180, "users": 2},
        {"duration": 360, "users": 4},
        {"duration": 540, "users": 8},
        {"duration": 720, "users": 2},
    ]

    def tick(self):

        elapsed = self.get_run_time()

        for stage in self.stages:

            if elapsed < stage["duration"]:

                return stage["users"], 2

        return None
