#!/usr/bin/env python3
"""
Comprehensive Category Validator - Validates all audit categories as per user requirements
Implements validation logic based on existing scroll_logic/ and Audit/ implementations

Categories Validated:
1. Analytics Code (AppMeasurement.js, Launch Containers, Legacy DTM, Page Name, RSID, Multiple Server Calls, Tag Manager)
2. Technical Recommendation (Error Page 404)
3. Form Tracking (Discovery, Load, Start, Errors, Abandonment, Completion)
4. Interaction Tracking (Scroll Event Detection)
"""

import re
import logging
import json
from typing import Dict, List, Any, Optional
from urllib.parse import urlparse, parse_qs
from playwright.async_api import Page

logger = logging.getLogger(__name__)

class ComprehensiveCategoryValidator:
    """Comprehensive validator for all audit categories"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        
    async def validate_all_categories(self, page: Page, page_content: str, 
                                     console_logs: List[Dict], network_requests: List[Dict],
                                     analytics_events: List[Dict]) -> Dict[str, Any]:
        """
        Validate all categories and return comprehensive results with issues list
        """
        
        validation_results = {
            'categories': {},
            'all_issues': [],  # Comprehensive list of all issues found
            'summary': {
                'total_checks': 0,
                'passed_checks': 0,
                'failed_checks': 0,
                'warning_checks': 0
            }
        }
        
        # 1. Analytics Code Category
        analytics_code = await self._validate_analytics_code(page, page_content, network_requests, analytics_events)
        validation_results['categories']['analytics_code'] = analytics_code
        validation_results['all_issues'].extend(analytics_code.get('issues', []))
        
        # 2. Technical Recommendation Category  
        technical_rec = await self._validate_technical_recommendation(page, page_content, analytics_events)
        validation_results['categories']['technical_recommendation'] = technical_rec
        validation_results['all_issues'].extend(technical_rec.get('issues', []))
        
        # 3. Form Tracking Category
        form_tracking = await self._validate_form_tracking(page, analytics_events)
        validation_results['categories']['form_tracking'] = form_tracking
        validation_results['all_issues'].extend(form_tracking.get('issues', []))
        
        # 4. Interaction Tracking Category
        interaction_tracking = await self._validate_interaction_tracking(page, analytics_events)
        validation_results['categories']['interaction_tracking'] = interaction_tracking
        validation_results['all_issues'].extend(interaction_tracking.get('issues', []))

        # 5. Performance Metrics Category
        performance_metrics = await self._validate_performance_metrics(page_content, analytics_events)
        validation_results['categories']['performance_metrics'] = performance_metrics
        validation_results['all_issues'].extend(performance_metrics.get('issues', []))
        
        # Calculate summary
        for category_results in validation_results['categories'].values():
            for check in category_results.get('checks', []):
                validation_results['summary']['total_checks'] += 1
                status = check.get('status', 'UNKNOWN')
                if status == 'PASS':
                    validation_results['summary']['passed_checks'] += 1
                elif status == 'FAIL':
                    validation_results['summary']['failed_checks'] += 1
                elif status == 'WARN':
                    validation_results['summary']['warning_checks'] += 1
        
        return validation_results
    
    async def _validate_analytics_code(self, page: Page, page_content: str, 
                                      network_requests: List[Dict], 
                                      analytics_events: List[Dict]) -> Dict[str, Any]:
        """
        Validate Analytics Code category:
        - AppMeasurement.js
        - No. Of. Launch Containers
        - Legacy DTM
        - Page Name Detection
        - No. Of. Suite IDs / RSID
        - Multiple Server Call Check
        - Tag Manager Detection
        - Hierarchy (hier1) and Language Props
        """
        
        result = {
            'category': 'Analytics Code',
            'checks': [],
            'issues': []
        }
        
        # 1. AppMeasurement.js Detection
        appmeasurement_check = await self._check_appmeasurement(page_content, network_requests)
        result['checks'].append(appmeasurement_check)
        if appmeasurement_check['status'] != 'PASS':
            result['issues'].append({
                'category': 'Analytics Code',
                'type': 'AppMeasurement.js',
                'severity': appmeasurement_check['status'],
                'issue': appmeasurement_check['issue'],
                'evidence': appmeasurement_check['evidence'],
                'recommendation': appmeasurement_check['recommendation']
            })
        
        # 2. Launch Containers Detection
        launch_check = await self._check_launch_containers(page, page_content, network_requests)
        result['checks'].append(launch_check)
        if launch_check['status'] != 'PASS':
            result['issues'].append({
                'category': 'Analytics Code',
                'type': 'No. Of. Launch Containers',
                'severity': launch_check['status'],
                'issue': launch_check['issue'],
                'evidence': launch_check['evidence'],
                'recommendation': launch_check['recommendation']
            })
        
        # 3. Legacy DTM Detection
        dtm_check = await self._check_legacy_dtm(page_content)
        result['checks'].append(dtm_check)
        if dtm_check['status'] == 'WARN':  # DTM is a warning issue
            result['issues'].append({
                'category': 'Analytics Code',
                'type': 'Legacy DTM',
                'severity': dtm_check['status'],
                'issue': dtm_check['issue'],
                'evidence': dtm_check['evidence'],
                'recommendation': dtm_check['recommendation']
            })
        
        # 4. Page Name Detection
        pagename_check = await self._check_page_name(analytics_events)
        result['checks'].append(pagename_check)
        if pagename_check['status'] != 'PASS':
            result['issues'].append({
                'category': 'Analytics Code',
                'type': 'Page Name Detection',
                'severity': pagename_check['status'],
                'issue': pagename_check['issue'],
                'evidence': pagename_check['evidence'],
                'recommendation': pagename_check['recommendation']
            })
        
        # 5. Suite IDs / RSID Detection
        rsid_check = await self._check_rsids(analytics_events)
        result['checks'].append(rsid_check)
        if rsid_check['status'] != 'PASS':
            result['issues'].append({
                'category': 'Analytics Code',
                'type': 'No. Of. Suite IDs / RSID',
                'severity': rsid_check['status'],
                'issue': rsid_check['issue'],
                'evidence': rsid_check['evidence'],
                'recommendation': rsid_check['recommendation']
            })
        
        # 6. Multiple Server Call Check
        server_call_check = await self._check_multiple_server_calls(analytics_events)
        result['checks'].append(server_call_check)
        if server_call_check['status'] != 'PASS':
            result['issues'].append({
                'category': 'Analytics Code',
                'type': 'Multiple Server Call Check',
                'severity': server_call_check['status'],
                'issue': server_call_check['issue'],
                'evidence': server_call_check['evidence'],
                'recommendation': server_call_check['recommendation']
            })
        
        # 7. Tag Manager Detection
        tag_manager_check = await self._check_tag_managers(page, page_content, network_requests)
        result['checks'].append(tag_manager_check)
        if tag_manager_check['status'] != 'PASS':
            result['issues'].append({
                'category': 'Analytics Code',
                'type': 'Tag Manager Detection',
                'severity': tag_manager_check['status'],
                'issue': tag_manager_check['issue'],
                'evidence': tag_manager_check['evidence'],
                'recommendation': tag_manager_check['recommendation']
            })

        # 8. Hierarchy (hier1) and Language Props
        hierarchy_lang_check = await self._check_hierarchy_language_props(analytics_events)
        result['checks'].append(hierarchy_lang_check)
        if hierarchy_lang_check['status'] != 'PASS':
            result['issues'].append({
                'category': 'Analytics Code',
                'type': 'Hierarchy and Language Props',
                'severity': hierarchy_lang_check['status'],
                'issue': hierarchy_lang_check['issue'],
                'evidence': hierarchy_lang_check['evidence'],
                'recommendation': hierarchy_lang_check['recommendation']
            })
        
        return result

    async def _validate_performance_metrics(self, page_content: str, analytics_events: List[Dict]) -> Dict[str, Any]:
        """Validate Performance Metrics category: getPageLoadTime / performance plugin presence"""
        result = {
            'category': 'Performance Metrics',
            'checks': [],
            'issues': []
        }

        perf_check = await self._check_performance_plugin(page_content, analytics_events)
        result['checks'].append(perf_check)
        if perf_check['status'] != 'PASS':
            result['issues'].append({
                'category': 'Performance Metrics',
                'type': 'Performance Plugin',
                'severity': perf_check['status'],
                'issue': perf_check['issue'],
                'evidence': perf_check['evidence'],
                'recommendation': perf_check['recommendation']
            })

        return result
    
    async def _validate_technical_recommendation(self, page: Page, page_content: str, 
                                                analytics_events: List[Dict]) -> Dict[str, Any]:
        """
        Validate Technical Recommendation category:
        - Error Page 404
        """
        
        result = {
            'category': 'Technical Recommendation',
            'checks': [],
            'issues': []
        }
        
        # Error Page 404 Check
        error_page_check = await self._check_error_page_404(page, page_content, analytics_events)
        result['checks'].append(error_page_check)
        if error_page_check['status'] != 'PASS':
            result['issues'].append({
                'category': 'Technical Recommendation',
                'type': 'Error Page 404',
                'severity': error_page_check['status'],
                'issue': error_page_check['issue'],
                'evidence': error_page_check['evidence'],
                'recommendation': error_page_check['recommendation']
            })
        
        return result
    
    async def _validate_form_tracking(self, page: Page, analytics_events: List[Dict]) -> Dict[str, Any]:
        """
        Validate Form Tracking category:
        - Form Discovery
        - Form Load
        - Form Start
        - Form Errors
        - Form Abandonment
        - Form Completion
        """
        
        result = {
            'category': 'Form Tracking',
            'checks': [],
            'issues': []
        }
        
        # 1. Form Discovery
        form_discovery_check = await self._check_form_discovery(page)
        result['checks'].append(form_discovery_check)
        if form_discovery_check['status'] != 'PASS':
            result['issues'].append({
                'category': 'Form Tracking',
                'type': 'Form Discovery',
                'severity': form_discovery_check['status'],
                'issue': form_discovery_check['issue'],
                'evidence': form_discovery_check['evidence'],
                'recommendation': form_discovery_check['recommendation']
            })
        
        # 2. Form Load Event
        form_load_check = await self._check_form_load_events(analytics_events)
        result['checks'].append(form_load_check)
        if form_load_check['status'] != 'PASS':
            result['issues'].append({
                'category': 'Form Tracking',
                'type': 'Form Load',
                'severity': form_load_check['status'],
                'issue': form_load_check['issue'],
                'evidence': form_load_check['evidence'],
                'recommendation': form_load_check['recommendation']
            })
        
        # 3. Form Start Event
        form_start_check = await self._check_form_start_events(analytics_events)
        result['checks'].append(form_start_check)
        if form_start_check['status'] != 'PASS':
            result['issues'].append({
                'category': 'Form Tracking',
                'type': 'Form Start',
                'severity': form_start_check['status'],
                'issue': form_start_check['issue'],
                'evidence': form_start_check['evidence'],
                'recommendation': form_start_check['recommendation']
            })
        
        # 4. Form Error Event
        form_error_check = await self._check_form_error_events(analytics_events)
        result['checks'].append(form_error_check)
        if form_error_check['status'] != 'PASS':
            result['issues'].append({
                'category': 'Form Tracking',
                'type': 'Form Errors',
                'severity': form_error_check['status'],
                'issue': form_error_check['issue'],
                'evidence': form_error_check['evidence'],
                'recommendation': form_error_check['recommendation']
            })
        
        # 5. Form Abandonment Event
        form_abandon_check = await self._check_form_abandonment_events(analytics_events)
        result['checks'].append(form_abandon_check)
        if form_abandon_check['status'] != 'PASS':
            result['issues'].append({
                'category': 'Form Tracking',
                'type': 'Form Abandonment',
                'severity': form_abandon_check['status'],
                'issue': form_abandon_check['issue'],
                'evidence': form_abandon_check['evidence'],
                'recommendation': form_abandon_check['recommendation']
            })
        
        # 6. Form Completion Event
        form_complete_check = await self._check_form_completion_events(analytics_events)
        result['checks'].append(form_complete_check)
        if form_complete_check['status'] != 'PASS':
            result['issues'].append({
                'category': 'Form Tracking',
                'type': 'Form Completion',
                'severity': form_complete_check['status'],
                'issue': form_complete_check['issue'],
                'evidence': form_complete_check['evidence'],
                'recommendation': form_complete_check['recommendation']
            })
        
        return result
    
    async def _validate_interaction_tracking(self, page: Page, analytics_events: List[Dict]) -> Dict[str, Any]:
        """
        Validate Interaction Tracking category:
        - Scroll Event Detection
        """
        
        result = {
            'category': 'Interaction Tracking',
            'checks': [],
            'issues': []
        }
        
        # Scroll Event Detection (using logic from scroll_logic/)
        scroll_check = await self._check_scroll_events(page, analytics_events)
        result['checks'].append(scroll_check)
        if scroll_check['status'] != 'PASS':
            result['issues'].append({
                'category': 'Interaction Tracking',
                'type': 'Scroll Event Detection',
                'severity': scroll_check['status'],
                'issue': scroll_check['issue'],
                'evidence': scroll_check['evidence'],
                'recommendation': scroll_check['recommendation']
            })
        
        return result
    
    # ==================== ANALYTICS CODE CHECK IMPLEMENTATIONS ====================
    
    async def _check_appmeasurement(self, page_content: str, network_requests: List[Dict]) -> Dict[str, Any]:
        """Check for AppMeasurement.js presence"""
        
        # Check for AppMeasurement.js in page source
        has_appmeasurement = bool(re.search(r'AppMeasurement(\.min)?\.js', page_content, re.IGNORECASE))
        
        # Check for b/ss/ requests (AppMeasurement signature)
        bss_requests = [req for req in network_requests if '/b/ss/' in req.get('url', '')]
        has_bss_requests = len(bss_requests) > 0
        
        # Check for s.account configuration
        has_config = bool(re.search(r's\.(account|trackingServer)\s*=', page_content, re.IGNORECASE))
        
        if has_appmeasurement or has_bss_requests or has_config:
            return {
                'check': 'AppMeasurement.js',
                'status': 'PASS',
                'issue': None,
                'evidence': [
                    f"AppMeasurement script: {'Yes' if has_appmeasurement else 'No'}",
                    f"b/ss/ requests: {len(bss_requests)}",
                    f"Configuration found: {'Yes' if has_config else 'No'}"
                ],
                'recommendation': 'AppMeasurement.js is properly implemented'
            }
        else:
            return {
                'check': 'AppMeasurement.js',
                'status': 'FAIL',
                'issue': 'AppMeasurement.js not detected on page',
                'evidence': ['No AppMeasurement script reference', 'No b/ss/ requests', 'No s.account configuration'],
                'recommendation': 'Implement AppMeasurement.js for Adobe Analytics tracking'
            }
    
    async def _check_launch_containers(self, page: Page, page_content: str, network_requests: List[Dict]) -> Dict[str, Any]:
        """Check for Adobe Launch containers"""
        
        # Check for Launch script in page source
        launch_scripts = re.findall(r'launch-[a-zA-Z0-9-]+\.min\.js', page_content, re.IGNORECASE)
        
        # Check for Launch network requests
        launch_requests = [req for req in network_requests 
                          if 'assets.adobedtm.com' in req.get('url', '') or 'assets.adobe.com' in req.get('url', '')]
        
        # Check for _satellite object
        try:
            has_satellite = await page.evaluate("() => typeof window._satellite !== 'undefined'")
        except:
            has_satellite = False
        
        container_count = len(set(launch_scripts))
        
        if container_count > 0 or len(launch_requests) > 0 or has_satellite:
            status = 'WARN' if container_count > 1 else 'PASS'
            issue = f"Multiple Launch containers detected ({container_count})" if container_count > 1 else None
            
            return {
                'check': 'Launch Containers',
                'status': status,
                'issue': issue,
                'evidence': [
                    f"Container count: {container_count}",
                    f"Launch requests: {len(launch_requests)}",
                    f"_satellite object: {'Present' if has_satellite else 'Not found'}"
                ],
                'recommendation': 'Use only one Launch container per environment' if container_count > 1 else 'Launch container properly configured'
            }
        else:
            return {
                'check': 'Launch Containers',
                'status': 'WARN',
                'issue': 'No Adobe Launch container detected',
                'evidence': ['No Launch scripts found', 'No Launch requests', '_satellite object not present'],
                'recommendation': 'Consider implementing Adobe Launch for tag management'
            }
    
    async def _check_legacy_dtm(self, page_content: str) -> Dict[str, Any]:
        """Check for Legacy DTM (should migrate to Launch)"""
        
        # Check for satelliteLib (legacy DTM)
        dtm_scripts = re.findall(r'satelliteLib-[a-zA-Z0-9-]+\.js', page_content, re.IGNORECASE)
        
        if len(dtm_scripts) > 0:
            return {
                'check': 'Legacy DTM',
                'status': 'WARN',
                'issue': 'Legacy DTM detected - should migrate to Adobe Launch',
                'evidence': [f"DTM scripts found: {len(dtm_scripts)}"],
                'recommendation': 'Migrate from DTM to Adobe Launch for better performance and modern features'
            }
        else:
            return {
                'check': 'Legacy DTM',
                'status': 'PASS',
                'issue': None,
                'evidence': ['No legacy DTM detected'],
                'recommendation': 'Using modern tag management solution'
            }
    
    async def _check_page_name(self, analytics_events: List[Dict]) -> Dict[str, Any]:
        """Check for meaningful pageName in analytics calls"""
        
        pagenames_found = []
        
        for event in analytics_events:
            url = event.get('url', '')
            if '/b/ss/' in url:
                # Parse URL parameters
                parsed_url = urlparse(url)
                params = parse_qs(parsed_url.query)
                
                # Check for gn or pageName parameter
                if 'gn' in params:
                    pagenames_found.append(params['gn'][0])
                elif 'pageName' in params:
                    pagenames_found.append(params['pageName'][0])
                
                # Check POST data if available
                post_data = event.get('post_data', {})
                if isinstance(post_data, dict):
                    if 'pageName' in post_data:
                        pagenames_found.append(post_data['pageName'])
                    if 'gn' in post_data:
                        pagenames_found.append(post_data['gn'])
        
        # Check if pageName is meaningful (not just URL or generic)
        meaningful_names = [name for name in pagenames_found 
                           if name and len(name) > 3 and not name.startswith('http') and name not in ['/', 'home', 'index']]
        
        if len(meaningful_names) > 0:
            return {
                'check': 'Page Name Detection',
                'status': 'PASS',
                'issue': None,
                'evidence': [f"Meaningful pageNames found: {meaningful_names[:3]}"],
                'recommendation': 'PageName is properly configured'
            }
        elif len(pagenames_found) > 0:
            return {
                'check': 'Page Name Detection',
                'status': 'WARN',
                'issue': 'Generic pageNames detected',
                'evidence': [f"PageNames found but not meaningful: {pagenames_found[:3]}"],
                'recommendation': 'Use more descriptive pageName values for better reporting'
            }
        else:
            return {
                'check': 'Page Name Detection',
                'status': 'FAIL',
                'issue': 'No pageName detected in analytics calls',
                'evidence': ['No pageName parameter found in requests'],
                'recommendation': 'Implement pageName tracking for page identification'
            }
    
    async def _check_rsids(self, analytics_events: List[Dict]) -> Dict[str, Any]:
        """Check for Report Suite IDs (RSID)"""
        
        rsids_found = set()
        
        for event in analytics_events:
            url = event.get('url', '')
            # Extract RSID from b/ss/ URL path
            match = re.search(r'/b/ss/([^/]+)/', url)
            if match:
                rsid = match.group(1)
                rsids_found.add(rsid)
        
        rsid_count = len(rsids_found)
        
        if rsid_count == 1:
            return {
                'check': 'Suite IDs / RSID',
                'status': 'PASS',
                'issue': None,
                'evidence': [f"Single RSID detected: {list(rsids_found)[0]}"],
                'recommendation': 'RSID configuration is correct'
            }
        elif rsid_count > 1:
            return {
                'check': 'Suite IDs / RSID',
                'status': 'WARN',
                'issue': f"Multiple RSIDs detected ({rsid_count})",
                'evidence': [f"RSIDs: {list(rsids_found)}"],
                'recommendation': 'Verify that multiple RSIDs are intentional for multi-suite tagging'
            }
        else:
            return {
                'check': 'Suite IDs / RSID',
                'status': 'FAIL',
                'issue': 'No RSID detected in analytics calls',
                'evidence': ['No b/ss/ requests with RSID found'],
                'recommendation': 'Verify analytics implementation and RSID configuration'
            }
    
    async def _check_multiple_server_calls(self, analytics_events: List[Dict]) -> Dict[str, Any]:
        """Check for multiple duplicate server calls"""
        
        # Count page view calls (s.t() calls)
        pageview_calls = []
        
        for event in analytics_events:
            url = event.get('url', '')
            if '/b/ss/' in url:
                # Check if it's a page view call (not link tracking)
                parsed_url = urlparse(url)
                params = parse_qs(parsed_url.query)
                
                # Page view calls have pageName but no pe (page event) parameter
                if 'pe' not in params and 'pev2' not in params:
                    pageview_calls.append(event)
        
        call_count = len(pageview_calls)
        
        if call_count == 1:
            return {
                'check': 'Multiple Server Call Check',
                'status': 'PASS',
                'issue': None,
                'evidence': [f"Single page view call detected"],
                'recommendation': 'Server call configuration is optimal'
            }
        elif call_count > 1:
            return {
                'check': 'Multiple Server Call Check',
                'status': 'WARN',
                'issue': f"Multiple page view calls detected ({call_count})",
                'evidence': [f"Page view calls: {call_count}"],
                'recommendation': 'Review implementation to prevent duplicate s.t() calls on page load'
            }
        else:
            return {
                'check': 'Multiple Server Call Check',
                'status': 'FAIL',
                'issue': 'No page view calls detected',
                'evidence': ['No s.t() page view calls found'],
                'recommendation': 'Implement s.t() call for page view tracking'
            }
    
    async def _check_tag_managers(self, page: Page, page_content: str, network_requests: List[Dict]) -> Dict[str, Any]:
        """Check for Tag Management Systems (Adobe Launch, GTM, etc.)"""
        
        tag_managers = []
        
        # Check for Adobe Launch
        if re.search(r'launch-[a-zA-Z0-9-]+\.min\.js', page_content, re.IGNORECASE) or \
           any('assets.adobedtm.com' in req.get('url', '') for req in network_requests):
            tag_managers.append('Adobe Launch')
        
        # Check for Google Tag Manager
        if re.search(r'googletagmanager\.com/gtm\.js', page_content, re.IGNORECASE) or \
           any('googletagmanager.com' in req.get('url', '') for req in network_requests):
            tag_managers.append('Google Tag Manager')
        
        # Check for Tealium
        if re.search(r'tealium', page_content, re.IGNORECASE):
            tag_managers.append('Tealium')
        
        if len(tag_managers) > 0:
            status = 'WARN' if len(tag_managers) > 1 else 'PASS'
            issue = f"Multiple tag managers detected ({len(tag_managers)})" if len(tag_managers) > 1 else None
            
            return {
                'check': 'Tag Manager Detection',
                'status': status,
                'issue': issue,
                'evidence': [f"Tag managers: {', '.join(tag_managers)}"],
                'recommendation': 'Use single tag manager to avoid conflicts' if len(tag_managers) > 1 else 'Tag manager properly configured'
            }
        else:
            return {
                'check': 'Tag Manager Detection',
                'status': 'WARN',
                'issue': 'No tag manager detected',
                'evidence': ['No tag management system found'],
                'recommendation': 'Consider implementing a tag management system for easier tag deployment'
            }

    async def _check_hierarchy_language_props(self, analytics_events: List[Dict]) -> Dict[str, Any]:
        """Check for hierarchy (hier1) and language properties in analytics payloads"""
        found_hierarchy = False
        found_language = False

        for event in analytics_events:
            url = event.get('url', '') or ''
            if '/b/ss/' not in url:
                continue
            # Query params
            try:
                parsed_url = urlparse(url)
                params = parse_qs(parsed_url.query)
            except Exception:
                params = {}
            post_data = event.get('post_data', {}) if isinstance(event.get('post_data', {}), dict) else {}

            # Detect hierarchy keys like hier1 or h1
            if 'hier1' in params or 'hier1' in post_data or 'h1' in params or 'h1' in post_data:
                found_hierarchy = True

            # Detect language props common names
            for key in ['language', 'lang', 'propLanguage', 'c.language']:
                if key in params or key in post_data:
                    found_language = True
                    break

        if found_hierarchy and found_language:
            return {
                'check': 'Hierarchy & Language Props',
                'status': 'PASS',
                'issue': None,
                'evidence': ['hier1/h1 present', 'language/lang present'],
                'recommendation': 'Hierarchy and language properties are present'
            }
        elif found_hierarchy or found_language:
            missing = 'language' if found_hierarchy and not found_language else 'hierarchy'
            return {
                'check': 'Hierarchy & Language Props',
                'status': 'WARN',
                'issue': f'Missing {missing} property',
                'evidence': [f"Hierarchy present: {found_hierarchy}", f"Language present: {found_language}"],
                'recommendation': f'Ensure both hier1 and language props are populated'
            }
        else:
            return {
                'check': 'Hierarchy & Language Props',
                'status': 'FAIL',
                'issue': 'hier1 and language props not detected',
                'evidence': ['No hierarchy or language properties found in analytics payloads'],
                'recommendation': 'Populate hier1 and language properties for hierarchy and locale consistency'
            }

    async def _check_performance_plugin(self, page_content: str, analytics_events: List[Dict]) -> Dict[str, Any]:
        """Detect getPageLoadTime/performance plugin presence via source or analytics calls"""
        # Look for plugin function or signatures in source
        has_plugin_source = bool(re.search(r'getPageLoadTime|getpageloadtime|pageLoadTime', page_content, re.IGNORECASE))

        # Look for timing variables in analytics calls
        timing_keys = {'getPageLoadTime', 'pageLoadTime', 't_time', 'pageload', 'performance'}
        found_in_calls = False
        for event in analytics_events:
            url = event.get('url', '') or ''
            if '/b/ss/' not in url:
                continue
            try:
                parsed_url = urlparse(url)
                params = parse_qs(parsed_url.query)
            except Exception:
                params = {}
            post_data = event.get('post_data', {}) if isinstance(event.get('post_data', {}), dict) else {}
            keys = set(params.keys()) | set(post_data.keys())
            if any(k in keys for k in timing_keys):
                found_in_calls = True
                break

        if has_plugin_source or found_in_calls:
            return {
                'check': 'Performance Plugin',
                'status': 'PASS',
                'issue': None,
                'evidence': [f"Plugin in source: {has_plugin_source}", f"Timing vars in calls: {found_in_calls}"],
                'recommendation': 'Performance tracking is present'
            }
        else:
            return {
                'check': 'Performance Plugin',
                'status': 'FAIL',
                'issue': 'No performance plugin detected',
                'evidence': ['No getPageLoadTime or timing variables found'],
                'recommendation': 'Implement getPageLoadTime or equivalent to track page load performance'
            }
    
    # ==================== TECHNICAL RECOMMENDATION CHECK IMPLEMENTATIONS ====================
    
    async def _check_error_page_404(self, page: Page, page_content: str, analytics_events: List[Dict]) -> Dict[str, Any]:
        """Check for proper 404 error page tagging"""
        
        # Check if this is a 404 page
        is_404 = False
        
        # Method 1: Check page title
        try:
            title = await page.title()
            if '404' in title or 'not found' in title.lower() or 'error' in title.lower():
                is_404 = True
        except:
            pass
        
        # Method 2: Check page content
        if re.search(r'\b(404|page not found|not found|error)\b', page_content, re.IGNORECASE):
            is_404 = True
        
        # If not a 404 page, mark as N/A
        if not is_404:
            return {
                'check': 'Error Page 404',
                'status': 'PASS',
                'issue': None,
                'evidence': ['Not an error page'],
                'recommendation': 'N/A - Page is not a 404 error page'
            }
        
        # Check if pageType="errorPage" is set in analytics
        has_error_tagging = False
        
        for event in analytics_events:
            url = event.get('url', '')
            if '/b/ss/' in url:
                parsed_url = urlparse(url)
                params = parse_qs(parsed_url.query)
                
                # Check for pageType=errorPage
                if 'pageType' in params and 'errorPage' in str(params['pageType']):
                    has_error_tagging = True
                elif 'gt' in params and 'errorPage' in str(params['gt']):
                    has_error_tagging = True
                
                # Check POST data
                post_data = event.get('post_data', {})
                if isinstance(post_data, dict):
                    if post_data.get('pageType') == 'errorPage' or post_data.get('gt') == 'errorPage':
                        has_error_tagging = True
        
        if has_error_tagging:
            return {
                'check': 'Error Page 404',
                'status': 'PASS',
                'issue': None,
                'evidence': ['404 page detected', 'pageType=errorPage is set'],
                'recommendation': 'Error page is properly tagged'
            }
        else:
            return {
                'check': 'Error Page 404',
                'status': 'FAIL',
                'issue': '404 page detected but pageType=errorPage not set',
                'evidence': ['404 page detected', 'pageType=errorPage not found in analytics calls'],
                'recommendation': 'Set pageType="errorPage" on 404 error pages for proper tracking'
            }
    
    # ==================== FORM TRACKING CHECK IMPLEMENTATIONS ====================
    
    async def _check_form_discovery(self, page: Page) -> Dict[str, Any]:
        """Check for form presence on page"""
        
        try:
            # Get all forms on page
            forms = await page.query_selector_all('form')
            form_count = len(forms)
            
            if form_count > 0:
                # Get form details
                form_details = []
                for i, form in enumerate(forms[:5]):  # Limit to first 5
                    try:
                        form_id = await form.get_attribute('id') or f'form-{i+1}'
                        form_name = await form.get_attribute('name') or 'unnamed'
                        form_details.append(f"{form_id} ({form_name})")
                    except:
                        pass
                
                return {
                    'check': 'Form Discovery',
                    'status': 'PASS',
                    'issue': None,
                    'evidence': [f"{form_count} form(s) detected", f"Forms: {', '.join(form_details[:3])}"],
                    'recommendation': 'Forms detected - ensure proper form tracking is implemented'
                }
            else:
                return {
                    'check': 'Form Discovery',
                    'status': 'PASS',
                    'issue': None,
                    'evidence': ['No forms detected on this page'],
                    'recommendation': 'N/A - No forms on this page'
                }
        except Exception as e:
            return {
                'check': 'Form Discovery',
                'status': 'UNKNOWN',
                'issue': f'Error checking for forms: {str(e)}',
                'evidence': ['Form detection failed'],
                'recommendation': 'Manual review required'
            }
    
    async def _check_form_load_events(self, analytics_events: List[Dict]) -> Dict[str, Any]:
        """Check for form load event tracking"""
        
        # Look for form load events in analytics calls
        form_load_events = []
        
        for event in analytics_events:
            url = event.get('url', '')
            if '/b/ss/' in url:
                # Check for form load indicators
                if 'formLoad' in url or 'form_load' in url:
                    form_load_events.append(event)
                
                # Check parameters
                parsed_url = urlparse(url)
                params = parse_qs(parsed_url.query)
                
                # Check for event or eVar containing "formLoad"
                for key, value in params.items():
                    value_str = str(value).lower()
                    if 'formload' in value_str or 'form_load' in value_str or 'form load' in value_str:
                        form_load_events.append(event)
                        break
        
        if len(form_load_events) > 0:
            return {
                'check': 'Form Load',
                'status': 'PASS',
                'issue': None,
                'evidence': [f"Form load events detected: {len(form_load_events)}"],
                'recommendation': 'Form load tracking is implemented'
            }
        else:
            return {
                'check': 'Form Load',
                'status': 'FAIL',
                'issue': 'No form load events detected',
                'evidence': ['No form load tracking found in analytics calls'],
                'recommendation': 'Implement form load event tracking to capture when forms are displayed'
            }
    
    async def _check_form_start_events(self, analytics_events: List[Dict]) -> Dict[str, Any]:
        """Check for form start/interaction event tracking"""
        
        form_start_events = []
        
        for event in analytics_events:
            url = event.get('url', '')
            if '/b/ss/' in url:
                # Check for form start indicators
                if any(keyword in url.lower() for keyword in ['formstart', 'form_start', 'form start', 'forminteraction']):
                    form_start_events.append(event)
                
                # Check parameters
                parsed_url = urlparse(url)
                params = parse_qs(parsed_url.query)
                
                for key, value in params.items():
                    value_str = str(value).lower()
                    if any(keyword in value_str for keyword in ['formstart', 'form_start', 'form start', 'form interaction']):
                        form_start_events.append(event)
                        break
        
        if len(form_start_events) > 0:
            return {
                'check': 'Form Start',
                'status': 'PASS',
                'issue': None,
                'evidence': [f"Form start events detected: {len(form_start_events)}"],
                'recommendation': 'Form start tracking is implemented'
            }
        else:
            return {
                'check': 'Form Start',
                'status': 'FAIL',
                'issue': 'No form start events detected',
                'evidence': ['No form start/interaction tracking found'],
                'recommendation': 'Implement form start event tracking to capture when users begin interacting with forms'
            }
    
    async def _check_form_error_events(self, analytics_events: List[Dict]) -> Dict[str, Any]:
        """Check for form error/validation event tracking"""
        
        form_error_events = []
        
        for event in analytics_events:
            url = event.get('url', '')
            if '/b/ss/' in url:
                # Check for form error indicators
                if any(keyword in url.lower() for keyword in ['formerror', 'form_error', 'formvalidation', 'form_validation']):
                    form_error_events.append(event)
                
                # Check parameters
                parsed_url = urlparse(url)
                params = parse_qs(parsed_url.query)
                
                for key, value in params.items():
                    value_str = str(value).lower()
                    if any(keyword in value_str for keyword in ['formerror', 'form_error', 'form error', 'validation error']):
                        form_error_events.append(event)
                        break
        
        if len(form_error_events) > 0:
            return {
                'check': 'Form Errors',
                'status': 'PASS',
                'issue': None,
                'evidence': [f"Form error events detected: {len(form_error_events)}"],
                'recommendation': 'Form error tracking is implemented'
            }
        else:
            return {
                'check': 'Form Errors',
                'status': 'FAIL',
                'issue': 'No form error events detected',
                'evidence': ['No form error/validation tracking found'],
                'recommendation': 'Implement form error event tracking to capture validation errors'
            }
    
    async def _check_form_abandonment_events(self, analytics_events: List[Dict]) -> Dict[str, Any]:
        """Check for form abandonment/drop event tracking"""
        
        form_abandon_events = []
        
        for event in analytics_events:
            url = event.get('url', '')
            if '/b/ss/' in url:
                # Check for form abandonment indicators
                if any(keyword in url.lower() for keyword in ['formabandon', 'form_abandon', 'formdrop', 'form_drop']):
                    form_abandon_events.append(event)
                
                # Check parameters
                parsed_url = urlparse(url)
                params = parse_qs(parsed_url.query)
                
                for key, value in params.items():
                    value_str = str(value).lower()
                    if any(keyword in value_str for keyword in ['formabandon', 'form_abandon', 'form abandon', 'form drop']):
                        form_abandon_events.append(event)
                        break
        
        if len(form_abandon_events) > 0:
            return {
                'check': 'Form Abandonment',
                'status': 'PASS',
                'issue': None,
                'evidence': [f"Form abandonment events detected: {len(form_abandon_events)}"],
                'recommendation': 'Form abandonment tracking is implemented'
            }
        else:
            return {
                'check': 'Form Abandonment',
                'status': 'FAIL',
                'issue': 'No form abandonment events detected',
                'evidence': ['No form abandonment tracking found'],
                'recommendation': 'Implement form abandonment event tracking to capture when users leave forms incomplete'
            }
    
    async def _check_form_completion_events(self, analytics_events: List[Dict]) -> Dict[str, Any]:
        """Check for form completion/submission event tracking"""
        
        form_complete_events = []
        
        for event in analytics_events:
            url = event.get('url', '')
            if '/b/ss/' in url:
                # Check for form completion indicators
                if any(keyword in url.lower() for keyword in ['formcomplete', 'form_complete', 'formsubmit', 'form_submit']):
                    form_complete_events.append(event)
                
                # Check parameters
                parsed_url = urlparse(url)
                params = parse_qs(parsed_url.query)
                
                for key, value in params.items():
                    value_str = str(value).lower()
                    if any(keyword in value_str for keyword in ['formcomplete', 'form_complete', 'form complete', 'form submit']):
                        form_complete_events.append(event)
                        break
        
        if len(form_complete_events) > 0:
            return {
                'check': 'Form Completion',
                'status': 'PASS',
                'issue': None,
                'evidence': [f"Form completion events detected: {len(form_complete_events)}"],
                'recommendation': 'Form completion tracking is implemented'
            }
        else:
            return {
                'check': 'Form Completion',
                'status': 'FAIL',
                'issue': 'No form completion events detected',
                'evidence': ['No form completion tracking found'],
                'recommendation': 'Implement form completion event tracking to capture successful form submissions'
            }
    
    # ==================== INTERACTION TRACKING CHECK IMPLEMENTATIONS ====================
    
    async def _check_scroll_events(self, page: Page, analytics_events: List[Dict]) -> Dict[str, Any]:
        """
        Check for scroll depth tracking using logic from scroll_logic/scroll_depth_analyzer.py
        Implements comprehensive scroll detection for Adobe Analytics, GTM/GA, and WebSDK
        """
        
        scroll_events = []
        thresholds_detected = set()
        
        # Check for scroll depth tracking in analytics calls
        for event in analytics_events:
            url = event.get('url', '')
            
            # Adobe Analytics scroll detection
            if '/b/ss/' in url:
                parsed_url = urlparse(url)
                params = parse_qs(parsed_url.query)
                
                # Method 1: Check for scroll-related link tracking (pe=lnk_o with scroll in linkName)
                if params.get('pe', [''])[0] == 'lnk_o':
                    link_name = params.get('pev2', [''])[0].lower()
                    if 'scroll' in link_name:
                        scroll_events.append(event)
                        # Extract threshold if present
                        threshold_match = re.search(r'(\d+)%?', link_name)
                        if threshold_match:
                            thresholds_detected.add(int(threshold_match.group(1)))
                
                # Method 2: Check for getPercentPageViewed plugin parameters
                scroll_params = ['initialPercent', 'highestPercent', 'foldsAvailable', 'foldsSeen', 'finalPercent']
                if any(param in url for param in scroll_params):
                    scroll_events.append(event)
                    if 'highestPercent' in params:
                        try:
                            threshold = int(params['highestPercent'][0])
                            thresholds_detected.add(threshold)
                        except:
                            pass
                
                # Method 3: Check eVars/props for scroll depth values
                for key, value in params.items():
                    if key.startswith(('eVar', 'v', 'c', 'prop')):
                        value_str = str(value).lower()
                        if 'scroll' in value_str or 'depth' in value_str:
                            scroll_events.append(event)
                            # Extract percentages
                            percent_matches = re.findall(r'(\d+)%', value_str)
                            thresholds_detected.update([int(p) for p in percent_matches])
            
            # GTM/GA scroll detection
            elif any(domain in url for domain in ['google-analytics.com', 'googletagmanager.com']):
                parsed_url = urlparse(url)
                params = parse_qs(parsed_url.query)
                
                # Method 1: GA4 event name
                event_name = params.get('en', params.get('event_name', ['']))[0]
                if 'scroll' in event_name.lower():
                    scroll_events.append(event)
                
                # Method 2: Check for percent_scrolled parameter
                for key in params.keys():
                    if 'percent_scrolled' in key.lower() or 'scroll_depth' in key.lower():
                        scroll_events.append(event)
                        break
                
                # Method 3: Universal Analytics - event category/action/label
                event_action = params.get('ea', params.get('event_action', ['']))[0]
                event_category = params.get('ec', params.get('event_category', ['']))[0]
                if 'scroll' in event_action.lower() or 'scroll' in event_category.lower():
                    scroll_events.append(event)
            
            # WebSDK scroll detection
            elif any(domain in url for domain in ['edge.adobedc.net', 'adobedc.net']):
                # Check for WebSDK scroll events in post data
                post_data = event.get('post_data', {})
                if isinstance(post_data, dict):
                    # Look for webInteraction.name containing scroll
                    if 'scroll' in json.dumps(post_data).lower():
                        scroll_events.append(event)
        
        # Results
        if len(scroll_events) > 0:
            evidence = [
                f"Scroll events detected: {len(scroll_events)}",
            ]
            if thresholds_detected:
                evidence.append(f"Thresholds: {sorted(list(thresholds_detected))}")
            
            return {
                'check': 'Scroll Event Detection',
                'status': 'PASS',
                'issue': None,
                'evidence': evidence,
                'recommendation': 'Scroll depth tracking is properly implemented'
            }
        else:
            return {
                'check': 'Scroll Event Detection',
                'status': 'FAIL',
                'issue': 'No scroll depth tracking detected',
                'evidence': ['No scroll events found in analytics calls'],
                'recommendation': 'Implement scroll depth tracking to measure content engagement (recommended thresholds: 25%, 50%, 75%, 100%)'
            }

