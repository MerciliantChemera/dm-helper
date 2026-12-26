"""DM-helper core engine — mechanisms without domain semantics.

Contains: errors, result, util, rng, services, events, storage, settings,
expression, translation, render, help, flags, module, dispatch, context.

Does not know about creatures, bestiary, campaign, or other domain entities.
Domain names for service contracts and events live outside core — in modules
or in a separate contracts package.

version history:
0.1.4 - 23.12.2026
    added supporn for note module

0.1.3 - 22.12.2026
    added support for battle module

0.1.2 - 22.12.2026
    added test support, unified help command

0.1.1 - 22.12.2026
    added support for creature module

0.1.0 - 21.12.2026
    initial version
"""

__version__ = "0.1.4"
