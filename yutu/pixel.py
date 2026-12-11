"""
Present RGB framebuffers in resizable Pygame and VisPy windows.
"""

from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import dataclass
import importlib
import importlib.util
import os
import time

import numpy as np


@dataclass(frozen=True)
class WindowEvent:
    """
    Describe a normalised key, focus or close event from a graphical window.
    """

    kind: str
    key: str = ""
    pressed: bool = False
    modified: bool = False
    focused: bool = True


def fit_rectangle(frame_size: tuple[int, int], window_size: tuple[int, int]) -> tuple[int, int, int, int]:
    """
    Fit a frame without stretching, returning its centred display rectangle.
    """
    if min(*frame_size, *window_size) <= 0:
        raise ValueError("Frame and window dimensions must be positive.")
    scale = min(window_size[0] / frame_size[0], window_size[1] / frame_size[1])
    width, height = max(1, round(frame_size[0] * scale)), max(1, round(frame_size[1] * scale))
    return (window_size[0] - width) // 2, (window_size[1] - height) // 2, width, height


def _validate_frame(frame: np.ndarray) -> None:
    if frame.dtype != np.uint8 or frame.ndim != 3 or frame.shape[2] != 3 or min(frame.shape[:2]) <= 0:
        raise ValueError("A pixel frame must be a non-empty height × width × 3 uint8 RGB array.")


@contextmanager
def _pygame_position_hint(position: tuple[int, int] | None):
    """
    Apply SDL placement hints only during window creation, restoring prior values.
    """
    if position is None:
        yield
        return
    names = ("SDL_VIDEO_WINDOW_POS", "SDL_VIDEO_CENTERED")
    previous = {name: os.environ.get(name) for name in names}
    try:
        os.environ["SDL_VIDEO_WINDOW_POS"] = f"{position[0]},{position[1]}"
        os.environ.pop("SDL_VIDEO_CENTERED", None)
        yield
    finally:
        for name, value in previous.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value


class _FramebufferWindow:
    def run(self, frame: Callable[[float], np.ndarray], on_event: Callable[[WindowEvent], bool],
            frame_rate: int = 30) -> None:
        """
        Present timed frames until closing, releasing the window on every exit.
        """
        previous = time.perf_counter()
        try:
            if not 1 <= frame_rate <= 240:
                raise ValueError("Frame rate must be between 1 and 240 frames per second.")
            while True:
                started = time.perf_counter()
                for event in self.poll_events():
                    keep_running = on_event(event)
                    if event.kind == "close" or not keep_running:
                        return
                self.present(frame(started - previous))
                previous = started
                remaining = 1 / frame_rate - (time.perf_counter() - started)
                if remaining > 0:
                    time.sleep(remaining)
        finally:
            self.close()


