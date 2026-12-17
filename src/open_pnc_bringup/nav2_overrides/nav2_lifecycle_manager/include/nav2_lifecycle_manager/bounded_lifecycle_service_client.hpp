// Copyright 2026 Open PnC contributors
// SPDX-License-Identifier: Apache-2.0

#ifndef NAV2_LIFECYCLE_MANAGER__BOUNDED_LIFECYCLE_SERVICE_CLIENT_HPP_
#define NAV2_LIFECYCLE_MANAGER__BOUNDED_LIFECYCLE_SERVICE_CLIENT_HPP_

#include <chrono>
#include <memory>
#include <stdexcept>
#include <string>

#include "lifecycle_msgs/srv/change_state.hpp"
#include "lifecycle_msgs/srv/get_state.hpp"
#include "rclcpp/rclcpp.hpp"

namespace nav2_lifecycle_manager
{

class LifecycleServiceTimeout : public std::runtime_error
{
public:
  using std::runtime_error::runtime_error;
};

// Bound service discovery and response waiting by the same steady-clock deadline.
// The underlay's ServiceClient::invoke() can wait indefinitely for discovery,
// even when its response timeout argument is finite.
class BoundedLifecycleServiceClient
{
public:
  BoundedLifecycleServiceClient(const std::string & name, rclcpp::Node::SharedPtr node)
  : node_(node), executor_(executor_options(node))
  {
    group_ = node_->create_callback_group(rclcpp::CallbackGroupType::MutuallyExclusive, false);
    executor_.add_callback_group(group_, node_->get_node_base_interface());
    change_state_ = node_->create_client<lifecycle_msgs::srv::ChangeState>(
      name + "/change_state", rclcpp::ServicesQoS().get_rmw_qos_profile(), group_);
    get_state_ = node_->create_client<lifecycle_msgs::srv::GetState>(
      name + "/get_state", rclcpp::ServicesQoS().get_rmw_qos_profile(), group_);
  }

  bool change_state(uint8_t transition, std::chrono::nanoseconds timeout)
  {
    auto request = std::make_shared<lifecycle_msgs::srv::ChangeState::Request>();
    request->transition.id = transition;
    return invoke<lifecycle_msgs::srv::ChangeState>(change_state_, request, timeout)->success;
  }

  uint8_t get_state(std::chrono::nanoseconds timeout = std::chrono::seconds(2))
  {
    auto request = std::make_shared<lifecycle_msgs::srv::GetState::Request>();
    return invoke<lifecycle_msgs::srv::GetState>(get_state_, request, timeout)->current_state.id;
  }

private:
  static rclcpp::ExecutorOptions executor_options(const rclcpp::Node::SharedPtr & node)
  {
    rclcpp::ExecutorOptions options;
    options.context = node->get_node_base_interface()->get_context();
    return options;
  }

  template<class ServiceT>
  typename ServiceT::Response::SharedPtr invoke(
    const typename rclcpp::Client<ServiceT>::SharedPtr & client,
    const typename ServiceT::Request::SharedPtr & request,
    std::chrono::nanoseconds timeout)
  {
    const auto deadline = std::chrono::steady_clock::now() + timeout;
    if (!client->wait_for_service(timeout)) {
      throw LifecycleServiceTimeout(std::string(client->get_service_name()) + " discovery timed out");
    }
    auto future = client->async_send_request(request);
    const auto remaining = deadline - std::chrono::steady_clock::now();
    const auto result = remaining > std::chrono::nanoseconds::zero() ?
      executor_.spin_until_future_complete(future, remaining) : rclcpp::FutureReturnCode::TIMEOUT;
    if (result != rclcpp::FutureReturnCode::SUCCESS) {
      client->remove_pending_request(future);
      if (result == rclcpp::FutureReturnCode::TIMEOUT) {
        throw LifecycleServiceTimeout(std::string(client->get_service_name()) + " response timed out");
      }
      throw std::runtime_error(std::string(client->get_service_name()) + " interrupted");
    }
    return future.get();
  }

  rclcpp::Node::SharedPtr node_;
  rclcpp::CallbackGroup::SharedPtr group_;
  rclcpp::executors::SingleThreadedExecutor executor_;
  rclcpp::Client<lifecycle_msgs::srv::ChangeState>::SharedPtr change_state_;
  rclcpp::Client<lifecycle_msgs::srv::GetState>::SharedPtr get_state_;
};

}  // namespace nav2_lifecycle_manager

#endif  // NAV2_LIFECYCLE_MANAGER__BOUNDED_LIFECYCLE_SERVICE_CLIENT_HPP_
