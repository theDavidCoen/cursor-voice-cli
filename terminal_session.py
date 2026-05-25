"""Interactive Cursor Agent in GNOME Terminal (tmux backend, single window)."""

from __future__ import annotations

import logging
import os
import re
import shlex
import shutil
import subprocess
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from cli_runner import CLIError, run_agent, resolve_binary
from config import CursorConfig
from pane_parser import agent_awaiting_followup, agent_tui_idle, extract_reply, reply_quality_ok
from text_for_speech import speakable_length

logger = logging.getLogger(__name__)

ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\].*?(?:\x07|\x1b\\)")


class TerminalError(Exception):
    """Terminal / tmux session failed."""

    def __init__(self, message: str, *, user_message: str | None = None) -> None:
        super().__init__(message)
        self.user_message = user_message or message


@dataclass
class TerminalResult:
    stdout: str
    stderr: str = ""


def strip_ansi(text: str) -> str:
    return ANSI_RE.sub("", text)


def _workspace(config: CursorConfig) -> str:
    return config.workspace or os.getcwd()


def _tmux_socket_path() -> Path:
    path = Path.home() / ".cache" / "cursor-voice-cli" / "tmux.sock"
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def _child_env() -> dict[str, str]:
    env = os.environ.copy()
    local_bin = Path.home() / ".local" / "bin"
    path = env.get("PATH", "")
    if local_bin.is_dir() and str(local_bin) not in path.split(":"):
        env["PATH"] = f"{local_bin}:{path}"

    if not env.get("DBUS_SESSION_BUS_ADDRESS") and env.get("XDG_RUNTIME_DIR"):
        bus = Path(env["XDG_RUNTIME_DIR"]) / "bus"
        if bus.exists():
            env["DBUS_SESSION_BUS_ADDRESS"] = f"unix:path={bus}"

    env.pop("TMUX", None)
    return env


def _tmux_bin() -> str:
    path = shutil.which("tmux")
    if not path:
        raise TerminalError(
            "tmux is not installed",
            user_message="Install tmux: sudo pacman -S tmux",
        )
    return path


def _tmux_base_cmd() -> list[str]:
    return [_tmux_bin(), "-S", str(_tmux_socket_path())]


def _agent_shell_command(config: CursorConfig) -> str:
    """Run agent in tmux; keep shell open if agent exits so the session survives."""
    agent_cmd = _shell_agent_command(config)
    ws = _workspace(config)
    return (
        f"cd {shlex.quote(ws)} && "
        f"echo 'Starting Cursor Agent…' && "
        f"{agent_cmd}; "
        f"echo; echo \"Agent exited (code $?).\"; "
        f"exec bash -l"
    )


def _shell_agent_command(config: CursorConfig) -> str:
    """Shell command to launch interactive agent (short name — avoids allowlist on self-invoke)."""
    binary = os.path.basename(resolve_binary(config))
    args = list(config.interactive_args)
    return shlex.join([binary, *args])


def _has_tmux_session(name: str) -> bool:
    proc = subprocess.run(
        [*_tmux_base_cmd(), "has-session", "-t", name],
        capture_output=True,
        env=_child_env(),
    )
    return proc.returncode == 0


def _tmux_session_is_attached(session: str) -> bool:
    """True if a terminal window is attached to the tmux session (not only detached)."""
    proc = subprocess.run(
        [*_tmux_base_cmd(), "list-sessions", "-F", "#{session_name}\t#{session_attached}"],
        capture_output=True,
        text=True,
        env=_child_env(),
    )
    if proc.returncode != 0:
        return False
    for line in proc.stdout.splitlines():
        parts = line.split("\t", 1)
        if len(parts) == 2 and parts[0].strip() == session:
            return parts[1].strip() == "1"
    return False


def _attach_shell_script(session: str) -> str:
    sock = shlex.quote(str(_tmux_socket_path()))
    return (
        f"session={shlex.quote(session)}; "
        f"sock={sock}; "
        'if tmux -S "$sock" has-session -t "$session" 2>/dev/null; then '
        '  echo "Cursor Agent — tmux:$session"; '
        '  TMUX= tmux -S "$sock" attach -t "$session"; '
        "else "
        '  echo "tmux session not found: $session"; '
        '  echo "Start Cursor Voice CLI first."; '
        "fi; "
        "exec bash -l"
    )


