// Button debouncer (PROTOCOL.md B4). The press time is the FIRST contact (the interrupt's edge time when there is
// one), so it is fair; the press only counts if the button is still down 15 ms later. A release counts after 30 ms
// of steady release, and only then can the button be pressed again (no repeats while held).
#pragma once
#include <cstdint>

namespace gsb {

class Debouncer {
 public:
  static constexpr uint32_t CONFIRM_US = 15000;
  static constexpr uint32_t RELEASE_US = 30000;
  enum Ev { NONE, PRESS, RELEASE };

  // now: current time; pressed: the button's level right now; edge: time of a falling edge the interrupt saw
  // since the last call (0 = none).
  Ev update(uint64_t now, bool pressed, uint64_t edge) {
    switch (s_) {
      case IDLE:
        if (edge == 0 && !pressed) return NONE;
        start_ = (edge != 0 && edge <= now) ? edge : now;
        s_ = CHECK;
        // fall through
      case CHECK:
        if (now - start_ < CONFIRM_US) return NONE;
        if (pressed) { s_ = DOWN; return PRESS; }
        s_ = IDLE;   // too short: noise
        return NONE;
      case DOWN:
        if (!pressed) { rel_ = now; s_ = RELEASING; }
        return NONE;
      case RELEASING:
        if (pressed) { s_ = DOWN; return NONE; }
        if (now - rel_ >= RELEASE_US) { s_ = IDLE; return RELEASE; }
        return NONE;
    }
    return NONE;
  }
  uint64_t pressTime() const { return start_; }
  bool down() const { return s_ == DOWN || s_ == RELEASING; }

 private:
  enum S { IDLE, CHECK, DOWN, RELEASING } s_ = IDLE;
  uint64_t start_ = 0;
  uint64_t rel_ = 0;
};

}  // namespace gsb
