from locust import HttpUser, task, constant_pacing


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