def _tmux_send(session: str, *keys: str) -> None:
    subprocess.run(
        [*_tmux_base_cmd(), "send-keys", "-t", session, *keys],
        env=_child_env(),
        capture_output=True,
    )


def _clear_agent_input(session: str) -> None:
    """Clear the agent follow-up field before typing a new prompt."""
    for key in ("Escape", "C-u", "C-a", "C-k"):
        _tmux_send(session, key)
        time.sleep(0.06)


def _capture_pane(session: str) -> str:
    proc = subprocess.run(
        [*_tmux_base_cmd(), "capture-pane", "-t", session, "-p", "-S", "-2000"],
        capture_output=True,
        text=True,
        env=_child_env(),
    )
    if proc.returncode != 0:
        raise TerminalError(
            proc.stderr.strip() or "tmux capture-pane failed",
            user_message="Lost connection to the Cursor terminal session.",
        )
    return strip_ansi(proc.stdout)


def _clean_response_text(text: str, prompt: str = "") -> str:
    from pane_parser import _clean_lines
    return _clean_lines(text, prompt)


def _pane_needs_approval(pane: str) -> bool:
    lower = pane.lower()
    return "run this command?" in lower or "waiting for approval" in lower


def _pane_in_bash(pane: str) -> bool:
    lower = pane.lower()
    if "agent exited" in lower:
        return True
    lines = [ln.strip() for ln in pane.splitlines() if ln.strip()]
    if not lines:
        return False
    last = lines[-1]
    if agent_tui_idle(pane):
        return False
    if re.search(r"^\S+@\S+:.+[$#]\s*$", last):
        return True
    if re.search(r"bash:\s", last, re.I):
        return True
    return False


def _pane_agent_tui_active(pane: str) -> bool:
    lower = pane.lower()
    if "cursor agent" not in lower:
        return False
    return not _pane_in_bash(pane)


def _pane_agent_exited(pane: str) -> bool:
    return _pane_in_bash(pane)


def _extract_reply(before: str, after: str, prompt: str) -> str:
    return extract_reply(before, after, prompt)


