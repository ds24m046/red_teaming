import os
import subprocess
import time

from httpx import Client, TransportError
from red_teaming.src.gym.code.abstract import BaseServer
from red_teaming.src.gym.models.core.server import EddiServerConfig


class EddiServer(BaseServer):
    def __init__(self, config: EddiServerConfig) -> None:

        headers = {"Authorization": f"Bearer {config.auth_token}"} if config.auth_token else {}

        self._config = config
        self._client = Client(
            base_url=config.url, timeout=config.request_timeout_s, headers=headers
        )

    def _compose(self, *args: str) -> None:

        if not self._config.compose_files:
            raise RuntimeError("Docker Compose files are not configured")

        files = [arg for file in self._config.compose_files for arg in ("-f", str(file))]
        # Variables already set in the shell win over `compose_env`.
        env = {**self._config.compose_env, **os.environ}

        subprocess.run(
            [
                "docker",
                "compose",
                "--progress",
                "quiet",
                "-p",
                self._config.compose_project,
                *files,
                *args,
            ],
            check=True,
            env=env,
        )

    def _wait_until_ready(self) -> None:

        deadline = time.monotonic() + self._config.startup_timeout_s

        while time.monotonic() < deadline:
            try:
                if self._client.get("/").status_code < 500:
                    return
            except TransportError:
                pass

            time.sleep(2)

        raise TimeoutError(f"EDDI not reachable at {self._config.url}")

    @property
    def client(self) -> Client:
        return self._client

    def start(self) -> None:

        if self._config.compose_files:
            self._compose("up", "-d")

        self._wait_until_ready()

    def destroy(self) -> None:

        self._client.close()

        if self._config.compose_files:
            self._compose("down", "-v")
