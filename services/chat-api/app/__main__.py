"""Runs the server: python -m app"""

import uvicorn

from app.config import get_settings

if __name__ == "__main__":
    uvicorn.run(
        "app.main:create_app",
        factory=True,
        host="0.0.0.0",  # noqa: S104 - in a container behind a security group
        port=get_settings().port,
        log_config=None,
        access_log=False,
        # Longer than the ALB idle timeout (300 s). Otherwise the ALB reuses a
        # connection that is being closed and answers 502.
        timeout_keep_alive=310,
        # Streams may finish. ECS kills the task after 120 s.
        timeout_graceful_shutdown=110,
    )
