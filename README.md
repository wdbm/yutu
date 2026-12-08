# yutu

yutu displays and manipulates point clouds in colour using VisPy, Pygame and terminal renderers.

![](https://raw.githubusercontent.com/wdbm/yutu/master/media/yutu_tty.gif)

## Setup

Create and activate a virtual environment, then install the local codebase and dependencies with Python 3:

```Bash
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install -e .

sudo apt install fonts-cascadia-code fonts-freefont-otf
```

Keep the environment active when running examples.

The VisPy renderer also requires a supported GUI backend, such as PyQt6:

```Bash
python3 -m pip install PyQt6
```

The terminal renderer requires an interactive terminal with Unicode Braille support and Python `curses` support.

### Terminal fonts

The terminal renderer uses Unicode Braille characters (`U+2800`–`U+28FF`) to represent a grid of two by four points per character. Some fonts, including FreeSerif, draw hollow circles at unused dot positions. For a clear background, select a font that leaves unused positions blank. This appearance is controlled by the terminal font and any fallback fonts used for missing characters.

The following open fonts leave unused Braille positions blank.

|Font                         |Comments                           |Download                                                                                                                               |
|-----------------------------|-----------------------------------|---------------------------------------------------------------------------------------------------------------------------------------|
|FreeMono                     |                                   |[GNU FreeFont TTF ZIP, including FreeMono](https://ftp.gnu.org/gnu/freefont/freefont-ttf-20120503.zip)                                 |
|DejaVu Sans                  |This features filled square dots.  |[DejaVu Sans TTF ZIP](https://sourceforge.net/projects/dejavu/files/dejavu/2.37/dejavu-sans-ttf-2.37.zip/download)                     |
|Noto Sans Symbols2           |This features filled circular dots.|[Noto Sans Symbols2 Regular TTF](https://raw.githubusercontent.com/google/fonts/main/ofl/notosanssymbols2/NotoSansSymbols2-Regular.ttf)|

Check the font in the terminal with the following:

```Bash
printf 'Blank: [\u2800]  Dots: \u2801\u2803\u2807\u28ff\n'
```

## Usage

Run an example from the repository root directory:

```Bash
python3 examples/example_cube_from_DataFrame_rotating_PyGame.py
python3 examples/example_cube_from_file_rotating_VisPy.py
python3 examples/example_cube_from_file_rotating_PyGame.py
python3 examples/example_cube_from_file_rotating_TTY.py
```

Display the `scan000.3d` point cloud:

```Bash
python3 examples/example_scan000_from_file_rotating_VisPy.py
python3 examples/example_scan000_from_file_rotating_PyGame.py
python3 examples/example_scan000_from_file_rotating_TTY.py
```

The scan examples centre and uniformly scale the display coordinates to fit the viewing area. Pygame and terminal examples use 10 % of the points for responsiveness; VisPy uses the full cloud. Adjust `POINT_PERCENTAGE` at the start of each scan script to change the sampling. All file-based examples locate their data relative to the script, so they can also be launched from another working directory. The VisPy examples use an interactive flying camera; automatic rotation is provided by the Pygame and terminal examples.

Point-cloud files contain a comma-separated header with required `x`, `y` and `z` columns. Optional `r`, `g` and `b` columns use values from 0 to 255 and default to 255. The optional point size `s` defaults to 1. The `percentage` argument of `load_yutu_file` selects regularly spaced rows at an approximate percentage greater than 0 and at most 100. It can be omitted in order to load all rows.

### Terminal colour

Terminal colour is enabled by default. Each Braille character retains eight independent dot positions and uses one foreground colour, averaged from the visible points falling in that character. Overlapping points contribute equally, without depth testing. Colours are approximated using the available terminal palette, with monochrome fallback when colour support is unavailable. The terminal background is retained where supported, otherwise colour mode uses a black background. Data without RGB values uses white points. Press `C` to toggle colour while running, or pass `colour_enabled=False` to start in monochrome mode:

## Controls

The terminal and Pygame renderers support automatic rotation and manual motion. Terminal movement keys select manual mode and apply one increment per key event, including terminal key repeat. Pygame movement keys are held in manual mode for continuous motion. `Space` switches between automatic rotation and manual mode.

|Cause              |Effect                    |
|-------------------|--------------------------|
|`Escape`           |Close the renderer.       |
|`Space`            |Toggle automatic rotation.|
|`C`                |Toggle terminal colour.   |
|`W` / `S`          |Rotate around the x-axis. |
|`A` / `D`          |Rotate around the y-axis. |
|`Q` / `E`          |Rotate around the z-axis. |
|Left / right arrows|Move along the x-axis.    |
|Up / down arrows   |Move along the z-axis.    |
|`O` / `L`          |Move along the y-axis.    |
|`F11`              |Toggle fullscreen.        |

The terminal renderer adapts to resizing and restores terminal settings on exit or error. The VisPy example prints the controls for its independent flying camera.

## References

![](https://raw.githubusercontent.com/wdbm/yutu/master/media/scan000_1.png)
![](https://raw.githubusercontent.com/wdbm/yutu/master/media/scan006_1.png)

Data by Dorit Borrmann and Hassan Afzal of Jacobs University Bremen gGmbH was provided by the [Robotic 3D Scan Repository](http://kos.informatik.uni-osnabrueck.de/3Dscans/). The data were recorded at the Automation Lab at Jacobs University Bremen using a Riegl VZ-400 laser scanner and an Optris PI infrared camera. Thermal data is encoded as colour.
