// world.cpp — world creation and the step driver.
#include "lab/world.hpp"

namespace lab {

World make_world() { return World{}; }

void step(World& w, double dt) {
  w.pos = add(w.pos, Vec2{w.vel.x * dt, w.vel.y * dt});
}

}  // namespace lab
