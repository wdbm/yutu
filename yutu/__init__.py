#!/usr/bin/env python3

"""
################################################################################
#                                                                              #
# yutu                                                                         #
#                                                                              #
################################################################################
#                                                                              #
# LICENCE INFORMATION                                                          #
#                                                                              #
# This program provides point cloud visualisations and manipulations.          #
#                                                                              #
# copyright (C) 2015 William Breaden Madden                                    #
#                                                                              #
# This software is released under the terms of the GNU General Public License  #
# version 3 (GPLv3).                                                           #
#                                                                              #
# This program is free software: you can redistribute it and/or modify it      #
# under the terms of the GNU General Public License as published by the Free   #
# Software Foundation, either version 3 of the License, or (at your option)    #
# any later version.                                                           #
#                                                                              #
# This program is distributed in the hope that it will be useful, but WITHOUT  #
# ANY WARRANTY; without even the implied warranty of MERCHANTABILITY or        #
# FITNESS FOR A PARTICULAR PURPOSE. See the GNU General Public License for     #
# more details.                                                                #
#                                                                              #
# For a copy of the GNU General Public License, see                            #
# <http://www.gnu.org/licenses/>.                                              #
#                                                                              #
################################################################################
"""

from collections import defaultdict
from collections.abc import Iterable
import math
import os
import shutil

import numpy as np
import pandas as pd
import pygame
import vispy.scene
from vispy.scene import visuals

from .terminal import BrailleFramebuffer, BraillePresenter, Projection_TTY
from .terminal_input import KeyEvent, TerminalInput
from .timing import FixedStepClock, REFERENCE_FRAME_RATE
from .pixel import PygameFramebufferPresenter, VispyFramebufferPresenter, WindowEvent

name        = "yutu"
__version__ = "2026-12-11T2234Z"

def radians(degrees):
    return(degrees * math.pi / 180)

def Cos(angle_in_degrees):
    return(math.cos(radians(angle_in_degrees)))

def Sin(angle_in_degrees):
    return(math.sin(radians(angle_in_degrees)))

def clamp(x): 
    return(max(0, min(x, 255)))

def RGB_to_HEX(RGB_tuple):
    """
    Return a HEX string given an RGB tuple.
    """
    r = RGB_tuple[0]
    g = RGB_tuple[1]
    b = RGB_tuple[2]
    return("#{0:02x}{1:02x}{2:02x}".format(int(clamp(r)), int(clamp(g)), int(clamp(b))))

def HEX_to_RGB(HEX_string):
    """
    Return an RGB tuple given a HEX string.
    """
    HEX = HEX_string.lstrip('#')
    HEX_length = len(HEX)
    return tuple(
               int(HEX[i:i + int(HEX_length / 3)], 16) for i in range(
                   0,
                   HEX_length,
                   int(HEX_length / 3)
               )
           )

def terminal_dimensions():
    dimensions = shutil.get_terminal_size()
    return dimensions.columns, dimensions.lines

class TextRectException(ValueError):
    """
    Indicate that text cannot be laid out within the requested rectangle.
    """

