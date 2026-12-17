// Copyright 2026 Open PnC contributors
// SPDX-License-Identifier: Apache-2.0

#include <atomic>
#include <chrono>
#include <memory>
#include <thread>
#include <vector>

#include "gtest/gtest.h"
#include "nav2_lifecycle_manager/lifecycle_manager.hpp"

using lifecycle_msgs::msg::State;
using lifecycle_msgs::msg::Transition;
using lifecycle_msgs::srv::ChangeState;
using lifecycle_msgs::srv::GetState;
using namespace std::chrono_literals;

class TestManager : public nav2_lifecycle_manager::LifecycleManager
{
public:
  explicit TestManager(const rclcpp::NodeOptions & options)
  : LifecycleManager(options) {init_timer_->cancel();}
  bool managementServiceExposed() const {return manager_srv_ != nullptr;}
  using LifecycleManager::changeStateForNode;
  using LifecycleManager::createLifecycleServiceClients;
  void releaseClients() {node_map_.clear();}
  bool warmup()
  {
    for (int attempt = 0; attempt < 3; ++attempt) {
      try {
        return node_map_.at("rpc_recovery_fake")->get_state(2s) ==
               State::PRIMARY_STATE_UNCONFIGURED;
      } catch (const nav2_lifecycle_manager::LifecycleServiceTimeout &) {}
    }
    return false;
  }
};

class RpcRecoveryTest : public ::testing::Test
{
protected:
  enum Mode {NORMAL, LOST_REPLY, REJECTED, NO_TRANSITION, NO_STATE_REPLY, TRANSIENT_STATE};

  void SetUp() override
  {
    context_ = std::make_shared<rclcpp::Context>();
    context_->init(0, nullptr);
    rclcpp::NodeOptions server_options;
    server_options.context(context_);
    server_ = std::make_shared<rclcpp::Node>("rpc_recovery_fake", server_options);
    // Deferred-response callback lets us execute a transition and intentionally
    // discard its response, reproducing the real failure without changing RMW.
    change_ = server_->create_service<ChangeState>(
      "rpc_recovery_fake/change_state",
      [this](std::shared_ptr<rmw_request_id_t> header, ChangeState::Request::SharedPtr) {
        ++transitions_;
        if (mode_ != NO_TRANSITION) {
          state_ = mode_ == TRANSIENT_STATE ? State::TRANSITION_STATE_CONFIGURING :
            State::PRIMARY_STATE_INACTIVE;
        }
        if (mode_ == NORMAL || mode_ == REJECTED) {
          auto response = std::make_shared<ChangeState::Response>();
          response->success = mode_ == NORMAL;
          change_->send_response(*header, *response);
        }
      });
    get_ = server_->create_service<GetState>(
      "rpc_recovery_fake/get_state",
      [this](std::shared_ptr<rmw_request_id_t> header, GetState::Request::SharedPtr) {
        ++queries_;
        if (mode_ != NO_STATE_REPLY) {
          auto response = std::make_shared<GetState::Response>();
          response->current_state.id = state_;
          get_->send_response(*header, *response);
          if (mode_ == TRANSIENT_STATE) {state_ = State::PRIMARY_STATE_INACTIVE;}
        }
      });
    rclcpp::ExecutorOptions executor_options;
    executor_options.context = context_;
    executor_ = std::make_unique<rclcpp::executors::SingleThreadedExecutor>(executor_options);
    executor_->add_node(server_);
    thread_ = std::thread([this]() {executor_->spin();});
    rclcpp::NodeOptions options;
    options.context(context_);
    options.parameter_overrides({
        rclcpp::Parameter("node_names", std::vector<std::string>{"rpc_recovery_fake"}),
        rclcpp::Parameter("autostart", false),
        rclcpp::Parameter("transition_timeout", 0.25),
        rclcpp::Parameter("state_query_timeout", 0.2),
        rclcpp::Parameter("state_query_attempts", 2)});
    manager_ = std::make_shared<TestManager>(options);
    manager_->createLifecycleServiceClients();
    ASSERT_TRUE(manager_->warmup());
    queries_ = 0;
  }

  void TearDown() override
  {
    // Upstream registers a raw-this preshutdown callback. Run it while the
    // manager still exists, using a separate context for each test case.
    if (context_) {context_->shutdown("RPC recovery test finished");}
    if (manager_) {manager_->releaseClients();}
    manager_.reset();
    if (executor_) {executor_->cancel();}
    if (thread_.joinable()) {thread_.join();}
    if (executor_ && server_) {executor_->remove_node(server_);}
    executor_.reset();
    change_.reset();
    get_.reset();
    server_.reset();
    context_.reset();
  }