class PygameFramebufferPresenter(_FramebufferWindow):
    """
    Display RGB pixels with nearest-neighbour scaling and native key events.
    """

    def __init__(self, size: tuple[int, int] = (960, 720), title: str = "yutu",
                 position: tuple[int, int] | None = None):
        import pygame

        fit_rectangle(size, size)
        self._pygame = pygame
        self._closed = False
        self.fullscreen = False
        self._window = None
        pygame.display.init()
        try:
            with _pygame_position_hint(position):
                self.display = pygame.display.set_mode(size, pygame.RESIZABLE)
            pygame.display.set_caption(title)
        except pygame.error as error:
            pygame.display.quit()
            raise RuntimeError(f"Could not open a Pygame window: {error}") from error

    def set_fullscreen(self, enabled: bool) -> None:
        """
        Change display mode through Pygame so the drawing surface stays valid.
        """
        from pygame._sdl2.video import Window

        if enabled == self.fullscreen:
            return
        pygame = self._pygame
        # SDL retains a raw pointer to this wrapper for Pygame window events.
        # Keep a Python reference until display shutdown to prevent use-after-free.
        window = self._window = Window.from_display_module()
        display_index = window.display_index
        if enabled:
            self._windowed_geometry = pygame.display.get_window_size(), window.position
            size, flags = (0, 0), pygame.FULLSCREEN
        else:
            size, _ = self._windowed_geometry
            flags = pygame.RESIZABLE
        try:
            # Let pygame.display manage its surface as the window changes mode.
            self.display = pygame.display.set_mode(size, flags, display=display_index)
            self._window = Window.from_display_module()
            if not enabled:
                self._window.position = self._windowed_geometry[1]
        except pygame.error as error:
            raise RuntimeError(f"Could not change Pygame fullscreen mode: {error}") from error
        self.fullscreen = enabled

    def poll_events(self) -> list[WindowEvent]:
        """
        Return normalised input without changing keyboard repeat settings.
        """
        pygame = self._pygame
        result = []
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                result.append(WindowEvent("close"))
            elif event.type in (pygame.WINDOWFOCUSLOST, pygame.WINDOWMINIMIZED):
                result.append(WindowEvent("focus", focused=False))
            elif event.type in (pygame.WINDOWFOCUSGAINED, pygame.WINDOWRESTORED):
                result.append(WindowEvent("focus", focused=True))
            elif event.type in (pygame.KEYDOWN, pygame.KEYUP):
                if getattr(event, "repeat", False):
                    continue
                key = pygame.key.name(event.key).lower()
                key = {"return": "enter", "keypad enter": "enter"}.get(key, key)
                modifiers = getattr(event, "mod", 0)
                if key == "c" and modifiers & pygame.KMOD_CTRL:
                    result.append(WindowEvent("close"))
                else:
                    result.append(WindowEvent("key", key, event.type == pygame.KEYDOWN,
                                              bool(modifiers & (pygame.KMOD_CTRL | pygame.KMOD_ALT | pygame.KMOD_GUI))))
        return result

    def present(self, frame: np.ndarray) -> None:
        """
        Display a frame with black margins where the window aspect differs.
        """
        _validate_frame(frame)
        pygame = self._pygame
        image = pygame.surfarray.make_surface(frame.transpose(1, 0, 2))
        x, y, width, height = fit_rectangle(image.get_size(), self.display.get_size())
        self.display.fill((0, 0, 0))
        self.display.blit(pygame.transform.scale(image, (width, height)), (x, y))
        pygame.display.flip()

    def close(self) -> None:
        """
        Release the display without shutting down separately-owned audio.
        """
        if not self._closed:
            self._pygame.display.quit()
            self._window = None
            self._closed = True


