"""
Render bounded Braille frames and present point clouds through curses.
"""

from __future__ import annotations

import curses
import math
import shutil
import time
from typing import TYPE_CHECKING

import numpy as np

from .timing import FixedStepClock, REFERENCE_FRAME_RATE

if TYPE_CHECKING:
    from . import Projection


PIXEL_BITS = np.array(((1, 8), (2, 16), (4, 32), (64, 128)), dtype=np.uint8)
BRAILLE_CHARACTERS = np.array([chr(0x2800 + mask) for mask in range(256)])


class BrailleFramebuffer:
    """
    Store eight monochrome dots per cell and track rows requiring presentation.
    """

    def __init__(self, columns: int, rows: int):
        self.resize(columns, rows)

    def resize(self, columns: int, rows: int) -> None:
        """
        Allocate a blank framebuffer with positive integer character dimensions.
        """
        if not isinstance(columns, int) or not isinstance(rows, int) or columns < 1 or rows < 1:
            raise ValueError("Framebuffer dimensions must be positive integers.")
        self.columns = columns
        self.row_count = rows
        self.cells = np.zeros((rows, columns), dtype=np.uint8)
        self._pixels = np.zeros((rows * 4, columns * 2), dtype=np.uint8)
        self._presented_cells = np.zeros_like(self.cells)
        self._invalidated = True

    def draw_points(self, points: np.ndarray) -> None:
        """
        Replace the frame with finite, on-screen points, truncating pixel positions.

        Points require at least two columns. Multiple dots at the same character
        cell are combined, including repeated pixel positions.
        """
        points = np.asarray(points)
        if points.ndim != 2 or points.shape[1] < 2:
            raise ValueError("Screen points must be a two-dimensional array with x and y columns.")
        self.cells.fill(0)
        self._pixels.fill(0)
        visible = (
            np.isfinite(points[:, :2]).all(axis=1)
            & (points[:, 0] >= 0) & (points[:, 0] < self.columns * 2)
            & (points[:, 1] >= 0) & (points[:, 1] < self.row_count * 4)
        )
        x, y = points[visible, :2].astype(np.intp).T
        # Repeated indices are safe because every point writes the same occupancy.
        # Packing the bounded bitmap avoids a scatter-OR operation for every point.
        self._pixels[y, x] = 1
        for pixel_row in range(4):
            for pixel_column in range(2):
                np.bitwise_or(
                    self.cells,
                    self._pixels[pixel_row::4, pixel_column::2] * PIXEL_BITS[pixel_row, pixel_column],
                    out=self.cells,
                )

    def changed_rows(self) -> list[tuple[int, str]]:
        """
        Return complete changed rows, including blank cells that erase old dots.
        """
        indices = range(self.row_count) if self._invalidated else np.flatnonzero(
            np.any(self.cells != self._presented_cells, axis=1)
        )
        return [(int(row), "".join(BRAILLE_CHARACTERS[self.cells[row]].tolist())) for row in indices]

    def mark_presented(self) -> None:
        """
        Record the frame after successful terminal presentation.
        """
        np.copyto(self._presented_cells, self.cells)
        self._invalidated = False

    def frame(self) -> str:
        """
        Encode all cells as a fixed-size frame for export or inspection.
        """
        return "\n".join("".join(row) for row in BRAILLE_CHARACTERS[self.cells].tolist())


class Projection_TTY:
    """
    Present a point cloud with timed rotation, non-blocking input and resizing.
    """

    def __init__(self, projection: Projection, frame_rate: float = 50):
        if not math.isfinite(frame_rate) or frame_rate <= 0:
            raise ValueError("Frame rate must be finite and greater than zero.")
        self.projection = projection
        self.frame_rate = frame_rate
        self._render_revision = -1
        dimensions = shutil.get_terminal_size()
        self.canvas = BrailleFramebuffer(max(1, dimensions.columns - 1), max(1, dimensions.lines - 1))
        self.projection.configure(
            window_width=self.canvas.columns * 2,
            window_height=self.canvas.row_count * 4,
            field_of_view=40,
            viewer_distance=3,
        )

    def render_frame(self) -> list[tuple[int, str]]:
        """
        Rasterise visible points and return rows requiring a terminal update.
        """
        if self._render_revision != self.projection.frame_revision:
            self.canvas.draw_points(self.projection.projected_points[self.projection.visible_mask])
            self._render_revision = self.projection.frame_revision
        return self.canvas.changed_rows()

    def _resize(self, screen) -> None:
        rows, columns = screen.getmaxyx()
        columns, rows = max(1, columns - 1), max(1, rows - 1)
        if (columns, rows) != (self.canvas.columns, self.canvas.row_count):
            self.canvas.resize(columns, rows)
            self._render_revision = -1
            self.projection.configure(window_width=columns * 2, window_height=rows * 4)
            screen.erase()

    def _read_input(self, screen) -> bool:
        actions = {
            ord("w"): "rotate_x_positive", ord("s"): "rotate_x_negative",
            ord("a"): "rotate_y_positive", ord("d"): "rotate_y_negative",
            ord("q"): "rotate_z_positive", ord("e"): "rotate_z_negative",
            curses.KEY_UP: "move_z_positive", curses.KEY_DOWN: "move_z_negative",
            curses.KEY_RIGHT: "move_x_positive", curses.KEY_LEFT: "move_x_negative",
            ord("o"): "move_y_positive", ord("l"): "move_y_negative",
        }
        # Bound input work so a continuously filled input queue cannot stall drawing.
        for _ in range(256):
            key = screen.getch()
            if key == -1:
                break
            if key == 27:
                return False
            if key == ord(" "):
                self.projection.mode = (
                    "control_rigid_body_motions" if self.projection.mode == "rotate" else "rotate"
                )
            elif key in actions:
                self.projection.mode = "control_rigid_body_motions"
                # Basic terminals report key events without corresponding releases.
                self.projection.apply_controls((actions[key],), 1 / REFERENCE_FRAME_RATE)
        return True

    def _run(self, screen) -> None:
        screen.nodelay(True)
        screen.keypad(True)
        try:
            curses.curs_set(0)
        except curses.error:
            pass  # Some terminals cannot change cursor visibility.
        clock = FixedStepClock()
        previous_seconds = time.perf_counter()
        while True:
            frame_start_seconds = time.perf_counter()
            self._resize(screen)
            if not self._read_input(screen):
                return
            step_count = clock.advance(frame_start_seconds - previous_seconds)
            previous_seconds = frame_start_seconds
            for _ in range(step_count):
                self.projection.update(clock.step_seconds, project=False)
            self.projection._project()
            dimensions = screen.getmaxyx()
            if min(dimensions) < 2:
                time.sleep(1 / self.frame_rate)
                continue
            try:
                changed_rows = self.render_frame()
                for row, text in changed_rows:
                    screen.addstr(row, 0, text)
                if changed_rows:
                    screen.noutrefresh()
                    curses.doupdate()
                    self.canvas.mark_presented()
            except curses.error:
                if screen.getmaxyx() == dimensions:
                    raise
                self._resize(screen)
            remaining_seconds = 1 / self.frame_rate - (time.perf_counter() - frame_start_seconds)
            if remaining_seconds > 0:
                time.sleep(remaining_seconds)

    def run(self) -> None:
        """
        Run until Escape or interruption, restoring terminal state on every exit.
        """
        try:
            curses.wrapper(self._run)
        except KeyboardInterrupt:
            pass