def text_box(
    text             = None,
    font             = None,            # pygame.Font
    rect             = None,            # pygame.Rect
    text_color       = (255, 255, 255), # RGB tuple
    background_color = (0, 0, 0),       # RGB tuple
    justification    = 0                # 0 (default): left, 1: center, 2: right
    ):
    """
    Return a surface containing specified text, anti-aliased and reformatted to
    fit within the specified rectangle, wrapping as necessary.
    """
    if justification not in (0, 1, 2):
        raise TextRectException("Justification must be 0 (left), 1 (centre) or 2 (right).")
    final_lines = []
    requested_lines = text.splitlines()
    # Create a series of lines to fit in the specified rectangle.
    for requested_line in requested_lines:
        if font.size(requested_line)[0] > rect.width:
            words = requested_line.split()
            # If any of the words are too long to fit, return.
            for word in words:
                if font.size(word)[0] > rect.width:
                    # Raise an exception if the word is too long to fit in the
                    # specified rectangle.
                    raise TextRectException(f"Word {word!r} exceeds the text-box width.")
            # Start a new line.
            accumulated_line = ""
            for word in words:
                test_line = f"{accumulated_line} {word}" if accumulated_line else word
                if font.size(test_line)[0] <= rect.width:
                    accumulated_line = test_line
                else:
                    final_lines.append(accumulated_line)
                    accumulated_line = word
            final_lines.append(accumulated_line)
        else:
            final_lines.append(requested_line)
    # Attempt to write the text to the surface.
    surface = pygame.Surface(rect.size)
    surface.fill(background_color)
    accumulated_height = 0
    for line in final_lines:
        if accumulated_height + font.size(line)[1] > rect.height:
            # Raise an exception if the wrapped text is too tall to fit in the
            # specified rectangle.
            raise TextRectException("Wrapped text exceeds the text-box height.")
        if line != "":
            temporary_surface = font.render(line, 1, text_color)
            if justification == 0:
                surface.blit(
                    temporary_surface,
                    (0, accumulated_height)
                )
            elif justification == 1:
                surface.blit(
                    temporary_surface,
                    ((rect.width - temporary_surface.get_width()) / 2,
                    accumulated_height)
                )
            elif justification == 2:
                surface.blit(
                    temporary_surface,
                    (rect.width - temporary_surface.get_width(),
                    accumulated_height)
                )
        accumulated_height += font.size(line)[1]
    return(surface)

def geometry_status_text_box(
    angle_x        = None,
    angle_y        = None,
    angle_z        = None,
    displacement_x = None,
    displacement_y = None,
    displacement_z = None,
    font           = None,
    x1             = 0,
    y1             = 0,
    x2             = 300,
    y2             = 127
    ):
    _geometry_status = "angles:         x: {angle_x}\n"        +\
                       "                y: {angle_y}\n"        +\
                       "                z: {angle_z}\n\n"      +\
                       "displacement:   x: {displacement_x}\n" +\
                       "                y: {displacement_y}\n" +\
                       "                z: {displacement_z}\n"
    geometry_status = _geometry_status.format(
        angle_x            = angle_x,
        angle_y            = angle_y,
        angle_z            = angle_z,
        displacement_x     = displacement_x,
        displacement_y     = displacement_y,
        displacement_z     = displacement_z
    )
    rect = pygame.Rect((x1, y1, x2, y2))
    geometry_status_text_box = text_box(
        text             = geometry_status,
        font             = font,
        rect             = rect,
        text_color       = (255, 255, 255),
        background_color = (0, 85, 160),
        justification    = 0
        )
    return(geometry_status_text_box)

def load_yutu_file(
    filepath   = None,
    percentage = None,
    s          = 1
    ):
    """
    Load from a plaintext delimited file with fields x, y, z, r, g, b, s. The
    coordinates (x, y, z) are required and the colours (r, g, b) and the sizes
    (s) are optional. Return the data as a pandas DataFrame.

    If specified, percentage must be greater than 0 and at most 100. Rows are
    selected at a regular interval approximating the requested percentage.
    """
    if percentage is not None and not 0 < percentage <= 100:
        raise ValueError("Percentage must be greater than 0 and at most 100.")
    df = pd.read_csv(filepath, sep = r"\s*,\s*", engine = "python")
    if percentage is not None:
        df = df.iloc[::int(100 / percentage)].copy()
    df = tidy(df, s = s)
    return df

def tidy(
    df,
    s = 1
    ):
    """
    Fill optional point attributes and validate required coordinate columns.

    Update and return the supplied DataFrame, including empty point clouds.
    """
    if not isinstance(df, pd.DataFrame):
        raise TypeError("Point data must be a pandas DataFrame.")
    missing_columns = [column for column in ("x", "y", "z") if column not in df]
    if missing_columns:
        raise ValueError(f"Missing coordinate columns: {', '.join(missing_columns)}.")
    for column, default in (("s", s), ("r", 255), ("g", 255), ("b", 255)):
        df[column] = df[column].fillna(default) if column in df else default
    df["hexcolor"] = [
        RGB_to_HEX(colour) for colour in df[["r", "g", "b"]].itertuples(index=False, name=None)
    ]
    return df

