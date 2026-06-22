from services.adobe_launch_deploy_lock import (
    acquire_launch_property_deploy_lock,
    get_launch_property_deploy_lock_holder,
    launch_deploy_lock_conflict_message,
    release_launch_property_deploy_lock,
    reset_launch_deploy_locks_for_tests,
)


def setup_function():
    reset_launch_deploy_locks_for_tests()


def teardown_function():
    reset_launch_deploy_locks_for_tests()


def test_acquire_and_release_in_process_lock():
    assert acquire_launch_property_deploy_lock("PR1", "impl_a")
    assert get_launch_property_deploy_lock_holder("PR1") == "impl_a"
    release_launch_property_deploy_lock("PR1", "impl_a")
    assert get_launch_property_deploy_lock_holder("PR1") is None


def test_second_acquire_denied_for_same_property():
    assert acquire_launch_property_deploy_lock("PR1", "impl_a")
    assert not acquire_launch_property_deploy_lock("PR1", "impl_b")
    assert get_launch_property_deploy_lock_holder("PR1") == "impl_a"


def test_same_implementation_can_reacquire():
    assert acquire_launch_property_deploy_lock("PR1", "impl_a")
    assert acquire_launch_property_deploy_lock("PR1", "impl_a")


def test_release_ignored_for_wrong_implementation():
    assert acquire_launch_property_deploy_lock("PR1", "impl_a")
    release_launch_property_deploy_lock("PR1", "impl_b")
    assert get_launch_property_deploy_lock_holder("PR1") == "impl_a"


def test_launch_deploy_lock_conflict_message_includes_holder():
    acquire_launch_property_deploy_lock("PR1", "impl_running")
    message = launch_deploy_lock_conflict_message("PR1")
    assert "impl_running" in message
    assert "already in progress" in message.lower()
