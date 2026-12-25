// vec.cpp — the operations declared in lab/vec.hpp.
#include "lab/vec.hpp"

namespace lab {

Vec2 add(Vec2 a, Vec2 b) { return {a.x + b.x, a.y + b.y}; }

double dot(Vec2 a, Vec2 b) { return a.x * b.x + a.y * b.y; }

}  // namespace lab