def rotate_point(
    x       = 0,
    y       = 0,
    z       = 0,
    angle_x = 0,
    angle_y = 0,
    angle_z = 0
    ):
    # rotation around x-axis
    xx  = x
    yx  = y    * Cos(angle_x) - z   * Sin(angle_x)
    zx  = y    * Sin(angle_x) + z   * Cos(angle_x)
    # rotation around y-axis
    xyx = zx   * Sin(angle_y) + xx  * Cos(angle_y)
    yyx = yx
    zyx = zx   * Cos(angle_y) - xx  * Sin(angle_y)
    # rotation around z-axis
    xzyx = xyx * Cos(angle_z) - yyx * Sin(angle_z)
    yzyx = xyx * Sin(angle_z) + yyx * Cos(angle_z)
    zzyx = zyx
    return (xzyx, yzyx, zzyx)

def project_point(
    x               = 0,
    y               = 0,
    z               = 0,
    window_width    = None,
    window_height   = None,
    field_of_view   = None,
    viewer_distance = None,
    near_plane      = 0.01,
    far_plane       = None
    ):
    """
    Project a point, returning NaN screen coordinates outside the depth interval.
    """
    if not math.isfinite(near_plane) or near_plane <= 0:
        raise ValueError("Near plane must be finite and greater than zero.")
    if far_plane is not None and (not math.isfinite(far_plane) or far_plane <= near_plane):
        raise ValueError("Far plane must be finite and greater than the near plane, or None.")
    viewer_distance = float(viewer_distance)
    depth = viewer_distance + z
    if not math.isfinite(depth) or depth < near_plane or (far_plane is not None and depth > far_plane):
        return (math.nan, math.nan, 1)
    factor = field_of_view / depth
    x =  x * factor + window_width / 2
    y = -y * factor + window_height / 2
    return (x, y, 1)

