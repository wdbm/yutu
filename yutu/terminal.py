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
COLOUR_LOOKUP_LEVELS = 32
COLOUR_CUBE_LEVELS = (0, 95, 135, 175, 215, 255)


def _extended_colour_rgb(colour_id: int) -> tuple[int, int, int]:
    """
    Return the standard xterm 256-colour cube or greyscale entry as RGB.

    Curses colour_content can report repeated basic colours for these entries
    instead of the palette used by the terminal. Do not redefine terminal colours.
    """
    if 16 <= colour_id < 232:
        offset = colour_id - 16
        return (COLOUR_CUBE_LEVELS[offset // 36], COLOUR_CUBE_LEVELS[(offset // 6) % 6],
                COLOUR_CUBE_LEVELS[offset % 6])
    if 232 <= colour_id < 256:
        shade = 8 + (colour_id - 232) * 10
        return shade, shade, shade
    raise ValueError("Extended palette colour index must be between 16 and 255.")


def _build_colour_lookup(palette: np.ndarray) -> np.ndarray:
    """
    Map a bounded RGB grid to palette entries for constant-time frame colouring.
    """
    levels = np.rint(np.linspace(0, 255, COLOUR_LOOKUP_LEVELS)).astype(np.int32)
    colours = np.stack(np.meshgrid(levels, levels, levels, indexing="ij"), axis=-1).reshape(-1, 3)
    lookup = np.empty(len(colours), dtype=np.uint8)
    # Bound temporary distance arrays even on terminals with large palettes.
    for start in range(0, len(colours), 256):
        differences = colours[start:start + 256, None, :] - palette[None, :, :]
        lookup[start:start + 256] = np.argmin(np.sum(differences ** 2, axis=2), axis=1)
    return lookup.reshape((COLOUR_LOOKUP_LEVELS,) * 3)


class BrailleFramebuffer:
    """
    Store eight dots and an optional foreground RGB colour per character cell.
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
        self.cell_colours = np.zeros((rows, columns, 3), dtype=np.uint8)
        self._presented_colours = np.zeros_like(self.cell_colours)
        self._invalidated = True

    def draw_points(self, points: np.ndarray, colours: np.ndarray | None = None,
                    *, depths: np.ndarray | None = None, depth_test_enabled: bool = True) -> None:
        """
        Replace the frame with finite, on-screen points, truncating pixel positions.

        Points require at least two columns. Multiple dots at the same character
        cell are combined, including repeated pixel positions.
        Optional RGB colours have shape (point_count, 3), with finite values
        clipped to 0–255. Optional depths have shape (point_count,), are
        non-negative and increase away from the camera; infinity is background.
        With depth testing enabled, retain the nearest point at each dot, then
        average only dots at the nearest depth within each character. Equal-depth
        overlaps retain the first point. Dot occupancy is preserved.
        Without depths, or with depth_test_enabled=False, average all on-screen
        point colours, including points sharing a dot.
        """
        points = np.asarray(points)
        if points.ndim != 2 or points.shape[1] < 2:
            raise ValueError("Screen points must be a two-dimensional array with x and y columns.")
        if colours is not None:
            colours = np.asarray(colours, dtype=float)
            if colours.shape != (len(points), 3) or not np.isfinite(colours).all():
                raise ValueError("Point colours must contain three finite RGB values per point.")
            colours = np.clip(colours, 0, 255)
        if depths is not None:
            depths = np.asarray(depths, dtype=float)
            if depths.shape != (len(points),) or np.isnan(depths).any() or (depths < 0).any():
                raise ValueError("Point depths must contain one non-negative value per point; infinity is allowed.")
        self.cells.fill(0)
        self.cell_colours.fill(0)
        self._pixels.fill(0)
        visible = (
            np.isfinite(points[:, :2]).all(axis=1)
            & (points[:, 0] >= 0) & (points[:, 0] < self.columns * 2)
            & (points[:, 1] >= 0) & (points[:, 1] < self.row_count * 4)
        )
        x, y = points[visible, :2].astype(np.intp).T
        selected = np.flatnonzero(visible)
        if colours is not None and depths is not None and depth_test_enabled and len(x):
            dot_indices = y * (self.columns * 2) + x
            nearest_depths = np.full(self._pixels.size, np.inf)
            np.minimum.at(nearest_depths, dot_indices, depths[selected])
            nearest = depths[selected] == nearest_depths[dot_indices]
            # Resolve ties once so duplicate samples cannot bias cell colours.
            owners = np.full(self._pixels.size, len(points), dtype=np.intp)
            np.minimum.at(owners, dot_indices[nearest], selected[nearest])
            selected = owners[owners != len(points)]
            x, y = points[selected, :2].astype(np.intp).T
        if colours is not None and len(x):
            cell_indices = (y // 4) * self.columns + x // 2
            if depths is not None and depth_test_enabled:
                nearest_depths = np.full(self.cells.size, np.inf)
                np.minimum.at(nearest_depths, cell_indices, depths[selected])
                foreground = depths[selected] == nearest_depths[cell_indices]
                cell_indices = cell_indices[foreground]
                selected = selected[foreground]
            counts = np.bincount(cell_indices, minlength=self.cells.size)
            occupied = counts > 0
            cell_colours = self.cell_colours.reshape(-1, 3)
            visible_colours = colours[selected]
            for channel in range(3):
                totals = np.bincount(cell_indices, weights=visible_colours[:, channel], minlength=self.cells.size)
                cell_colours[occupied, channel] = np.rint(totals[occupied] / counts[occupied]).astype(np.uint8)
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
            | np.any(self.cell_colours != self._presented_colours, axis=(1, 2))
        )
        return [(int(row), "".join(BRAILLE_CHARACTERS[self.cells[row]].tolist())) for row in indices]

    def mark_presented(self) -> None:
        """
        Record the frame after successful terminal presentation.
        """
        np.copyto(self._presented_cells, self.cells)
        np.copyto(self._presented_colours, self.cell_colours)
        self._invalidated = False

    def invalidate(self) -> None:
        """
        Request a complete redraw after overlays or terminal state changes.
        """
        self._invalidated = True

    def frame(self) -> str:
        """
        Encode all cells as a fixed-size frame for export or inspection.
        """
        return "\n".join("".join(row) for row in BRAILLE_CHARACTERS[self.cells].tolist())


class BraillePresenter:
    """
    Present a Braille framebuffer through curses with optional palette colour.

    Call `initialise_colours` after entering curses, then `present` after drawing
    into `canvas`. The caller owns input, terminal resizing and frame timing.
    """

    def __init__(self, canvas: BrailleFramebuffer, colour_enabled: bool = True):
        self.canvas = canvas
        self.colour_enabled = colour_enabled
        self._colour_lookup = None
        self._colour_attributes = None

    @property
    def colour_available(self) -> bool:
        """
        Return whether terminal colour pairs have been prepared.
        """
        return self._colour_lookup is not None

    def initialise_colours(self) -> None:
        """
        Prepare terminal colours after curses initialisation.
        """
        self._initialise_colours()

    def toggle_colour(self) -> None:
        """
        Switch colour mode and invalidate the displayed frame.
        """
        self.colour_enabled = not self.colour_enabled
        self._initialise_colours()
        self.canvas._invalidated = True

    def present(self, screen) -> bool:
        """
        Draw changed rows and record the frame only after successful presentation.
        """
        changed_rows = self.canvas.changed_rows()
        for row, text in changed_rows:
            self._draw_row(screen, row, text)
        if changed_rows:
            screen.noutrefresh()
            curses.doupdate()
            self.canvas.mark_presented()
        return bool(changed_rows)

    def _initialise_colours(self) -> None:
        """
        Prepare fixed colour pairs, retaining monochrome output if unsupported.
        """
        if not self.colour_enabled or self._colour_lookup is not None:
            return
        try:
            curses.start_color()
            if not curses.has_colors():
                return
            # Python colour attributes support the first 256 pairs.
            pair_count = min(curses.COLOR_PAIRS, 256) - 1
            if pair_count < 8 or curses.COLORS < 8:
                return
            try:
                curses.use_default_colors()
                background = -1
            except curses.error:
                background = curses.COLOR_BLACK
            # Prefer the extended palette; basic entries can be theme-dependent.
            indices = range(16, 256) if curses.COLORS >= 256 and pair_count >= 240 else range(min(curses.COLORS, pair_count, 16))
            palette = []
            attributes = []
            for pair_id, colour_id in enumerate(indices, start=1):
                if colour_id >= 16:
                    palette.append(_extended_colour_rgb(colour_id))
                else:
                    palette.append(np.rint(np.asarray(curses.color_content(colour_id)) * (255 / 1000)))
                curses.init_pair(pair_id, colour_id, background)
                attributes.append(curses.color_pair(pair_id))
        except curses.error:
            return
        palette = np.asarray(palette, dtype=np.int32)
        self._colour_lookup = _build_colour_lookup(palette)
        self._colour_attributes = np.asarray(attributes)

    def _draw_row(self, screen, row: int, text: str) -> None:
        """
        Present a row as adjacent runs sharing a foreground colour.
        """
        if not self.colour_enabled or self._colour_lookup is None:
            screen.addstr(row, 0, text)
            return
        colours = (self.canvas.cell_colours[row].astype(np.uint16) * (COLOUR_LOOKUP_LEVELS - 1) + 127) // 255
        palette_indices = self._colour_lookup[colours[:, 0], colours[:, 1], colours[:, 2]]
        attributes = self._colour_attributes[palette_indices].copy()
        # Empty cells erase with the terminal's default attributes.
        attributes[self.canvas.cells[row] == 0] = 0
        boundaries = np.r_[0, np.flatnonzero(attributes[1:] != attributes[:-1]) + 1, len(text)]
        for start, end in zip(boundaries[:-1], boundaries[1:]):
            screen.addstr(row, int(start), text[start:end], int(attributes[start]))


class Projection_TTY(BraillePresenter):
    """
    Present a point cloud with timed rotation, non-blocking input and resizing.

    Colour is enabled by default and can be toggled with C. Unsupported terminals
    use monochrome output. Set `colour_enabled=False` to start in monochrome mode.
    Depth testing and nearest-surface cell colours are enabled by default. Toggle
    with B or set `depth_test_enabled=False` to average all projected colours.
    """

    def __init__(self, projection: Projection, frame_rate: float = 50, colour_enabled: bool = True,
                 depth_test_enabled: bool = True):
        if not math.isfinite(frame_rate) or frame_rate <= 0:
            raise ValueError("Frame rate must be finite and greater than zero.")
        self.projection = projection
        self.frame_rate = frame_rate
        self._render_colour_enabled = None
        self.depth_test_enabled = depth_test_enabled
        self._render_depth_test_enabled = None
        self._render_revision = -1
        dimensions = shutil.get_terminal_size()
        canvas = BrailleFramebuffer(max(1, dimensions.columns - 1), max(1, dimensions.lines - 1))
        super().__init__(canvas, colour_enabled=colour_enabled)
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
        if (self._render_revision != self.projection.frame_revision
                or self._render_colour_enabled != self.colour_enabled
                or self._render_depth_test_enabled != self.depth_test_enabled):
            if self._render_colour_enabled != self.colour_enabled:
                self.canvas._invalidated = True
            visible = self.projection.visible_mask
            colours = self.projection.colours[visible] if self.colour_enabled else None
            self.canvas.draw_points(self.projection.projected_points[visible], colours=colours,
                                    depths=self.projection.depths[visible], depth_test_enabled=self.depth_test_enabled)
            self._render_revision = self.projection.frame_revision
            self._render_colour_enabled = self.colour_enabled
            self._render_depth_test_enabled = self.depth_test_enabled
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
            if key == ord("c"):
                self.colour_enabled = not self.colour_enabled
                self._initialise_colours()
                self.canvas._invalidated = True
            elif key in (ord("b"), ord("B")):
                self.depth_test_enabled = not self.depth_test_enabled
            elif key == ord(" "):
                self.projection.mode = (
                    "control_rigid_body_motions" if self.projection.mode == "rotate" else "rotate"
                )
            elif key in actions:
                self.projection.mode = "control_rigid_body_motions"
                # Basic terminals report key events without corresponding releases.
                self.projection.apply_controls((actions[key],), 1 / REFERENCE_FRAME_RATE)
        return True

    def _run(self, screen) -> None:
        self._initialise_colours()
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
                    self._draw_row(screen, row, text)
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