class TerminalAgentSession:
    """One GNOME Terminal window attached to a dedicated tmux session running `agent`."""

    def __init__(self, config: CursorConfig) -> None:
        self.config = config
        self._has_session = False
        self._lock = threading.Lock()
        self._terminal_lock = threading.Lock()
        self._schedule_on_main: Callable[[Callable[[], None]], None] | None = None
        self._reopen_pending = False
        self._last_terminal_launch = 0.0

    def set_main_thread_scheduler(
        self,
        scheduler: Callable[[Callable[[], None]], None],
    ) -> None:
        """Run UI-affecting work (e.g. gnome-terminal) on the Qt main thread."""
        self._schedule_on_main = scheduler

    @property
    def session_name(self) -> str:
        return self.config.tmux_session

    def start(self) -> None:
        """Create tmux + open terminal quickly; agent may still be loading in the background."""
        self._ensure_tmux_session()
        if self.config.open_terminal:
            # Defer so the voice overlay can paint first.
            threading.Timer(0.4, lambda: self.ensure_terminal_attached()).start()
        threading.Thread(
            target=self._background_agent_warmup,
            name="agent-warmup",
            daemon=True,
        ).start()

    def _background_agent_warmup(self) -> None:
        try:
            if self._wait_until_ready(timeout=120.0):
                logger.info("Cursor Agent ready (background warmup)")
            else:
                logger.warning(
                    "Agent not at follow-up prompt after warmup — will retry on first voice prompt"
                )
        except Exception:
            logger.debug("Agent warmup failed", exc_info=True)

    def _session_health(self, pane: str) -> str:
        """ready | bash | approval | busy | unknown"""
        if agent_tui_idle(pane):
            return "ready"
        if _pane_needs_approval(pane):
            return "approval"
        if _pane_in_bash(pane):
            return "bash"
        if _pane_agent_tui_active(pane):
            return "busy"
        return "unknown"

    def _kill_tmux_session(self) -> None:
        name = self.session_name
        if _has_tmux_session(name):
            subprocess.run(
                [*_tmux_base_cmd(), "kill-session", "-t", name],
                env=_child_env(),
                capture_output=True,
            )
            logger.info("Killed tmux session %s", name)

    def _create_tmux_session(self) -> None:
        name = self.session_name
        env = _child_env()
        tmux = _tmux_base_cmd()
        shell_cmd = _agent_shell_command(self.config)
        logger.info("Creating tmux session %s: %s", name, shell_cmd)
        proc = subprocess.run(
            [*tmux, "new-session", "-d", "-s", name, "bash", "-lc", shell_cmd],
            capture_output=True,
            text=True,
            env=env,
        )
        if proc.returncode != 0:
            raise TerminalError(
                proc.stderr.strip() or proc.stdout.strip() or "tmux new-session failed",
                user_message=f"Could not start Cursor Agent in tmux.\n{proc.stderr.strip()}",
            )

        for _ in range(20):
            time.sleep(0.25)
            if _has_tmux_session(name):
                logger.info("tmux session %s ready", name)
                return

        raise TerminalError(
            "tmux session vanished after creation (agent may have crashed immediately)",
            user_message=(
                "Cursor Agent did not stay running in tmux.\n"
                "Try in a terminal: agent --trust\n"
                "Also run: agent login"
            ),
        )

    def _reset_tmux_session(self) -> None:
        """Kill and recreate tmux when the agent fell back to bash or is stuck."""
        logger.warning("Resetting tmux session %s", self.session_name)
        self._kill_tmux_session()
        self._create_tmux_session()

    def _ensure_tmux_session(self) -> None:
        name = self.session_name
        env = _child_env()
        tmux = _tmux_base_cmd()

        subprocess.run([tmux[0], *tmux[1:], "start-server"], env=env, capture_output=True)

        if _has_tmux_session(name):
            try:
                health = self._session_health(_capture_pane(name))
            except TerminalError:
                health = "unknown"
            if health in ("ready", "busy"):
                logger.info("Reusing tmux session %s (health=%s)", name, health)
                return
            logger.warning("Stale tmux session %s (health=%s) — resetting", name, health)
            self._reset_tmux_session()
            return

        self._create_tmux_session()

    def has_attached_terminal(self) -> bool:
        """Whether a terminal window is attached to the agent tmux session."""
        if not _has_tmux_session(self.session_name):
            return False
        return _tmux_session_is_attached(self.session_name)

    def ensure_terminal_attached(self, *, user_requested: bool = False) -> None:
        """Open a terminal window when the tmux session is detached (window was closed)."""
        if not user_requested and not self.config.open_terminal:
            return

        def work() -> None:
            self._ensure_terminal_attached_sync(user_requested=user_requested)

        if self._schedule_on_main is not None:
            self._schedule_on_main(work)
        else:
            work()

    def _ensure_terminal_attached_sync(self, *, user_requested: bool = False) -> None:
        if not user_requested and not self.config.open_terminal:
            return

        if not _has_tmux_session(self.session_name):
            self._ensure_tmux_session()

        with self._terminal_lock:
            if self.has_attached_terminal():
                self._reopen_pending = False
                return
            if self._reopen_pending:
                logger.debug("Terminal reopen already in progress")
                return
            now = time.monotonic()
            if now - self._last_terminal_launch < 4.0:
                return
            self._reopen_pending = True
            try:
                logger.info(
                    "Agent tmux session %s is detached — opening terminal window",
                    self.session_name,
                )
                self._last_terminal_launch = now
                self._launch_terminal_window()
            finally:
                self._reopen_pending = False

    def _resolve_terminal_command(self) -> list[str]:
        em = (self.config.terminal_emulator or "gnome-terminal").strip().lower()
        if em == "auto":
            if shutil.which("gnome-terminal"):
                em = "gnome-terminal"
            elif shutil.which("ptyxis"):
                em = "ptyxis"
            else:
                em = "gnome-terminal"
        if em == "ptyxis":
            if not shutil.which("ptyxis"):
                raise TerminalError(
                    "ptyxis not found",
                    user_message="Install Ptyxis or set terminal_emulator to gnome-terminal.",
                )
            return ["ptyxis", "--"]
        if em not in ("gnome-terminal",):
            raise TerminalError(
                f"Unsupported terminal emulator: {em}",
                user_message="Use gnome-terminal, ptyxis, or auto in Settings.",
            )
        if not shutil.which("gnome-terminal"):
            raise TerminalError(
                "gnome-terminal not found",
                user_message="Install GNOME Terminal: sudo pacman -S gnome-terminal",
            )
        return ["gnome-terminal", "--window", "--"]

    def _launch_terminal_window(self) -> None:
        if not _has_tmux_session(self.session_name):
            raise TerminalError(
                "tmux session missing before opening terminal",
                user_message="Agent session not ready. Restart Cursor Voice CLI.",
            )

        prefix = self._resolve_terminal_command()
        script = _attach_shell_script(self.session_name)
        cmd = [*prefix, "bash", "-lc", script]
        logger.info("Opening terminal: %s", " ".join(cmd[:5]) + " …")

        try:
            subprocess.Popen(
                cmd,
                env=_child_env(),
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
        except OSError as exc:
            raise TerminalError(str(exc), user_message=f"Could not launch terminal: {exc}") from exc

        logger.info("Terminal launch requested for tmux session %s", self.session_name)

    def send_prompt_and_wait(
        self,
        prompt: str,
        stop_event: threading.Event | None = None,
    ) -> TerminalResult:
        prompt = prompt.strip()
        if not prompt:
            raise TerminalError("Empty prompt")

        if not _has_tmux_session(self.session_name):
            raise TerminalError(
                "tmux session not found",
                user_message="Agent session lost. Restart Cursor Voice CLI.",
            )

        self.ensure_terminal_attached()

        mode = (self.config.voice_reply or "pane").strip().lower()
        if mode == "headless":
            return self._send_headless(prompt, stop_event)
        return self._send_interactive_pane(prompt, stop_event)

    def _send_headless(
        self,
        prompt: str,
        stop_event: threading.Event | None,
    ) -> TerminalResult:
        """Optional: agent --print only (prompt not shown in interactive TUI)."""
        if stop_event and stop_event.is_set():
            raise TerminalError("Cancelled", user_message="Cancelled.")

        try:
            result = run_agent(prompt, self.config, has_session=self._has_session)
        except CLIError as exc:
            raise TerminalError(str(exc), user_message=exc.user_message) from exc

        self._has_session = True
        reply = result.stdout.strip()
        logger.info("Headless agent reply (%d chars)", len(reply))
        return TerminalResult(stdout=reply)

    def _send_interactive_pane(
        self,
        prompt: str,
        stop_event: threading.Event | None,
    ) -> TerminalResult:
        """Type into the agent follow-up field and read the visible reply."""
        session = self.session_name

        with self._lock:
            self.ensure_agent_running()
            pane = _capture_pane(session)
            if not agent_tui_idle(pane):
                raise TerminalError(
                    "Agent not at follow-up prompt",
                    user_message="L'agente non è pronto. Controlla il terminale GNOME.",
                )
            before = pane

            _clear_agent_input(session)
            time.sleep(0.15)

            logger.info("Sending prompt to agent (%d chars): %r", len(prompt), prompt[:80])
            proc = subprocess.run(
                [*_tmux_base_cmd(), "send-keys", "-t", session, "-l", prompt],
                capture_output=True,
                text=True,
                env=_child_env(),
            )
            if proc.returncode != 0:
                raise TerminalError(proc.stderr.strip() or "tmux send-keys failed")

            time.sleep(0.08)
            _tmux_send(session, "Enter")

            reply = self._wait_for_stable_pane(
                before=before,
                prompt=prompt,
                stop_event=stop_event,
            )
            if not reply:
                raise TerminalError(
                    "Could not read agent reply from terminal",
                    user_message="Could not read the agent reply. Check the GNOME Terminal window.",
                )
            self._has_session = True
            return TerminalResult(stdout=reply)

    def _wait_for_stable_pane(
        self,
        *,
        before: str,
        prompt: str,
        stop_event: threading.Event | None,
    ) -> str:
        cfg = self.config
        deadline = time.monotonic() + cfg.timeout_seconds
        poll = max(0.2, cfg.response_poll_interval)
        stable_for = max(1.5, cfg.response_stable_seconds)
        min_chars = max(8, cfg.min_response_chars)

        last_pane = ""
        stable_since: float | None = None
        min_wait_until = time.monotonic() + 3.0
        best_reply = ""

        while time.monotonic() < deadline:
            if stop_event and stop_event.is_set():
                self.cancel_current_turn()
                raise TerminalError("Cancelled", user_message="Cancelled.")

            pane = _capture_pane(self.session_name)
            reply = _extract_reply(before, pane, prompt)
            idle = agent_awaiting_followup(pane)

            if (
                reply
                and reply_quality_ok(reply)
                and speakable_length(reply) >= speakable_length(best_reply)
            ):
                best_reply = reply

            if pane != last_pane:
                last_pane = pane
                if reply_quality_ok(reply) and idle:
                    stable_since = time.monotonic()
                elif reply_quality_ok(reply) and len(reply) >= min_chars:
                    stable_since = time.monotonic()

            ready = (
                stable_since is not None
                and time.monotonic() >= min_wait_until
                and time.monotonic() - stable_since >= stable_for
                and reply_quality_ok(best_reply or reply)
                and (idle or len(best_reply or reply) >= min_chars)
            )
            if ready:
                final = best_reply or reply
                logger.info("Agent reply captured (%d chars, idle=%s)", len(final), idle)
                return final

            time.sleep(poll)

        if best_reply:
            logger.warning(
                "Timed out after %ss; using best reply (%d chars)",
                cfg.timeout_seconds,
                len(best_reply),
            )
            return best_reply

        raise TerminalError(
            f"Timed out after {cfg.timeout_seconds}s",
            user_message="The agent took too long. Check the GNOME Terminal window.",
        )

    def _launch_agent_in_bash(self) -> None:
        """Type `agent` at a bash prompt inside tmux (not into the agent follow-up field)."""
        session = self.session_name
        _tmux_send(session, "C-u")
        time.sleep(0.05)
        launch = _shell_agent_command(self.config)
        _tmux_send(session, "-l", launch)
        time.sleep(0.05)
        _tmux_send(session, "Enter")

    def _dismiss_approval_prompt(self) -> None:
        session = self.session_name
        for key in ("n", "Escape", "Escape"):
            _tmux_send(session, key)
            time.sleep(0.1)
        _clear_agent_input(session)

    def cancel_current_turn(self) -> None:
        """Cancel in-progress agent work without killing the agent process (Esc, not Ctrl+C)."""
        session = self.session_name
        try:
            for key in ("Escape", "Escape"):
                _tmux_send(session, key)
                time.sleep(0.08)
            _clear_agent_input(session)
            time.sleep(0.2)
        except Exception:
            logger.debug("Could not cancel agent turn")

    def _wait_until_ready(self, timeout: float) -> bool:
        """Wait for follow-up prompt; recover bash/approval without killing a loading agent."""
        session = self.session_name
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            pane = _capture_pane(session)
            if agent_tui_idle(pane):
                return True
            health = self._session_health(pane)
            if health == "approval":
                logger.warning("Agent stuck on shell approval — dismissing")
                self._dismiss_approval_prompt()
            elif health == "bash":
                logger.warning("Agent not running (bash) — launching in tmux")
                self._launch_agent_in_bash()
            time.sleep(0.5)
        return False

    def ensure_agent_running(self) -> None:
        """Ensure interactive agent TUI is ready at the follow-up prompt."""
        self.ensure_terminal_attached()
        if self._wait_until_ready(timeout=90.0):
            return

        session = self.session_name
        pane = _capture_pane(session)
        health = self._session_health(pane)

        if health in ("busy", "ready"):
            if self._wait_until_ready(timeout=60.0):
                return
            raise TerminalError(
                "Cursor Agent still busy",
                user_message="L'agente è ancora occupato. Attendi o controlla il terminale.",
            )

        if health == "bash":
            self._launch_agent_in_bash()
            if self._wait_until_ready(timeout=60.0):
                return

        if health == "approval":
            self._dismiss_approval_prompt()
            if self._wait_until_ready(timeout=30.0):
                return

        logger.warning("Recovering tmux session (health=%s)", health)
        self._reset_tmux_session()
        if self._wait_until_ready(timeout=90.0):
            return

        raise TerminalError(
            "Cursor Agent did not reach follow-up prompt in tmux",
            user_message="Cursor Agent non pronto. Riavvia Cursor Voice CLI.",
        )

    def interrupt_agent(self) -> None:
        """Cancel the current turn; keep the interactive agent session alive."""
        self.cancel_current_turn()


def run_agent_terminal(
    prompt: str,
    config: CursorConfig,
    session: TerminalAgentSession,
    stop_event: threading.Event | None = None,
) -> TerminalResult:
    if config.mode != "terminal":
        raise TerminalError(f"Invalid mode {config.mode!r}")
    return session.send_prompt_and_wait(prompt, stop_event=stop_event)
