#!/usr/bin/env python3

from pathlib import Path

import yutu

def main():

    data_path = Path(__file__).resolve().with_name("cube.3d")
    df = yutu.load_yutu_file(filepath = data_path, percentage = 100)

    _p = yutu.Projection(df = df)
    p = yutu.Projection_Pygame(projection = _p)
    p.run()

if __name__ == "__main__":
    main()
