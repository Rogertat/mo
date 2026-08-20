from unittest.mock import MagicMock, patch

import pytest

from core.audit.scan_types import SCAN_TYPE_DEEP, SCAN_TYPE_PAGE, SCAN_TYPE_TAG
from models.analytics_presence_schemas import AnalyticsPresenceAuditRequest


@pytest.mark.asyncio
async def test_run_audit_tag_scan_uses_schedule_presence_platform_audit():
    from controllers.base_controller import audit_page

    request = AnalyticsPresenceAuditRequest(
        project_id=1,
        url="https://example.com",
        audit_types=["launch"],
        scan_type=SCAN_TYPE_TAG,
    )
    db = MagicMock()
    current_user = MagicMock()
    current_user.id = 9
    current_user.email = "ops@example.com"
    record = MagicMock()
    record.id = 321

    with patch("controllers.base_controller.insert_running_presence_audit", return_value=record) as mock_insert:
        with patch("controllers.base_controller._schedule_presence_platform_audit") as mock_schedule:
            with patch("controllers.base_controller.handle.delay") as mock_handle_delay:
                with patch("controllers.base_controller.handle_multiple_urls.delay") as mock_multi_delay:
                    response = await audit_page(request, db=db, current_user=current_user)

    mock_insert.assert_called_once()
    mock_schedule.assert_called_once()
    mock_handle_delay.assert_not_called()
    mock_multi_delay.assert_not_called()
    assert response.audit_id == 321
    assert response.status == "RUNNING"


@pytest.mark.asyncio
async def test_run_audit_legacy_path_without_scan_router():
    from controllers.base_controller import audit_page

    request = AnalyticsPresenceAuditRequest(
        project_id=1,
        url="https://example.com",
        audit_types=["launch"],
    )
    db = MagicMock()
    current_user = MagicMock()
    current_user.id = 9
    current_user.email = "ops@example.com"
    record = MagicMock()
    record.id = 55

    with patch("controllers.base_controller.insert_running_presence_audit", return_value=record):
        with patch("controllers.base_controller._schedule_presence_platform_audit") as mock_schedule:
            with patch("controllers.base_controller.handle.delay") as mock_handle_delay:
                with patch("controllers.base_controller.handle_multiple_urls.delay") as mock_multi_delay:
                    response = await audit_page(request, db=db, current_user=current_user)

    mock_schedule.assert_not_called()
    mock_handle_delay.assert_called_once()
    mock_multi_delay.assert_not_called()
    assert response.audit_id == 55


@pytest.mark.asyncio
@pytest.mark.parametrize("scan_type", [SCAN_TYPE_PAGE, SCAN_TYPE_DEEP])
async def test_run_audit_page_and_deep_use_legacy_consumer_path(scan_type):
    from controllers.base_controller import audit_page

    request = AnalyticsPresenceAuditRequest(
        project_id=1,
        url="https://example.com",
        audit_types=["launch"],
        scan_type=scan_type,
    )
    db = MagicMock()
    current_user = MagicMock()
    current_user.id = 9
    current_user.email = "ops@example.com"
    record = MagicMock()
    record.id = 77

    with patch("controllers.base_controller.insert_running_presence_audit", return_value=record):
        with patch("controllers.base_controller._schedule_presence_platform_audit") as mock_schedule:
            with patch("controllers.base_controller.handle.delay") as mock_handle_delay:
                with patch("controllers.base_controller.handle_multiple_urls.delay") as mock_multi_delay:
                    response = await audit_page(request, db=db, current_user=current_user)

    mock_schedule.assert_not_called()
    if scan_type == SCAN_TYPE_DEEP:
        mock_multi_delay.assert_called_once()
        mock_handle_delay.assert_not_called()
    else:
        mock_handle_delay.assert_called_once()
        mock_multi_delay.assert_not_called()
    assert response.audit_id == 77
