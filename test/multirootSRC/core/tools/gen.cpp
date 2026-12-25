// gen.cpp — a build helper outside the stamp zone.
#include "lab/vec.hpp"

int main() { return lab::dot(lab::Vec2{1, 0}, lab::Vec2{0, 1}) == 0.0 ? 0 : 1; }
