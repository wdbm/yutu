"""
Decode terminal key events and negotiate optional held-key reporting.

The caller owns terminal raw/cbreak mode and reads bytes without curses keypad
translation. Use the context manager inside the alternate-screen lifetime.
"""

from collections.abc import Callable
from dataclasses import dataclass
import re
import sys
import time
from typing import TextIO


KEYBOARD_FLAGS = 11 # disambiguation, event types and all keys as escape codes
NEGOTIATION_SECONDS = 0.75
ESCAPE_SECONDS = 0.05
MAXIMUM_SEQUENCE_BYTES = 256
ARROW_KEYS = {"A": "up", "B": "down", "C": "right", "D": "left"}
SPECIAL_KEYS = {9: "tab", 10: "enter", 13: "enter", 27: "escape", 32: "space", 127: "backspace"}


@dataclass(frozen=True)
class KeyEvent:
    """
    Describe a key or focus event with the protocol modifier bitmask.

    Kinds are press, repeat, release and focus. Focus keys are focus_in/out.
    Modifier bits are shift=1, alt=2, control=4, super=8, hyper=16, meta=32,
    caps_lock=64 and num_lock=128. Letter keys are case-folded. Encoded events
    come from keyboard escape sequences; plain text cannot establish held state.
    """

    key: str
    kind: str = "press"
    modifiers: int = 0
    encoded: bool = False


