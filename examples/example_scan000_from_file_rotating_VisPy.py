#!/usr/bin/env python3

from pathlib import Path

import yutu


POINT_PERCENTAGE = 100


def main() -> None:
    """
    Display scan000 using the VisPy flying camera.
    """
    data_path = Path(__file__).resolve().with_name("scan000.3d")
    data = yutu.load_yutu_file(filepath=data_path, percentage=POINT_PERCENTAGE)

    # Fit the scan to the cube example's viewing scale without changing its shape.
    coordinates = data[["x", "y", "z"]]
    lower = coordinates.min()
    upper = coordinates.max()
    data[["x", "y", "z"]] = (coordinates - (lower + upper) / 2) * (2 / (upper - lower).max())

    print("flying camera:")
    print("- move:  WASD or arrows")
    print("- brake: space")
    print("- up:    F")
    print("- down:  C")
    print("- look:  IJKL")
    renderer = yutu.Projection_VisPy(df=data)
    renderer.run()


if __name__ == "__main__":
    main()