  bool configure()
  {
    return manager_->changeStateForNode("rpc_recovery_fake", Transition::TRANSITION_CONFIGURE);
  }

  std::atomic<Mode> mode_{NORMAL};
  std::atomic<uint8_t> state_{State::PRIMARY_STATE_UNCONFIGURED};
  std::atomic<int> transitions_{0}, queries_{0};
  rclcpp::Node::SharedPtr server_;
  rclcpp::Service<ChangeState>::SharedPtr change_;
  rclcpp::Service<GetState>::SharedPtr get_;
  rclcpp::Context::SharedPtr context_;
  std::unique_ptr<rclcpp::executors::SingleThreadedExecutor> executor_;
  std::thread thread_;
  std::shared_ptr<TestManager> manager_;
};

TEST_F(RpcRecoveryTest, NormalReply)
{
  EXPECT_TRUE(configure());
  EXPECT_EQ(transitions_, 1);
}

TEST_F(RpcRecoveryTest, LostReplyReconcilesWithoutRepeatingTransition)
{
  mode_ = LOST_REPLY;
  EXPECT_TRUE(configure());
  EXPECT_EQ(transitions_, 1);
  EXPECT_GE(queries_, 1);
}

TEST_F(RpcRecoveryTest, ExplicitRejectionIsNotRecoveredEvenIfStateMatches)
{
  mode_ = REJECTED;
  EXPECT_FALSE(configure());
  EXPECT_EQ(transitions_, 1);
  EXPECT_EQ(queries_, 0);
}

TEST_F(RpcRecoveryTest, WrongStableStateFailsWithoutResending)
{
  mode_ = NO_TRANSITION;
  EXPECT_FALSE(configure());
  EXPECT_EQ(transitions_, 1);
}

TEST_F(RpcRecoveryTest, TransitionalStateIsQueriedAgainWithoutResending)
{
  mode_ = TRANSIENT_STATE;
  EXPECT_TRUE(configure());
  EXPECT_EQ(transitions_, 1);
  EXPECT_EQ(queries_, 2);
}

TEST_F(RpcRecoveryTest, UnresponsiveStateServiceFailsWithinDeadline)
{
  mode_ = NO_STATE_REPLY;
  const auto start = std::chrono::steady_clock::now();
  EXPECT_FALSE(configure());
  EXPECT_LT(std::chrono::steady_clock::now() - start, 2s);
  EXPECT_EQ(transitions_, 1);
  EXPECT_LE(queries_, 2);
}

TEST_F(RpcRecoveryTest, MissingServiceDoesNotBlockClientConstructionOrRequest)
{
  auto start = std::chrono::steady_clock::now();
  nav2_lifecycle_manager::BoundedLifecycleServiceClient client("absent_lifecycle_node", server_);
  EXPECT_THROW(
    client.change_state(Transition::TRANSITION_CONFIGURE, 150ms),
    nav2_lifecycle_manager::LifecycleServiceTimeout);
  EXPECT_LT(std::chrono::steady_clock::now() - start, 1s);
}

TEST_F(RpcRecoveryTest, ExternalManagementDisabledByDefault)
{
  EXPECT_FALSE(manager_->managementServiceExposed());
  EXPECT_FALSE(manager_->get_parameter("enable_management_service").as_bool());
}

TEST_F(RpcRecoveryTest, RemoteParameterUpdateCannotEnableManagement)
{
  const auto result = manager_->set_parameter(
    rclcpp::Parameter("enable_management_service", true));
  EXPECT_FALSE(result.successful);
  EXPECT_FALSE(manager_->managementServiceExposed());
}

TEST(LifecycleRecoveryParameters, InvalidTimeoutIsRejected)
{
  rclcpp::NodeOptions options;
  options.parameter_overrides({rclcpp::Parameter("transition_timeout", -1.0)});
  EXPECT_THROW(std::make_shared<TestManager>(options), std::invalid_argument);
}

TEST(LifecycleRecoveryParameters, ZeroAttemptsAreRejected)
{
  rclcpp::NodeOptions options;
  options.parameter_overrides({rclcpp::Parameter("state_query_attempts", 0)});
  EXPECT_THROW(std::make_shared<TestManager>(options), std::invalid_argument);
}

int main(int argc, char ** argv)
{
  ::testing::InitGoogleTest(&argc, argv);
  rclcpp::init(argc, argv);
  const int result = RUN_ALL_TESTS();
  rclcpp::shutdown();
  return result;
}
