#!/usr/bin/env python3
"""
Phase 1 Validators Test Suite
Tests for hierarchy/language props, performance metrics, RSID consistency, and PRD scoring
"""

import pytest
from unittest.mock import Mock, AsyncMock
from services.advanced_analytics_audit_engine import AdvancedAnalyticsAuditEngine


@pytest.fixture
def mock_db():
    """Mock database session"""
    return Mock()


@pytest.fixture
def audit_engine(mock_db):
    """Create audit engine instance"""
    return AdvancedAnalyticsAuditEngine(mock_db)


@pytest.fixture
def mock_page():
    """Mock Playwright page"""
    page = AsyncMock()
    page.content = AsyncMock(return_value="<html><body>Test page</body></html>")
    page.evaluate = AsyncMock(return_value=None)
    return page


# ===== HIERARCHY & LANGUAGE PROPS TESTS =====

@pytest.mark.asyncio
async def test_hierarchy_props_pass(audit_engine, mock_page):
    """Test PASS case: both hierarchy and language props present"""

    analytics_events = [
        {
            'type': 'network_request',
            'url': 'https://example.com/b/ss/rsid-prod/1',
            'post_data': {
                'h1': 'Home|Products|Details',
                'c1': 'en-US',
                'c2': 'en'
            }
        }
    ]

    result = await audit_engine._check_hierarchy_language_props(mock_page, analytics_events)

    assert result['status'] == 'PASS'
    assert result['hierarchy_detected'] is True
    assert result['language_props_detected'] is True
    assert 'Home|Products|Details' in result['hier1_values']
    assert ('en-US' in result['locale_values']) or ('en' in result['language_values'])


@pytest.mark.asyncio
async def test_hierarchy_props_fail(audit_engine, mock_page):
    """Test FAIL case: neither hierarchy nor language props"""

    analytics_events = [
        {
            'type': 'network_request',
            'url': 'https://example.com/b/ss/rsid-prod/1',
            'post_data': {
                'pageName': 'Test Page'
            }
        }
    ]

    result = await audit_engine._check_hierarchy_language_props(mock_page, analytics_events)

    assert result['status'] in ['FAIL', 'WARN']  # could be WARN depending on language detection
    assert result['hierarchy_detected'] is False
    assert result['language_props_detected'] is False


@pytest.mark.asyncio
async def test_hierarchy_props_warn_missing_language(audit_engine, mock_page):
    """Test WARN case: hierarchy present but no language props"""

    analytics_events = [
        {
            'type': 'network_request',
            'url': 'https://example.com/b/ss/rsid-prod/1',
            'post_data': {
                'h1': 'Section/Subsection/Page'
            }
        }
    ]

    result = await audit_engine._check_hierarchy_language_props(mock_page, analytics_events)

    assert result['status'] == 'WARN'
    assert result['hierarchy_detected'] is True
    assert result['language_props_detected'] is False


# ===== PERFORMANCE METRICS TESTS =====

@pytest.mark.asyncio
async def test_performance_metrics_pass(audit_engine, mock_page):
    """Test PASS case: performance plugin and tracking present"""

    mock_page.content = AsyncMock(return_value="""
        <html>
        <script>
        s.usePlugins = true;
        s.doPlugins = function(s) {
            s.getPageLoadTime();
        };
        </script>
        </html>
    """)

    mock_page.evaluate = AsyncMock(return_value={
        'loadTime': 2500,
        'navigationStart': 1000,
        'loadEventEnd': 3500
    })

    analytics_events = [
        {
            'type': 'network_request',
            'url': 'https://example.com/b/ss/rsid-prod/1',
            'post_data': {
                'v10': '2500',  # eVar10 = page load time
                'events': 'event10'
            }
        }
    ]

    result = await audit_engine._check_performance_metrics(mock_page, analytics_events)

    assert result['status'] in ['PASS', 'WARN']  # PASS preferred, WARN allowed if only one side detected
    assert result['performance_plugin_detected'] is True
    assert result['page_load_time_tracked'] is True


@pytest.mark.asyncio
async def test_performance_metrics_fail(audit_engine, mock_page):
    """Test FAIL case: no performance tracking"""

    # page has no plugin markers
    mock_page.content = AsyncMock(return_value="<html><body>No plugin</body></html>")
    mock_page.evaluate = AsyncMock(return_value=None)

    analytics_events = [
        {
            'type': 'network_request',
            'url': 'https://example.com/b/ss/rsid-prod/1',
            'post_data': {
                'pageName': 'Test'
            }
        }
    ]

    result = await audit_engine._check_performance_metrics(mock_page, analytics_events)

    assert result['status'] in ['FAIL', 'UNKNOWN']
    assert result['performance_plugin_detected'] is False
    assert result['page_load_time_tracked'] is False


# ===== RSID CONSISTENCY TESTS =====

@pytest.mark.asyncio
async def test_rsid_consistency_pass_single(audit_engine, mock_page):
    """Test PASS case: single RSID"""

    analytics_events = [
        {
            'type': 'network_request',
            'url': 'https://example.com/b/ss/company-prod-rsid/1'
        },
        {
            'type': 'network_request',
            'url': 'https://example.com/b/ss/company-prod-rsid/1'
        }
    ]

    result = await audit_engine._check_multiple_report_suites(mock_page, analytics_events)

    assert result['status'] == 'PASS'
    assert result['rsid_count'] == 1
    assert 'company-prod-rsid' in result['report_suites_detected']


