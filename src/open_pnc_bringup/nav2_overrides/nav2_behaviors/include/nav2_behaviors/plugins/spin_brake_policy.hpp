#ifndef NAV2_BEHAVIORS_SPIN_BRAKE_POLICY_HPP_
#define NAV2_BEHAVIORS_SPIN_BRAKE_POLICY_HPP_
#include <algorithm>
#include <cmath>
namespace nav2_behaviors {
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

struct SpinBrakePolicy {
  struct Output {double angular; int status;}; // 0 running, 1 succeeded, 2 failed
  double reaction_time{0.25}, decel{1.0}, residual_angle{0.052359878};
  double tolerance{0.45}; // explicit recovery tolerance (about 26 degrees)
  bool braking{false}, drove{false};
  double started{-1.0}, brake_start{0.0}, still_since{-1.0};
  Output step(double remaining, double now, double rate, bool valid, double speed) {
    if (started < 0.0) {started = now;}
    valid = valid && std::isfinite(rate);
    if (!std::isfinite(remaining)) {return {0.0,2};}
    if (!valid) {
      still_since = -1.0;
      return {0.0, (drove || now-started > 2.0) ? 2 : 0};
    }
    const double v = std::max(speed,std::abs(rate));
    const double stop_angle = residual_angle + v*reaction_time + v*v/(2.0*decel);
    if (!braking && remaining <= stop_angle) {
      braking = true; brake_start = now; still_since = -1.0;
    }
    if (braking) {
      if (std::abs(rate)<0.12) {if(still_since<0.0) still_since=now;}
      else {still_since=-1.0;}
      if (now-brake_start>=0.30 && still_since>=0.0 && now-still_since>=0.20) {
        return {0.0,std::abs(remaining)<=tolerance ? 1 : 2};
      }
      return {0.0,now-brake_start>=2.0 ? 2 : 0};
    }
    drove=true;return {speed,0};
  }
};
} // namespace nav2_behaviors
#endif
