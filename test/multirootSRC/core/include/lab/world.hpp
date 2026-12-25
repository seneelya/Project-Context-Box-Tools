// lab/world.hpp — the world state and its step.
#pragma once

#include "lab/vec.hpp"

namespace lab {

struct World {
  Vec2 pos;
  Vec2 vel;
};

World make_world();
void step(World& w, double dt);

}  // namespace lab
