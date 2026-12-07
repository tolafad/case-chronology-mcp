"""`python -m workbench`: run with the configured (loopback-only) host and port."""

import uvicorn

from workbench.config import WorkbenchSettings


def main() -> None:
    settings = WorkbenchSettings()
    uvicorn.run(
        "workbench.app:app",
        host=settings.workbench_host,
        port=settings.workbench_port,
        access_log=False,
    )


if __name__ == "__main__":
    main()
