// lab/vec.hpp — a 2D vector and its basic operations.
#pragma once

namespace lab {

struct Vec2 {
  double x = 0.0, y = 0.0;
};

Vec2 add(Vec2 a, Vec2 b);
double dot(Vec2 a, Vec2 b);

}  // namespace lab
