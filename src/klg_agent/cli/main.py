"""klgAgent CLI 入口。"""

from __future__ import annotations

from klg_agent.cli.commands import app


def main() -> None:
    """运行 Typer 应用。"""
    app()


if __name__ == "__main__":
    main()