class Canvas_TTY(object):
    """
    Create a terminal pixel surface in which Unicode Braille characters are used
    to draw pixels. Unicode Braille characters are a 4 by 2 matrix that can be
    used as a sub-matrix for each character in a terminal, so assuming the
    initial resolution of the terminal to be defined by one pixel corresponding
    to one character, using Unicode Braille characters effectively raises the
    resolution of a terminal by a factor of 8.

    Braille pattern dots:
       ,___,
       |1 4|
       |2 5|
       |3 6|
       |7 8|
       `````
    """
    def __init__(self, carriage_return = os.linesep):
        super(Canvas_TTY, self).__init__()
        self.clear()
        self.carriage_return = carriage_return
        self.pixel_map = ((0x01, 0x08),
                          (0x02, 0x10),
                          (0x04, 0x20),
                          (0x40, 0x80))
        # Braille Unicode characters start at 0x2800.
        self.braille_character_offset = 0x2800

    def Braille_coordinates(self, x, y):
        """
        Convert coordinates (x, y) to Unicode Braille (columns, rows).
        """
        return round(x) // 2, round(y) // 4

    def clear(self):
        """
        Clear all pixels.
        """
        self.characters = defaultdict(lambda: defaultdict(int))

    def set(self, x, y):
        """
        Set a pixel at coordinate (x, y).
        """
        x, y = round(x), round(y)
        column, row = self.Braille_coordinates(x, y)
        self.characters[row][column] |= self.pixel_map[y % 4][x % 2]

    def unset(self, x, y):
        """
        Unset a pixel at coordinate (x, y).
        """
        x, y = round(x), round(y)
        column, row = self.Braille_coordinates(x, y)
        self.characters[row][column] &= ~self.pixel_map[y % 4][x % 2]

    def toggle(self, x, y):
        """
        Toggle a pixel at coordinate (x, y).
        """
        x, y = round(x), round(y)
        column, row = self.Braille_coordinates(x, y)
        if self.characters[row][column] & self.pixel_map[y % 4][x % 2]:
            self.unset(x, y)
        else:
            self.set(x, y)

    def set_text(self, x, y, text):
        """
        Set text at coordinate (x, y).
        """
        column, row = self.Braille_coordinates(x, y)
        for index, character in enumerate(text):
            self.characters[row][column + index] = character

    def get(self, x, y):
        """
        Get the state of a pixel at coordinate (x, y).
        """
        x, y = round(x), round(y)
        dot_index = self.pixel_map[y % 4][x % 2]
        column, row = self.Braille_coordinates(x, y)
        character = self.characters.get(row, {}).get(column)
        if not character:
            return False
        if type(character) != int:
            return True
        return bool(character & dot_index)

    def rows(
        self,
        min_x = None, # minimum x coordinate of canvas
        min_y = None, # minimum y coordinate of canvas
        max_x = None, # maximum x coordinate of canvas
        max_y = None  # maximum y coordinate of canvas
        ):
        """
        Return a list of the current canvas object rows.
        """
        if not self.characters.keys():
            return []
        min_row    = int(min_y       / 4) if min_y != None else min(self.characters.keys())
        max_row    = int((max_y - 1) / 4) if max_y != None else max(self.characters.keys())
        min_column = int(min_x       / 2) if min_x != None else min(min(x.keys()) for x in self.characters.values())
        max_column = int((max_x - 1) / 2) if max_x != None else max(max(x.keys()) for x in self.characters.values())
        result = []
        for row_number in range(min_row, max_row + 1):
            if not row_number in self.characters:
                result.append("")
                continue
            max_column = int((max_x - 1) / 2) if max_x != None else max(self.characters[row_number].keys())
            row = []
            for x in range(min_column, max_column + 1):
                character = self.characters[row_number].get(x)
                if not character:
                    row.append(chr(self.braille_character_offset))
                elif type(character) != int:
                    row.append(character)
                else:
                    row.append(chr(self.braille_character_offset + character))
            result.append("".join(row))
        return result

    def frame(
        self,
        min_x = None, # minimum x coordinate of canvas
        min_y = None, # minimum y coordinate of canvas
        max_x = None, # maximum x coordinate of canvas
        max_y = None  # maximum y coordinate of canvas
        ):
        """
        Return a string representation of canvas pixels.
        """
        ret = self.carriage_return.join(self.rows(min_x, min_y, max_x, max_y))
        return ret

    @staticmethod
    def line(x1, y1, x2, y2):
        """
        Yield the coordinates of the line from (x1, y1) to (x2, y2).
        """
        x1 = round(x1)
        y1 = round(y1)
        x2 = round(x2)
        y2 = round(y2)
        x_difference = max(x1, x2) - min(x1, x2)
        y_difference = max(y1, y2) - min(y1, y2)
        x_direction  = 1 if x1 <= x2 else -1
        y_direction  = 1 if y1 <= y2 else -1
        r = max(x_difference, y_difference)
        for n in range(r + 1):
            x = x1
            y = y1
            if y_difference: y += (float(n) * y_difference) / r * y_direction
            if x_difference: x += (float(n) * x_difference) / r * x_direction
            yield (x, y)
    
    @staticmethod
    def polygon(
        center_x = 0,
        center_y = 0,
        sides    = 4,
        radius   = 4
        ):
        """
        Yield the coordinates of the lines of a polygon with specified centre
        coordinates, number of sides and radius.
        """
        degree = float(360) / sides
        for n in range(sides):
            a  = n * degree
            b  = (n + 1) * degree
            x1 = (center_x + math.cos(math.radians(a))) * (radius + 1) / 2
            y1 = (center_y + math.sin(math.radians(a))) * (radius + 1) / 2
            x2 = (center_x + math.cos(math.radians(b))) * (radius + 1) / 2
            y2 = (center_y + math.sin(math.radians(b))) * (radius + 1) / 2
            for x, y in Canvas_TTY.line(x1, y1, x2, y2):
                yield x, y

