"""Run all portable accessory timer cases with Python and the optional lupa package."""
from pathlib import Path

from lupa import lua54, luajit21


def main():
    directory = Path(__file__).resolve().parent
    helper = directory.parent / "app/Assets/CNSRuntime/AccessoryLink.lua"
    tests = directory / "Test-Timers.lua"
    for engine in (lua54, luajit21):
        lua = engine.LuaRuntime()
        accessory = lua.execute(helper.read_text(encoding="utf-8-sig"), name="@AccessoryLink.lua")
        lua.execute(tests.read_text(encoding="utf-8-sig"), accessory, name="@Test-Timers.lua")


if __name__ == "__main__":
    main()
