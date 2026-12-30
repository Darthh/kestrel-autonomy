# Contributing

Bug reports, questions and pull requests are welcome. No drone is needed for any of it.

## Report a problem

[Open an issue](https://github.com/Darthh/kestrel-autonomy/issues/new/choose). A flight is the same to the last bit for the same scenario, seed and build, so these three lines let anyone see what you saw:

```sh
./build/kestrel_sim scenarios/gps_denied_survey.cfg --seed 1 --out runs/demo   # the command, with every --set
git rev-parse --short HEAD                                                     # the version
cat runs/demo/events.csv                                                       # what happened
```

## Change something

1. [Build it and run the tests](README.md#build-and-test).
2. Make the change on a branch. Keep it to one thing.
3. Add a test that fails without it. A new scenario states what it expects in its own `expect_` lines, and every C++ test and scenario belongs to a line in [REQUIREMENTS.md](docs/REQUIREMENTS.md): `python -m pytest tools/tests/test_trace.py` tells you if one is missing.
4. Open a pull request that says what was wrong or missing, and what a flight does now.

GitHub then builds it with GCC, Clang and MSVC and flies every scenario on several seeds. That takes about 20 minutes.

**Two rules that are easy to miss**

- **The drone never sees the truth.** What flies it gets the sensors and its own estimate. Only the scoring may look at the simulator's true state.
- **Existing flights stay as they are.** New behavior sits behind a scenario key that is off by default, unless it corrects a mistake. Then the pull request says which flights change, and by how much.

## Good places to start

- A scenario for a place or a failure that Kestrel does not have yet. The [reference](docs/REFERENCE.md#writing-a-scenario) lists every key.
- One of the [known limits](docs/REFERENCE.md#limitations-and-next-steps).
- Your own navigation program, run on [Kestrel's raw sensors](docs/REFERENCE.md#your-own-navigation-program).

By contributing you agree that your work is published under the [MIT license](LICENSE).
