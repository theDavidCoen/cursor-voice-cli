"""Invoke the Cursor Agent CLI and capture stdout/stderr."""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
from dataclasses import dataclass

from config import CursorConfig

logger = logging.getLogger(__name__)


class CLIError(Exception):
    """Cursor Agent CLI failed."""

    def __init__(self, message: str, *, user_message: str | None = None) -> None:
        super().__init__(message)
        self.user_message = user_message or message


@dataclass
class CLIResult:
    stdout: str
    stderr: str
    returncode: int


def resolve_binary(config: CursorConfig) -> str:
    """Resolve agent binary: config, then PATH, then cursor agent."""
    if config.binary and os.path.isfile(config.binary):
        return config.binary
    for name in (config.binary, "agent", "cursor-agent"):
        path = shutil.which(name)
        if path:
            return path
    cursor = shutil.which("cursor")
    if cursor:
        return cursor
    raise CLIError(
        "Cursor Agent CLI not found. Install Cursor and run: agent login",
        user_message="Cursor agent is not installed. Run agent login in a terminal.",
    )


def build_command(
    config: CursorConfig,
    prompt: str,
    *,
    use_continue: bool = False,
) -> list[str]:
    binary = resolve_binary(config)
    if os.path.basename(binary) == "cursor":
        cmd = [binary, "agent"]
    else:
        cmd = [binary]

    cmd.extend(config.extra_args)
    if config.continue_session and use_continue:
        cmd.append("--continue")
    cmd.append(prompt)
    return cmd


def _run_command(cmd: list[str], cwd: str, timeout: int, env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd,
        cwd=cwd,
        capture_output=True,
        text=True,
        timeout=timeout,
        env=env,
    )


def run_agent(prompt: str, config: CursorConfig, *, has_session: bool = False) -> CLIResult:
    """Run Cursor Agent in print mode and return captured output."""
    cwd = config.workspace or os.getcwd()
    env = os.environ.copy()

    cmd = build_command(config, prompt, use_continue=has_session)
    logger.info(
        "Running agent (continue=%s, cwd=%s): %s",
        has_session,
        cwd,
        " ".join(cmd[:-1]) + " …",
    )

    try:
        proc = _run_command(cmd, cwd, config.timeout_seconds, env)
    except subprocess.TimeoutExpired as exc:
        raise CLIError(
            f"Agent timed out after {config.timeout_seconds}s",
            user_message="The agent took too long. Try a shorter question.",
        ) from exc
    except FileNotFoundError as exc:
        raise CLIError(str(exc), user_message="Could not start the Cursor agent.") from exc

    stdout = (proc.stdout or "").strip()
    stderr = (proc.stderr or "").strip()
    combined = f"{stdout}\n{stderr}".lower()

    # --continue with no prior CLI chat → start a new session automatically
    if proc.returncode != 0 and "no previous chats found" in combined:
        logger.info("No prior chat for --continue; retrying as a new session")
        cmd = build_command(config, prompt, use_continue=False)
        try:
            proc = _run_command(cmd, cwd, config.timeout_seconds, env)
        except subprocess.TimeoutExpired as exc:
            raise CLIError(
                f"Agent timed out after {config.timeout_seconds}s",
                user_message="The agent took too long. Try a shorter question.",
            ) from exc
        stdout = (proc.stdout or "").strip()
        stderr = (proc.stderr or "").strip()

    if proc.returncode != 0:
        detail = stderr or stdout or f"exit code {proc.returncode}"
        user_msg = _friendly_error(detail, proc.returncode)
        logger.error("Agent failed (%s): %s", proc.returncode, detail[:500])
        raise CLIError(detail, user_message=user_msg)

    if not stdout:
        stdout = "The agent finished but returned no text output."

    return CLIResult(stdout=stdout, stderr=stderr, returncode=proc.returncode)


def _friendly_error(detail: str, code: int) -> str:
    lower = detail.lower()
    if "not logged in" in lower or "authentication" in lower or "login" in lower:
        return "Please log in first. Run agent login in a terminal."
    if "api key" in lower:
        return "Authentication failed. Check your Cursor API key or run agent login."
    if "trust" in lower or "failed to trust workspace" in lower:
        return (
            "Workspace not trusted. Open this folder in Cursor once, or set a workspace "
            "path in Settings."
        )
    if "no previous chats found" in lower:
        return "Starting a new agent session failed. Try again without continue mode."
    # Speak a short slice of the real error when available
    short = detail.strip().split("\n")[0][:200]
    if short and len(short) < 120:
        return short
    return f"The Cursor agent reported an error. Exit code {code}."
