#!/usr/bin/env python3

from pathlib import Path

import yutu


POINT_PERCENTAGE = 10
COLOUR_ENABLED = True
DEPTH_TEST_ENABLED = True


def main() -> None:
    """
    Display a rotating colour sample of scan000 using terminal Braille characters.
    """
    data_path = Path(__file__).resolve().with_name("scan000.3d")
    data = yutu.load_yutu_file(filepath=data_path, percentage=POINT_PERCENTAGE)

    # Fit the scan to the cube example's viewing scale without changing its shape.
    coordinates = data[["x", "y", "z"]]
    lower = coordinates.min()
    upper = coordinates.max()
    data[["x", "y", "z"]] = (coordinates - (lower + upper) / 2) * (2 / (upper - lower).max())

    projection = yutu.Projection(df=data)
    # Set COLOUR_ENABLED to False for monochrome output, or press C while running.
    # Set DEPTH_TEST_ENABLED to False for averaged colours, or press B to toggle.
    renderer = yutu.Projection_TTY(projection=projection, colour_enabled=COLOUR_ENABLED,
                                   depth_test_enabled=DEPTH_TEST_ENABLED)
    renderer.run()


if __name__ == "__main__":
    main()