class TerminalInput:
    """
    Negotiate keyboard capabilities and maintain explicitly reported key state.

    Call poll with a non-blocking byte reader, then apply each event immediately
    before dispatching it. Clear held state when application context changes.
    Legacy input never creates held keys because releases are unavailable.
    """

    def __init__(self, output: TextIO | None = None,
                 clock: Callable[[], float] = time.monotonic):
        self.output = sys.stdout if output is None else output
        self.clock = clock
        self.enhanced = False
        self.focused = True
        self.held: dict[str, KeyEvent] = {}
        self._buffer = bytearray()
        self._escape_since: float | None = None
        self._phase: str | None = None
        self._deadline = 0.0
        self._pushed = False
        self._reset_focus = False
        self._focus_pending = False
        self._active = False

    @property
    def mode(self) -> str:
        """
        Return a compact capability label suitable for a status line.
        """
        return "held" if self.enhanced else "detecting" if self._phase else "legacy"

    def _write(self, sequence: str) -> None:
        self.output.write(sequence)
        self.output.flush()

    def __enter__(self) -> "TerminalInput":
        if self._active:
            raise RuntimeError("Terminal input session is already active.")
        self._active = True
        self._phase = "query"
        self._focus_pending = True
        self._deadline = self.clock() + NEGOTIATION_SECONDS
        try:
            self._write("\x1b[?u\x1b[?1004$p")
        except BaseException:
            self.close()
            raise
        return self

    def __exit__(self, *exception_info) -> None:
        self.close()

    def close(self) -> None:
        """
        Restore negotiated terminal modes and discard pending input state.
        """
        sequence = ("\x1b[<u" if self._pushed else "") + ("\x1b[?1004l" if self._reset_focus else "")
        self._active = self._pushed = self._reset_focus = self._focus_pending = False
        self._phase = None
        self.enhanced = False
        self.focused = True
        self.clear()
        self._buffer.clear()
        self._escape_since = None
        if sequence:
            self._write(sequence)

    def clear(self) -> None:
        """
        Forget held keys; repeat events cannot reactivate cleared keys.
        """
        self.held.clear()

    def apply(self, event: KeyEvent) -> None:
        """
        Apply one event before the application handles its action.
        """
        if event.kind == "focus":
            self.focused = event.key == "focus_in"
            self.clear()
        elif event.kind == "release":
            self.held.pop(event.key, None)
        elif self.enhanced and self.focused and event.kind == "press" and event.encoded:
            self.held[event.key] = event

    def poll(self, read_byte: Callable[[], int]) -> list[KeyEvent]:
        """
        Read at most 4096 bytes; the reader returns -1 when no byte is ready.

        Values above 255, such as curses resize notifications, are ignored.
        """
        data = bytearray()
        for _ in range(4096):
            value = read_byte()
            if value == -1:
                break
            if 0 <= value <= 255:
                data.append(value)
        return self.feed(bytes(data))

    def feed(self, data: bytes) -> list[KeyEvent]:
        """
        Decode a byte fragment, retaining incomplete sequences between calls.

        An empty fragment advances negotiation and standalone Escape timeouts.
        Unknown CSI sequences are consumed without becoming game commands.
        """
        now = self.clock()
        if now >= self._deadline:
            self._focus_pending = False
            if self._phase:
                self._phase = None
                if self._pushed:
                    self._pushed = False
                    self._write("\x1b[<u")
                self.enhanced = False
                self.clear()
        self._buffer.extend(data)
        events = []
        while self._buffer:
            if self._buffer[0] != 27:
                byte = self._buffer.pop(0)
                if byte < 128:
                    if byte == 3:
                        events.append(KeyEvent("c", modifiers=4))
                    elif byte in SPECIAL_KEYS or byte >= 32:
                        events.append(KeyEvent(SPECIAL_KEYS.get(byte, chr(byte).casefold())))
                # Legacy non-ASCII text is not a key event.
                continue
            if self._escape_since is None:
                self._escape_since = now
            if len(self._buffer) == 1:
                if now - self._escape_since < ESCAPE_SECONDS:
                    break
                self._buffer.clear()
                self._escape_since = None
                events.append(KeyEvent("escape"))
                continue
            if self._buffer[1] not in (ord("["), ord("O")):
                # Consume legacy Alt+ASCII as a modified key, not Escape+key.
                byte = self._buffer[1]
                del self._buffer[:2]
                self._escape_since = None
                if 32 <= byte < 127:
                    events.append(KeyEvent(SPECIAL_KEYS.get(byte, chr(byte).casefold()), modifiers=2))
                continue
            end = next((index for index in range(2, len(self._buffer))
                        if 0x40 <= self._buffer[index] <= 0x7e), None)
            if end is None:
                if len(self._buffer) > MAXIMUM_SEQUENCE_BYTES:
                    self._buffer.clear()
                    self._escape_since = None
                break
            sequence = bytes(self._buffer[2:end + 1]).decode("ascii", errors="replace")
            del self._buffer[:end + 1]
            self._escape_since = None
            event = self._sequence(sequence) if len(sequence) <= MAXIMUM_SEQUENCE_BYTES else None
            if event is not None:
                events.append(event)
        return events

    def _sequence(self, sequence: str) -> KeyEvent | None:
        match = re.fullmatch(r"\?(\d+)u", sequence)
        if match:
            if self._phase == "query":
                self._phase = "confirm"
                self._pushed = True
                self._deadline = self.clock() + NEGOTIATION_SECONDS
                self._write(f"\x1b[>{KEYBOARD_FLAGS}u\x1b[?u")
            elif self._phase == "confirm":
                self.enhanced = int(match[1]) & KEYBOARD_FLAGS == KEYBOARD_FLAGS
                self._phase = None
                self.clear()
                if not self.enhanced:
                    self._pushed = False
                    self._write("\x1b[<u")
            return None
        match = re.fullmatch(r"\?1004;([0-4])\$y", sequence)
        if match:
            if self._focus_pending:
                self._focus_pending = False
                if match[1] == "2":
                    self._reset_focus = True
                    self._write("\x1b[?1004h")
            return None
        if sequence in ("I", "O"):
            return KeyEvent("focus_in" if sequence == "I" else "focus_out", "focus")
        match = re.fullmatch(r"([0-9:]*)(?:;([0-9:]+))?(?:;[0-9:]+)?([uABCDHF~])", sequence)
        if match is None:
            return None
        code, modifier_field, final = match.groups()
        modifiers = (modifier_field or "1").split(":")
        try:
            modifier_mask = int(modifiers[0] or "1") - 1
            event_type = int(modifiers[1]) if len(modifiers) > 1 else 1
            key_code = int(code.split(":")[0] or "1")
        except ValueError:
            return None
        if modifier_mask < 0 or event_type not in (1, 2, 3):
            return None
        if final == "u":
            if not 0 <= key_code <= 0x10ffff or 0xd800 <= key_code <= 0xdfff:
                return None
            key = SPECIAL_KEYS.get(key_code, chr(key_code).casefold())
        elif final in ARROW_KEYS:
            key = ARROW_KEYS[final]
        elif final in ("H", "F"):
            key = "home" if final == "H" else "end"
        else:
            key = {2: "insert", 3: "delete", 5: "page_up", 6: "page_down"}.get(key_code)
            if key is None:
                return None
        return KeyEvent(key, ("press", "repeat", "release")[event_type - 1], modifier_mask, encoded=True)
