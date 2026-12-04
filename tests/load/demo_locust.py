from locust import HttpUser, task, constant_pacing, LoadTestShape


class WorkloadUser(HttpUser):

    wait_time = constant_pacing(1)

    @task
    def compute(self):
        self.client.get(
            "/compute?iterations=1000000",
            name="/compute",
            headers={"Connection": "close"},
            timeout=10,
        )


class DemoLoadShape(LoadTestShape):

    stages = [
        {"duration": 180, "users": 2, "spawn_rate": 2},
        {"duration": 480, "users": 6, "spawn_rate": 2},
        {"duration": 900, "users": 8, "spawn_rate": 2},
        {"duration": 1200, "users": 4, "spawn_rate": 2},
    ]

    def tick(self):

        run_time = self.get_run_time()

        for stage in self.stages:
            if run_time < stage["duration"]:
                return (
                    stage["users"],
                    stage["spawn_rate"],
                )

        return None
