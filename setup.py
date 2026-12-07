#!/usr/bin/env python3
# -*- coding: utf-8 -*-

from pathlib import Path

import setuptools

def main():
    setuptools.setup(
        name                          = "yutu",
        version                       = "2026.12.7.107",
        description                   = "point cloud visualisations and manipulations",
        long_description              = long_description(),
        long_description_content_type = "text/markdown",
        url                           = "https://github.com/wdbm/yutu",
        author                        = "Will Breaden Madden",
        author_email                  = "wbm@protonmail.ch",
        license                       = "GPLv3",
        packages                      = setuptools.find_packages(),
        package_dir                   = {"": "."},
        install_requires              = [
                                        "numpy",
                                        "pandas>=0.24",
                                        "pygame",
                                        "vispy"
                                        ],
        extras_require                = {"benchmark": ["docopt"]},
        include_package_data          = True,
        zip_safe                      = False
    )

def long_description(filename="README.md"):
    """
    Read package documentation relative to this setup script.
    """
    readme_path = Path(__file__).resolve().parent / filename
    return readme_path.read_text(encoding="utf-8")

if __name__ == "__main__":
    main()