class Projection:
    """
    Transform cached numeric point data and expose DataFrame output.
    """

    _defaults = {
        "mode": "rotate",
        "window_width": 1280,
        "window_height": 960,
        "field_of_view": 256,
        "viewer_distance": 4,
        "near_plane": 0.01,
        "far_plane": None,
        "angle_change_rate": 2,
        "displacement_change_rate": 0.2,
        "angle_x": 0, "angle_y": 0, "angle_z": 0,
        "displacement_x": 0, "displacement_y": 0, "displacement_z": 0,
    }
    _control_changes = {
        "rotate_x_positive": ("angle_x", 1), "rotate_x_negative": ("angle_x", -1),
        "rotate_y_positive": ("angle_y", 1), "rotate_y_negative": ("angle_y", -1),
        "rotate_z_positive": ("angle_z", 1), "rotate_z_negative": ("angle_z", -1),
        "move_x_positive": ("displacement_x", 1), "move_x_negative": ("displacement_x", -1),
        "move_y_positive": ("displacement_y", 1), "move_y_negative": ("displacement_y", -1),
        "move_z_positive": ("displacement_z", 1), "move_z_negative": ("displacement_z", -1),
    }

    def __init__(self, df: pd.DataFrame = None, s: float = 1):
        self.__dict__.update(self._defaults)
        self._default_size = s
        self._df = df
        self.frame_revision = 0
        self.refresh_data()

    @property
    def df(self) -> pd.DataFrame:
        """
        Return point data with lazily generated `prime` and `project` tuple
        columns. Read this property again after updates to refresh the tuple
        columns. Clipped points have NaN screen coordinates; `visible_mask`
        selects points whose centres are within both the depth interval and
        viewport.
        """
        self._project()
        if self._dataframe_dirty:
            for column, values in (("prime", self.transformed_points), ("project", self.projected_points)):
                self._df[column] = pd.Series(list(map(tuple, values)), index=self._df.index, dtype=object)
            self._dataframe_dirty = False
        return self._df

    @df.setter
    def df(self, value: pd.DataFrame) -> None:
        previous = self._df
        self._df = value
        try:
            self.refresh_data()
        except (TypeError, ValueError):
            self._df = previous
            raise

    def refresh_data(self) -> None:
        """
        Validate source columns and rebuild runtime arrays after point-data
        edits.
        """
        data = tidy(self._df, s=self._default_size)
        positions = data[["x", "y", "z"]].to_numpy(dtype=float, copy=True)
        colours = data[["r", "g", "b"]].to_numpy(dtype=float)
        sizes = data["s"].to_numpy(dtype=float, copy=True)
        if not np.isfinite(positions).all():
            raise ValueError("Point coordinates must be finite numbers.")
        if not np.isfinite(colours).all():
            raise ValueError("Point colours must be finite numbers.")
        if not np.isfinite(sizes).all() or np.any(sizes < 0):
            raise ValueError("Point sizes must be finite and non-negative.")
        self.positions = np.ascontiguousarray(positions)
        self.colours = np.clip(colours, 0, 255).astype(np.uint8)
        self.sizes = sizes
        self.transformed_points = np.empty_like(self.positions)
        self.projected_points = np.empty_like(self.positions)
        self.depths = np.empty(len(positions))
        self._scales = np.empty(len(positions))
        self.depth_visible_mask = np.empty(len(positions), dtype=bool)
        self.visible_mask = np.empty(len(positions), dtype=bool)
        self._projection_state = None
        self._dataframe_dirty = True
        self._project()

    def configure(self, **kwargs) -> None:
        """
        Apply specified settings, preserving other settings and validating
        changes.
        """
        unknown = set(kwargs) - self._defaults.keys()
        if unknown:
            raise TypeError(f"Unknown projection settings: {', '.join(sorted(unknown))}.")
        previous = {key: getattr(self, key) for key in kwargs}
        self.__dict__.update(kwargs)
        try:
            self._validate_settings()
        except (TypeError, ValueError):
            self.__dict__.update(previous)
            raise
        self._project()

    def _validate_settings(self) -> None:
        for key in self._defaults:
            if key in ("mode", "far_plane"):
                continue
            if not math.isfinite(getattr(self, key)):
                raise ValueError(f"Projection setting {key} must be finite.")
        for key in ("window_width", "window_height", "field_of_view", "near_plane"):
            if getattr(self, key) <= 0:
                raise ValueError(f"Projection setting {key} must be greater than zero.")
        if self.far_plane is not None and (
            not math.isfinite(self.far_plane) or self.far_plane <= self.near_plane
        ):
            raise ValueError("Far plane must be finite and greater than the near plane, or None.")

    def _project(self) -> None:
        state = tuple(getattr(self, key) for key in self._defaults)
        if state == self._projection_state:
            return
        self._validate_settings()
        sin_x, sin_y, sin_z = np.sin(np.radians((self.angle_x, self.angle_y, self.angle_z)))
        cos_x, cos_y, cos_z = np.cos(np.radians((self.angle_x, self.angle_y, self.angle_z)))
        x, y, z = self.positions.T
        rotated_y = y * cos_x - z * sin_x
        rotated_z = y * sin_x + z * cos_x
        rotated_x = rotated_z * sin_y + x * cos_y
        transformed = self.transformed_points
        transformed[:, 0] = rotated_x * cos_z - rotated_y * sin_z + self.displacement_x
        transformed[:, 1] = rotated_x * sin_z + rotated_y * cos_z + self.displacement_y
        transformed[:, 2] = rotated_z * cos_y - x * sin_y + self.displacement_z
        np.add(transformed[:, 2], self.viewer_distance, out=self.depths)
        self.depth_visible_mask[:] = np.isfinite(self.depths) & (self.depths >= self.near_plane)
        if self.far_plane is not None:
            self.depth_visible_mask &= self.depths <= self.far_plane
        self._scales.fill(0)
        np.divide(self.field_of_view, self.depths, out=self._scales, where=self.depth_visible_mask)
        self.projected_points[:, 0] = transformed[:, 0] * self._scales + self.window_width / 2
        self.projected_points[:, 1] = -transformed[:, 1] * self._scales + self.window_height / 2
        self.projected_points[:, 2] = 1
        self.projected_points[~self.depth_visible_mask, :2] = np.nan
        screen_x, screen_y = self.projected_points[:, :2].T
        self.visible_mask[:] = (
            self.depth_visible_mask
            & (screen_x >= 0) & (screen_x < self.window_width)
            & (screen_y >= 0) & (screen_y < self.window_height)
        )
        self._dataframe_dirty = True
        self._projection_state = state
        self.frame_revision += 1

    def update(self, elapsed_seconds: float = 1 / REFERENCE_FRAME_RATE, *, project: bool = True) -> None:
        """
        Advance motion by elapsed time, optionally deferring projection until
        drawing. Change rates specify the movement over 1/50 second. The default
        duration advances one such interval; renderers supply fixed simulation
        durations.
        """
        if not math.isfinite(elapsed_seconds) or elapsed_seconds < 0:
            raise ValueError("Elapsed time must be finite and non-negative.")
        if self.mode == "rotate":
            angle_change = self.angle_change_rate * REFERENCE_FRAME_RATE * elapsed_seconds
            self.angle_x += angle_change
            self.angle_y += angle_change
            self.angle_z += angle_change
        if project:
            self._project()

    def apply_controls(self, actions: Iterable[str], elapsed_seconds: float) -> None:
        """
        Apply named movement actions over elapsed time without projecting
        points.
        """
        if not math.isfinite(elapsed_seconds) or elapsed_seconds < 0:
            raise ValueError("Elapsed time must be finite and non-negative.")
        changes = []
        for action in actions:
            if action not in self._control_changes:
                raise ValueError(f"Unknown movement action: {action}.")
            attribute, direction = self._control_changes[action]
            rate = self.angle_change_rate if attribute.startswith("angle_") else self.displacement_change_rate
            changes.append((attribute, direction * rate * REFERENCE_FRAME_RATE * elapsed_seconds))
        for attribute, change in changes:
            setattr(self, attribute, getattr(self, attribute) + change)


