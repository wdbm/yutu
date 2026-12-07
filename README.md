# yutu

yutu displays and manipulates point clouds in colour using VisPy, Pygame and terminal renderers.

![](https://raw.githubusercontent.com/wdbm/yutu/master/media/yutu_tty.gif)

## Setup

Create and activate a virtual environment, then install the local codebase and dependencies with Python 3:

```Bash
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install -e .
```

Keep the environment active when running examples.

The VisPy renderer also requires a supported GUI backend, such as PyQt6:

```Bash
python3 -m pip install PyQt6
```

The terminal renderer requires an interactive terminal with Unicode Braille support and Python `curses` support.

## Usage

Run an example from the repository root directory:

```Bash
python3 examples/example_cube_from_DataFrame_rotating_PyGame.py
python3 examples/example_cube_from_file_rotating_VisPy.py
python3 examples/example_cube_from_file_rotating_PyGame.py
python3 examples/example_cube_from_file_rotating_TTY.py
```

Point-cloud files contain a comma-separated header with required `x`, `y` and `z` columns. Optional `r`, `g` and `b` columns use values from 0 to 255 and default to 255. The optional point size `s` defaults to 1. The `percentage` argument of `load_yutu_file` selects regularly spaced rows at an approximate percentage greater than 0 and at most 100. It can be omitted in order to load all rows.

## References

![](https://raw.githubusercontent.com/wdbm/yutu/master/media/scan000_1.png)
![](https://raw.githubusercontent.com/wdbm/yutu/master/media/scan006_1.png)

Data by Dorit Borrmann and Hassan Afzal of Jacobs University Bremen gGmbH was provided by the [Robotic 3D Scan Repository](http://kos.informatik.uni-osnabrueck.de/3Dscans/). The data were recorded at the Automation Lab at Jacobs University Bremen using a Riegl VZ-400 laser scanner and an Optris PI infrared camera. Thermal data is encoded as colour.
