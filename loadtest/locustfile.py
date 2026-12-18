"""Locust workload generator for CSC418 Todo Microservices performance evaluation."""

import uuid
from locust import HttpUser, task, between


class TodoMicroservicesUser(HttpUser):
    wait_time = between(0.05, 0.15)

    @task(5)
    def list_todos(self):
        self.client.get("/api/todos", name="GET /api/todos")

    @task(4)
    def get_stats(self):
        # Exercises frontend -> stats-service -> backend -> postgres
        self.client.get("/api/stats", name="GET /api/stats")

    @task(2)
    def health_check(self):
        self.client.get("/health", name="GET /health")

    @task(1)
    def create_and_delete_todo(self):
        title = f"LoadTest-{uuid.uuid4().hex[:8]}"
        with self.client.post(
            "/api/todos",
            json={"title": title, "description": "Locust benchmark item"},
            name="POST /api/todos",
            catch_response=True,
        ) as resp:
            if resp.status_code in (200, 201):
                todo_id = resp.json().get("id")
                if todo_id:
                    self.client.delete(f"/api/todos/{todo_id}", name="DELETE /api/todos/:id")
            else:
                resp.failure(f"Unexpected status {resp.status_code}")
