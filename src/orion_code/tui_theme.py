"""Orion-Code brand theme — Catppuccin Mocha base, navy + amber overrides.

Brand identity:
  - Deep navy primary  (#0B1E3A) → orion-belt amber accent (#F4A340).
  - ASCII Orion constellation logo.
  - Star spinner pack.
"""
from __future__ import annotations

from harness_tui.theme import Theme
from harness_tui.themes import catppuccin_mocha

ORION_LOGO = r"""
       [bold #F4A340]✦[/] Betelgeuse                        [bold #F4A340]✦[/] Bellatrix
            [#5EAEFF]·[/]                              [#5EAEFF]·[/]
              [#5EAEFF]·[/]                          [#5EAEFF]·[/]
                [bold #F4A340]✦[/]──────[bold #F4A340]✦[/]──────[bold #F4A340]✦[/]
              Mintaka  Alnilam   Alnitak     [dim]Orion's Belt[/]
                /                  \\
             [#5EAEFF]·[/]                    [#5EAEFF]·[/]
            /                       \\
   [bold #F4A340]✦[/] Saiph                              [bold #F4A340]✦[/] Rigel

       [bold]ORION-CODE[/]  [dim]· autonomous coding agent[/]
""".strip("\n")


ORION_SPINNER = ("✦", "✧", "★", "✦", "✧", "✦", "✩", "✦")


def orion_theme() -> Theme:
    return catppuccin_mocha().with_brand(
        name="orion-code",
        primary="#5EAEFF",       # legible navy-leaning blue against #1e1e2e bg
        primary_alt="#0B1E3A",   # deep navy used for badges / surfaces in light mode
        accent="#F4A340",        # Orion-belt amber
        ascii_logo=ORION_LOGO,
        spinner_frames=ORION_SPINNER,
    )
