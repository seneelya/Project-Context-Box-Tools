# multirootSRC — second source root for the multi-root tests (REQ-025)

A small SYNTHETIC C++ tree (written for this test, modelled on the shape of
`y:\Agents\arena_lab\core`: `include/<lib>/*.hpp` + `src/*.cpp`). The main root of the test is a
copy of `test/pythonSRC`; this folder is the second root, named `lab` in the generated config
(`test/test_multi_root.py`). Never a test bed of its own — only read through that test.

| file | what it exercises |
|---|---|
| `core/include/lab/vec.hpp` | a header used by two files (include resolution through the root's own `CPP_INCLUDE_DIRS = ["include"]`) |
| `core/include/lab/world.hpp` | a header that includes another header |
| `core/src/vec.cpp` | header <-> implementation pair `vec.hpp` / `vec.cpp` |
| `core/src/world.cpp` | includes `lab/world.hpp` (and through it `lab/vec.hpp`) |
| `core/tools/gen.cpp` | outside the root's `STAMP_DIRS = ["include", "src"]`: `--all` must not stamp it |

## Known links (quoted `#include "..."` only)

- `src/vec.cpp` -> `include/lab/vec.hpp`
- `src/world.cpp` -> `include/lab/world.hpp`
- `include/lab/world.hpp` -> `include/lab/vec.hpp`
- `tools/gen.cpp` -> `include/lab/vec.hpp`