class VispyFramebufferPresenter(_FramebufferWindow):
    """
    Display an RGB texture through VisPy with a Qt window for focus reporting.
    """

    def __init__(self, size: tuple[int, int] = (960, 720), title: str = "yutu",
                 position: tuple[int, int] | None = None):
        from vispy import app, gloo

        fit_rectangle(size, size)
        binding = next((name for name in ("PyQt6", "PySide6", "PyQt5", "PySide2")
                        if importlib.util.find_spec(name) is not None), None)
        if binding is None:
            raise RuntimeError("VisPy windows require a Qt backend. Install one with: python3 -m pip install PyQt6")
        self._gloo = gloo
        self._closed = False
        self._events: list[WindowEvent] = []
        self._frame_size = (1, 1)
        self.canvas = None
        try:
            self.application = app.use_app(binding.lower())
            self.canvas = app.Canvas(size=size, title=title, position=position, keys=None, show=False)
            self.canvas.set_current()
            self._program = gloo.Program('''
                attribute vec2 position;
                attribute vec2 texcoord;
                varying vec2 uv;
                void main() { uv = texcoord; gl_Position = vec4(position, 0.0, 1.0); }
            ''', '''
                uniform sampler2D image;
                varying vec2 uv;
                void main() { gl_FragColor = texture2D(image, uv); }
            ''')
            self._program['position'] = np.array([[-1, -1], [1, -1], [-1, 1], [1, 1]], dtype=np.float32)
            self._program['texcoord'] = np.array([[0, 1], [1, 1], [0, 0], [1, 0]], dtype=np.float32)
            self._texture = gloo.Texture2D(np.zeros((1, 1, 3), dtype=np.uint8), interpolation='nearest')
            self._program['image'] = self._texture
            self.canvas.events.draw.connect(self._draw)
            self.canvas.events.key_press.connect(self._key_press)
            self.canvas.events.key_release.connect(self._key_release)
            self.canvas.events.close.connect(self._window_closed)
            self._install_focus_filter(binding)
            self.canvas.show()
        except Exception:
            self.close()
            raise

    def _install_focus_filter(self, binding: str) -> None:
        # VisPy has no portable focus event; isolate the Qt-specific bridge here.
        core = importlib.import_module(binding + '.QtCore')
        event_types = getattr(core.QEvent, 'Type', core.QEvent)
        pending = self._events

        class FocusFilter(core.QObject):
            def eventFilter(self, watched, event):
                if event.type() in (event_types.FocusOut, event_types.WindowDeactivate, event_types.Hide):
                    pending.append(WindowEvent("focus", focused=False))
                elif event.type() in (event_types.FocusIn, event_types.WindowActivate):
                    pending.append(WindowEvent("focus", focused=True))
                return False

        self._focus_filter = FocusFilter(self.canvas.native)
        self.canvas.native.installEventFilter(self._focus_filter)

    @property
    def fullscreen(self) -> bool:
        """
        Return whether the canvas is fullscreen.
        """
        return bool(self.canvas.fullscreen)

    def set_fullscreen(self, enabled: bool) -> None:
        """
        Request fullscreen on the current monitor, retaining window geometry.
        """
        if enabled == self.fullscreen:
            return
        if enabled:
            self._windowed_geometry = self.canvas.size, self.canvas.position
        self.canvas.fullscreen = enabled
        if not enabled:
            self.canvas.size, self.canvas.position = self._windowed_geometry

    def _key(self, event, pressed: bool) -> None:
        native = getattr(event, 'native', None)
        if native is not None and native.isAutoRepeat():
            return
        key = str(event.key.name).lower() if event.key is not None else event.text.lower()
        key = {"return": "enter", " ": "space"}.get(key, key)
        modifiers = {str(modifier.name).lower() for modifier in event.modifiers}
        if key == "c" and "control" in modifiers:
            self._events.append(WindowEvent("close"))
        else:
            self._events.append(WindowEvent("key", key, pressed,
                                            bool(modifiers & {"control", "alt", "meta"})))

    def _key_press(self, event) -> None:
        self._key(event, True)

    def _key_release(self, event) -> None:
        self._key(event, False)

    def _window_closed(self, event) -> None:
        self._closed = True
        self._events.append(WindowEvent("close"))

    def poll_events(self) -> list[WindowEvent]:
        """
        Process window events and return queued key, focus and close reports.
        """
        self.application.process_events()
        result, self._events[:] = self._events[:], []
        return result

    def _draw(self, event) -> None:
        width, height = self.canvas.physical_size
        if width <= 0 or height <= 0:
            return
        self._gloo.set_viewport(0, 0, width, height)
        self._gloo.clear(color=(0, 0, 0, 1))
        self._gloo.set_viewport(*fit_rectangle(self._frame_size, (width, height)))
        self._program.draw('triangle_strip')

    def present(self, frame: np.ndarray) -> None:
        """
        Upload RGB pixels without colour quantisation or Braille conversion.
        """
        _validate_frame(frame)
        self._frame_size = (frame.shape[1], frame.shape[0])
        self._texture.set_data(np.ascontiguousarray(frame))
        self.canvas.update()

    def close(self) -> None:
        """
        Close the canvas and release the associated graphics resources.
        """
        if not self._closed and self.canvas is not None:
            self.canvas.close()
        self._closed = True
