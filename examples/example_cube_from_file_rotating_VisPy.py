#!/usr/bin/env python3

from pathlib import Path

import yutu

def main():

    data_path = Path(__file__).resolve().with_name("cube.3d")
    df = yutu.load_yutu_file(filepath = data_path, percentage = 100)

    print("flying camera:")
    print("- move:  WASD or arrows")
    print("- brake: space")
    print("- up:    F")
    print("- down:  C")
    print("- look:  IJKL")
    p = yutu.Projection_VisPy(df = df)
    p.run()

if __name__ == "__main__":
    main()