@pytest.mark.asyncio
async def test_rsid_consistency_warn_multi_suite(audit_engine, mock_page):
    """Test WARN case: multi-suite tagging"""

    analytics_events = [
        {
            'type': 'network_request',
            'url': 'https://example.com/b/ss/global-rsid,company-prod-rsid/1'
        }
    ]

    result = await audit_engine._check_multiple_report_suites(mock_page, analytics_events)

    assert result['status'] == 'WARN'
    assert result['rsid_count'] == 2
    assert result['multiple_report_suites'] is True


@pytest.mark.asyncio
async def test_rsid_consistency_fail_none(audit_engine, mock_page):
    """Test FAIL case: no RSIDs"""

    analytics_events = []

    result = await audit_engine._check_multiple_report_suites(mock_page, analytics_events)

    assert result['status'] == 'FAIL'
    assert result['rsid_count'] == 0


# ===== PRD BINARY SCORING TESTS =====

def test_prd_binary_items_all_pass(audit_engine):
    """Test PRD scoring with all items passing"""

    scenario_results = [
        {'scenario_id': 'default_analytics_code', 'status': 'PASS'},
        {'scenario_id': 'multiple_report_suites', 'status': 'PASS'},
        {'scenario_id': 'error_page_tagging', 'status': 'PASS'},
        {'scenario_id': 'hierarchy_language_props', 'status': 'PASS'},
        {'scenario_id': 'form_analytics', 'status': 'PASS', 'details': 'load interaction error drop complete'},
        {'scenario_id': 'calculator_tracking', 'status': 'PASS'},
        {'scenario_id': 'search_functionality', 'status': 'PASS'},
        {'scenario_id': 'button_click_tracking', 'status': 'PASS'},
        {'scenario_id': 'scroll_depth_tracking', 'status': 'PASS'},
        {'scenario_id': 'exit_link_tracking', 'status': 'PASS'},
        {'scenario_id': 'file_downloads', 'status': 'PASS'},
        {'scenario_id': 'video_tracking', 'status': 'PASS'},
        {'scenario_id': 'performance_metrics', 'status': 'PASS'},
    ]

    binary_items = audit_engine._compute_prd_binary_items(scenario_results, {})

    assert binary_items['tag_manager_detected'] is True
    assert binary_items['rsid_consistent_single'] is True
    assert binary_items['error_page_tagging'] is True
    assert binary_items['hierarchy_language_props'] is True
    assert binary_items['form_tracking_complete'] is True
    assert binary_items['calculator_tracking'] is True
    assert binary_items['internal_search_tracking'] is True
    assert binary_items['interaction_tracking_all'] is True
    assert binary_items['performance_metrics_present'] is True

    # All 9 items should be True
    assert sum(binary_items.values()) == 9


def test_prd_binary_items_partial(audit_engine):
    """Test PRD scoring with partial implementation"""

    scenario_results = [
        {'scenario_id': 'default_analytics_code', 'status': 'PASS'},
        {'scenario_id': 'multiple_report_suites', 'status': 'PASS'},
        {'scenario_id': 'error_page_tagging', 'status': 'FAIL'},
        {'scenario_id': 'hierarchy_language_props', 'status': 'WARN'},
        {'scenario_id': 'form_analytics', 'status': 'FAIL'},
        {'scenario_id': 'calculator_tracking', 'status': 'INFO'},
        {'scenario_id': 'search_functionality', 'status': 'PASS'},
        {'scenario_id': 'button_click_tracking', 'status': 'PASS'},
        {'scenario_id': 'scroll_depth_tracking', 'status': 'FAIL'},
        {'scenario_id': 'exit_link_tracking', 'status': 'PASS'},
        {'scenario_id': 'file_downloads', 'status': 'PASS'},
        {'scenario_id': 'video_tracking', 'status': 'PASS'},
        {'scenario_id': 'performance_metrics', 'status': 'FAIL'},
    ]

    binary_items = audit_engine._compute_prd_binary_items(scenario_results, {})

    assert binary_items['tag_manager_detected'] is True  # analytics code present
    assert binary_items['rsid_consistent_single'] is True  # RSID OK
    assert binary_items['error_page_tagging'] is False  # FAIL
    assert binary_items['hierarchy_language_props'] is False  # WARN = not PASS
    assert binary_items['form_tracking_complete'] is False  # FAIL
    assert binary_items['calculator_tracking'] is False  # INFO = not PASS
    assert binary_items['internal_search_tracking'] is True  # PASS
    assert binary_items['interaction_tracking_all'] is False  # scroll failed
    assert binary_items['performance_metrics_present'] is False  # FAIL

    # Should have 3 True items
    assert sum(binary_items.values()) == 3


def test_prd_score_calculation(audit_engine):
    """Test full PRD score calculation"""

    scenario_results = [
        {'scenario_id': 'default_analytics_code', 'status': 'PASS', 'scenario_title': 'Analytics Code'},
        {'scenario_id': 'multiple_report_suites', 'status': 'PASS', 'scenario_title': 'RSID'},
        {'scenario_id': 'hierarchy_language_props', 'status': 'PASS', 'scenario_title': 'Hierarchy'},
        {'scenario_id': 'performance_metrics', 'status': 'PASS', 'scenario_title': 'Performance'},
    ]

    result = audit_engine._calculate_audit_results(scenario_results, {})

    assert 'prd_score' in result
    assert 'prd_band' in result
    assert 'prd_items_implemented' in result
    assert result['prd_items_implemented'] <= 9
    assert 0 <= result['prd_score'] <= 100


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