class Projection_Pygame(object):
    def __init__(
        self,
        projection           = None,
        caption              = "PyGame canvas",
        geometry_status      = False
        ):
        self.projection      = projection
        self.caption         = caption
        self.geometry_status = geometry_status
        self.projection.configure(
            window_width    = 1280,
            window_height   = 960,
            field_of_view   = 256,
            viewer_distance = 4
        )
        pygame.init()
        self.display         = pygame.display.set_mode((projection.window_width, projection.window_height))
        self.frame_rate      = 50
        self.clock           = pygame.time.Clock()
        self.font            = pygame.font.SysFont("monospace", 15)
        pygame.display.set_caption(self.caption)
        pygame.key.set_repeat(10, 10)
    def draw_frame(self) -> None:
        """
        Draw visible points using cached numeric colours and point sizes.
        """
        self.display.fill((0, 0, 0))
        projection = self.projection
        screen_x, screen_y = projection.projected_points[:, :2].T
        # A square can overlap the viewport even when its origin is off-screen.
        visible = (
            projection.depth_visible_mask & (projection.sizes > 0)
            & (screen_x < projection.window_width) & (screen_x + projection.sizes > 0)
            & (screen_y < projection.window_height) & (screen_y + projection.sizes > 0)
        )
        for point, colour, size in zip(
            projection.projected_points[visible], projection.colours[visible], projection.sizes[visible]
        ):
            self.display.fill(colour, (int(point[0]), int(point[1]), size, size))
        if self.geometry_status:
            self.display.blit(
                geometry_status_text_box(
                    angle_x=projection.angle_x,
                    angle_y=projection.angle_y,
                    angle_z=projection.angle_z,
                    displacement_x=projection.displacement_x,
                    displacement_y=projection.displacement_y,
                    displacement_z=projection.displacement_z,
                    font=self.font,
                ),
                (0, 0),
            )

    def run(self) -> None:
        """
        Run timed simulation and rendering, releasing the display on exit.
        """
        controls = {
            pygame.K_w: "rotate_x_positive", pygame.K_s: "rotate_x_negative",
            pygame.K_a: "rotate_y_positive", pygame.K_d: "rotate_y_negative",
            pygame.K_q: "rotate_z_positive", pygame.K_e: "rotate_z_negative",
            pygame.K_UP: "move_z_positive", pygame.K_DOWN: "move_z_negative",
            pygame.K_RIGHT: "move_x_positive", pygame.K_LEFT: "move_x_negative",
            pygame.K_o: "move_y_positive", pygame.K_l: "move_y_negative",
        }
        simulation_clock = FixedStepClock()
        try:
            while True:
                elapsed_seconds = self.clock.tick(self.frame_rate) / 1000
                for event in pygame.event.get():
                    if event.type == pygame.QUIT or (
                        event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE
                    ):
                        return
                    if event.type == pygame.KEYDOWN and event.key == pygame.K_SPACE:
                        self.projection.mode = (
                            "control_rigid_body_motions" if self.projection.mode == "rotate" else "rotate"
                        )
                    if event.type == pygame.KEYDOWN and event.key == pygame.K_F11:
                        pygame.display.toggle_fullscreen()
                keys = pygame.key.get_pressed()
                actions = [action for key, action in controls.items() if keys[key]]
                for _ in range(simulation_clock.advance(elapsed_seconds)):
                    if self.projection.mode == "control_rigid_body_motions":
                        self.projection.apply_controls(actions, simulation_clock.step_seconds)
                    self.projection.update(simulation_clock.step_seconds, project=False)
                self.projection._project()
                self.draw_frame()
                pygame.display.flip()
        finally:
            pygame.quit()


class Projection_VisPy(object):
    def __init__(
        self,
        df          = None,
        s_factor    = 3,
        camera_type = "fly"
        ):
        self.df       = tidy(df)
        self.s_factor = s_factor
        self.canvas   = vispy.scene.SceneCanvas(
            keys = "interactive",
            show = True
        )
        self.view = self.canvas.central_widget.add_view()
        #self.axis = visuals.XYZAxis(parent = self.view.scene)
        self.scatter = visuals.Markers()
        self.scatter.set_data(
            self.df[["x", "y", "z"]].to_numpy(dtype=float),
            edge_color = None,
            face_color = self.df[["r", "g", "b"]].to_numpy(dtype=float) / 255,
            size       = self.df["s"].to_numpy(dtype=float) * self.s_factor
        )
        self.view.add(self.scatter)
        self.view.camera = camera_type
    def run(self):
        vispy.app.run()
