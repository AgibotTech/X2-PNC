#ifndef NAV2_RPP_PATH_TURN_POLICY_HPP_
#define NAV2_RPP_PATH_TURN_POLICY_HPP_
#include <algorithm>
#include <cmath>

namespace nav2_regulated_pure_pursuit_controller
{
// Prefer a continuous odometry reference: map localization corrections are not body rotation.
struct TurnRate
{
  double stamp{-1.0}, yaw{0.0}, rate{0.0};
  bool valid{false};
  bool update(double now, double sample_stamp, double sample_yaw)
  {
    if (!std::isfinite(sample_stamp) || !std::isfinite(sample_yaw) ||
      now - sample_stamp > 0.30 || sample_stamp - now > 0.05)
    {valid = false; return false;}
    if (sample_stamp == stamp) {return valid;}
    const double dt = sample_stamp - stamp;
    const double delta = std::atan2(std::sin(sample_yaw - yaw), std::cos(sample_yaw - yaw));
    const double raw = dt > 0.0 ? delta / dt : 0.0;
    const bool good = stamp >= 0.0 && dt >= 0.01 && dt <= 0.30 &&
      std::isfinite(raw) && std::abs(raw) <= 2.5;
    rate = good ? (valid ? 0.5 * rate + 0.5 * raw : raw) : 0.0;
    stamp = sample_stamp; yaw = sample_yaw; valid = good;
    return valid;
  }
};

struct PathTurnPolicy
{
  enum Phase {Tracking, Turning, Braking};
  struct Output {bool handled; double angular; bool failed;};
  double enter_angle{1.308996939};  // 75 degrees
  double exit_angle{0.436332313};   // desired residual after braking: 25 degrees
  double braking_accel{1.6};
  double reaction_time{0.25};
  double settle_speed{0.12};
  double settle_time{0.20};
  double minimum_stop_time{0.30};
  double stop_timeout{2.0};
  Phase phase{Tracking};
  double direction{1.0}, brake_start{0.0}, still_since{-1.0}, last_call{-1.0};
  double brake_angle{0.0};

  void reset() {phase = Tracking; still_since = -1.0; last_call = -1.0;}
  void brake(double now) {phase = Braking; brake_start = now; still_since = -1.0;}
  Output step(double error, double now, double measured_rate, bool rate_valid, double speed)
  {
    const bool gap = last_call >= 0.0 && (now < last_call || now - last_call > 0.5);
    last_call = now;
    if (!std::isfinite(error) || !std::isfinite(speed) || speed <= 0.0) {
      return {true, 0.0, true};
    }
    rate_valid = rate_valid && std::isfinite(measured_rate);
    if (gap && phase != Tracking) {brake(now);}
    if (phase == Tracking) {
      if (std::abs(error) <= enter_angle) {return {false, 0.0, false};}
      direction = error > 0.0 ? 1.0 : -1.0;
      phase = Turning;
    }
    if (phase == Turning) {
      // Keep the proven startup speed; issue zero early instead of requesting
      // a sub-threshold spin that the downstream floor would raise again.
      const double rate = std::max(speed, rate_valid ? std::abs(measured_rate) : speed);
      brake_angle = exit_angle + rate * reaction_time + rate * rate / (2.0 * braking_accel);
      if (!rate_valid || error * direction <= brake_angle) {brake(now);}
      else {return {true, direction * speed, false};}
    }
    if (phase == Braking) {
      if (rate_valid && std::abs(measured_rate) < settle_speed) {
        if (still_since < 0.0) {still_since = now;}
      } else {still_since = -1.0;}
      if (now - brake_start >= minimum_stop_time && still_since >= 0.0 &&
        now - still_since >= settle_time)
      {
        phase = Tracking;
        // One last zero cycle; reassess the latest path on the next cycle.
        return {true, 0.0, false};
      }
      if (now - brake_start >= stop_timeout) {return {true, 0.0, true};}
      return {true, 0.0, false};
    }
    return {false, 0.0, false};
  }
};
}  // namespace nav2_regulated_pure_pursuit_controller
#endif
