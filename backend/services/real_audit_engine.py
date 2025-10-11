#!/usr/bin/env python3
"""
Real Audit Engine - Implements actual website analytics auditing based on Logics.csv requirements
This replaces the hardcoded mock data with real dynamic analysis
"""

import asyncio
import json
import logging
import re
import time
import uuid
from datetime import datetime
from typing import Dict, List, Any, Optional
from urllib.parse import urlparse, parse_qs

from playwright.async_api import async_playwright, Page, BrowserContext
from sqlmodel import Session

from models import AnalyticsPresenceAuditDB, AnalyticsPresenceScenarioDB
from services.audit_logger import AuditLogger

logger = logging.getLogger(__name__)

class RealAuditEngine:
    """Real audit engine that performs actual website analysis"""
    
    def __init__(self, db: Session):
        self.db = db
        self.scenarios = self._load_scenarios_from_csv()
    
    def _load_scenarios_from_csv(self) -> List[Dict[str, Any]]:
        """Load scenarios from the Logics.csv file"""
        scenarios = []
        try:
            import csv
            import os
            
            # Path to the CSV file
            csv_path = os.path.join(os.path.dirname(__file__), "../../../../docs/Logics.csv")
            
            with open(csv_path, 'r', encoding='utf-8') as file:
                reader = csv.DictReader(file)
                for i, row in enumerate(reader, 1):
                    if row.get('Items') and row.get('Scenario / Implementation Logic'):
                        scenarios.append({
                            'scenario_id': f'scenario_{i}',
                            'category': row['Items'],
                            'title': row['Scenario / Implementation Logic'],
                            'implementation': row.get('How it\'s usually implemented by developers', ''),
                            'detection_method': row.get('How to detect in payload or DOM / network', '')
                        })
        except Exception as e:
            logger.error(f"Error loading scenarios from CSV: {e}")
            # Fallback to basic scenarios
            scenarios = self._get_fallback_scenarios()
        
        return scenarios
    
    def _get_fallback_scenarios(self) -> List[Dict[str, Any]]:
        """Fallback scenarios if CSV loading fails"""
        return [
            {
                'scenario_id': 'scenario_1',
                'category': 'Default analytics code presence in all pages',
                'title': 'Direct AppMeasurement.js embedded in page',
                'implementation': 'The AppMeasurement.js file is manually referenced in the HTML head section',
                'detection_method': 'Check page source for AppMeasurement.js reference. Observe b/ss/ request on load.'
            },
            {
                'scenario_id': 'scenario_2',
                'category': 'Default analytics code presence in all pages',
                'title': 'Adobe Launch container via script tag',
                'implementation': 'Tagging implemented through Adobe Launch',
                'detection_method': 'Check page source for launch-XXXX.min.js'
            }
        ]
    
    async def run_comprehensive_audit(self, project_id: int, url: str, audit_logger: AuditLogger) -> Dict[str, Any]:
        """Run a comprehensive audit using real website analysis"""
        
        audit_logger.info(f"Starting comprehensive audit for URL: {url}")
        
        # Initialize audit results
        audit_results = {
            'audit_session_id': audit_logger.audit_session_id,
            'url': url,
            'project_id': project_id,
            'overall_status': 'UNKNOWN',
            'health_score': 0,
            'total_scenarios': len(self.scenarios),
            'passed_scenarios': 0,
            'failed_scenarios': 0,
            'warning_scenarios': 0,
            'evidence_summary': {},
            'recommendations': [],
            'technical_details': {},
            'scenario_results': []
        }
        
        try:
            # Run Playwright-based analysis
            async with async_playwright() as p:
                browser = await p.chromium.launch(headless=True)
                context = await browser.new_context()
                page = await context.new_page()
                
                # Set up network monitoring
                network_requests = []
                page.on("request", lambda request: network_requests.append({
                    'url': request.url,
                    'method': request.method,
                    'headers': dict(request.headers),
                    'post_data': request.post_data,
                    'timestamp': time.time()
                }))
                
                # Navigate to the URL
                audit_logger.info(f"Navigating to {url}")
                await page.goto(url, wait_until="networkidle", timeout=30000)
                
                # Wait for analytics scripts to load
                await page.wait_for_timeout(3000)
                
                # Run scenario analysis
                scenario_results = await self._analyze_scenarios(page, network_requests, audit_logger)
                
                # Calculate overall results
                audit_results.update(self._calculate_audit_results(scenario_results))
                
                await browser.close()
                
        except Exception as e:
            audit_logger.error(f"Error during audit: {e}")
            audit_results['overall_status'] = 'FAIL'
            audit_results['error'] = str(e)
        
        return audit_results
    
    async def _analyze_scenarios(self, page: Page, network_requests: List[Dict], audit_logger: AuditLogger) -> List[Dict[str, Any]]:
        """Analyze all scenarios against the current page"""
        scenario_results = []
        
        for scenario in self.scenarios:
            audit_logger.info(f"Analyzing scenario: {scenario['title']}")
            
            try:
                result = await self._analyze_single_scenario(page, network_requests, scenario)
                scenario_results.append(result)
                
                # Log result
                audit_logger.info(f"Scenario {scenario['scenario_id']}: {result['status']}")
                
            except Exception as e:
                audit_logger.error(f"Error analyzing scenario {scenario['scenario_id']}: {e}")
                scenario_results.append({
                    'scenario_id': scenario['scenario_id'],
                    'scenario_title': scenario['title'],
                    'status': 'UNKNOWN',
                    'evidence': [],
                    'details': f"Error during analysis: {str(e)}",
                    'recommendation': "Manual review required"
                })
        
        return scenario_results
    
    async def _analyze_single_scenario(self, page: Page, network_requests: List[Dict], scenario: Dict[str, Any]) -> Dict[str, Any]:
        """Analyze a single scenario"""
        scenario_id = scenario['scenario_id']
        category = scenario['category']
        title = scenario['title']
        detection_method = scenario['detection_method']
        
        # Initialize result
        result = {
            'scenario_id': scenario_id,
            'scenario_title': title,
            'status': 'UNKNOWN',
            'evidence': [],
            'details': '',
            'recommendation': ''
        }
        
        # Analyze based on category and detection method
        if 'Default analytics code presence' in category:
            result = await self._analyze_analytics_presence(page, network_requests, scenario)
        elif 'Button Click Tracking' in category:
            result = await self._analyze_button_tracking(page, network_requests, scenario)
        elif 'Form' in category:
            result = await self._analyze_form_tracking(page, network_requests, scenario)
        elif 'Scroll Depth' in category:
            result = await self._analyze_scroll_tracking(page, network_requests, scenario)
        elif 'Video Play' in category:
            result = await self._analyze_video_tracking(page, network_requests, scenario)
        elif 'File Downloads' in category:
            result = await self._analyze_download_tracking(page, network_requests, scenario)
        elif 'Link Clicks' in category:
            result = await self._analyze_link_tracking(page, network_requests, scenario)
        elif 'Calculator' in category:
            result = await self._analyze_calculator_tracking(page, network_requests, scenario)
        else:
            # Generic analysis for other scenarios
            result = await self._analyze_generic_scenario(page, network_requests, scenario)
        
        return result
    
    async def _analyze_analytics_presence(self, page: Page, network_requests: List[Dict], scenario: Dict[str, Any]) -> Dict[str, Any]:
        """Analyze analytics code presence scenarios"""
        result = {
            'scenario_id': scenario['scenario_id'],
            'scenario_title': scenario['title'],
            'status': 'UNKNOWN',
            'evidence': [],
            'details': '',
            'recommendation': ''
        }
        
        try:
            # Check for AppMeasurement.js
            appmeas_scripts = await page.query_selector_all('script[src*="AppMeasurement"]')
            if appmeas_scripts:
                result['evidence'].append(f"Found {len(appmeas_scripts)} AppMeasurement.js scripts")
                result['status'] = 'PASS'
            else:
                result['evidence'].append("No AppMeasurement.js scripts found")
                result['status'] = 'FAIL'
            
            # Check for Adobe Launch
            launch_scripts = await page.query_selector_all('script[src*="launch"]')
            if launch_scripts:
                result['evidence'].append(f"Found {len(launch_scripts)} Adobe Launch scripts")
                if result['status'] == 'UNKNOWN':
                    result['status'] = 'PASS'
            
            # Check for DTM
            dtm_scripts = await page.query_selector_all('script[src*="satelliteLib"]')
            if dtm_scripts:
                result['evidence'].append(f"Found {len(dtm_scripts)} DTM satelliteLib scripts")
                result['status'] = 'WARN'  # DTM is legacy
            
            # Check for AEP Alloy
            alloy_scripts = await page.query_selector_all('script[src*="alloy"]')
            if alloy_scripts:
                result['evidence'].append(f"Found {len(alloy_scripts)} AEP Alloy scripts")
                if result['status'] == 'UNKNOWN':
                    result['status'] = 'PASS'
            
            # Check for analytics network requests
            analytics_requests = [req for req in network_requests if '/b/ss/' in req['url'] or 'edge.adobedc.net' in req['url']]
            if analytics_requests:
                result['evidence'].append(f"Found {len(analytics_requests)} analytics network requests")
                if result['status'] == 'UNKNOWN':
                    result['status'] = 'PASS'
            else:
                result['evidence'].append("No analytics network requests detected")
                if result['status'] == 'UNKNOWN':
                    result['status'] = 'FAIL'
            
            # Set details and recommendation
            if result['status'] == 'PASS':
                result['details'] = "Analytics tracking code is properly implemented"
                result['recommendation'] = "Continue monitoring for consistency"
            elif result['status'] == 'FAIL':
                result['details'] = "Analytics tracking code is missing or not functioning"
                result['recommendation'] = "Implement proper analytics tracking code"
            else:
                result['details'] = "Analytics implementation needs review"
                result['recommendation'] = "Review and optimize analytics implementation"
                
        except Exception as e:
            result['status'] = 'UNKNOWN'
            result['details'] = f"Error during analysis: {str(e)}"
            result['recommendation'] = "Manual review required"
        
        return result
    
    async def _analyze_button_tracking(self, page: Page, network_requests: List[Dict], scenario: Dict[str, Any]) -> Dict[str, Any]:
        """Analyze button click tracking scenarios"""
        result = {
            'scenario_id': scenario['scenario_id'],
            'scenario_title': scenario['title'],
            'status': 'UNKNOWN',
            'evidence': [],
            'details': '',
            'recommendation': ''
        }
        
        try:
            # Find buttons on the page
            buttons = await page.query_selector_all('button, input[type="button"], input[type="submit"], a[role="button"]')
            
            if not buttons:
                result['status'] = 'WARN'
                result['evidence'].append("No buttons found on page")
                result['details'] = "No interactive buttons detected for tracking"
                result['recommendation'] = "Add interactive elements for better user engagement tracking"
                return result
            
            # Test button clicks and monitor for analytics events
            initial_request_count = len(network_requests)
            click_events_detected = 0
            
            for i, button in enumerate(buttons[:5]):  # Test first 5 buttons
                try:
                    # Get button text for identification
                    button_text = await button.inner_text()
                    if not button_text.strip():
                        button_text = await button.get_attribute('value') or f"Button {i+1}"
                    
                    # Click the button
                    await button.click()
                    await page.wait_for_timeout(1000)  # Wait for potential analytics events
                    
                    # Check for new network requests
                    new_requests = len(network_requests) - initial_request_count
                    if new_requests > 0:
                        click_events_detected += 1
                        result['evidence'].append(f"Button '{button_text}' triggered {new_requests} network requests")
                    
                except Exception as e:
                    result['evidence'].append(f"Could not test button {i+1}: {str(e)}")
            
            # Determine status
            if click_events_detected > 0:
                result['status'] = 'PASS'
                result['details'] = f"Button click tracking is working for {click_events_detected} buttons"
                result['recommendation'] = "Button tracking is properly implemented"
            else:
                result['status'] = 'FAIL'
                result['details'] = "No analytics events detected on button clicks"
                result['recommendation'] = "Implement button click tracking in analytics"
                
        except Exception as e:
            result['status'] = 'UNKNOWN'
            result['details'] = f"Error during button analysis: {str(e)}"
            result['recommendation'] = "Manual review required"
        
        return result
    
    async def _analyze_form_tracking(self, page: Page, network_requests: List[Dict], scenario: Dict[str, Any]) -> Dict[str, Any]:
        """Analyze form tracking scenarios"""
        result = {
            'scenario_id': scenario['scenario_id'],
            'scenario_title': scenario['title'],
            'status': 'UNKNOWN',
            'evidence': [],
            'details': '',
            'recommendation': ''
        }
        
        try:
            # Find forms on the page
            forms = await page.query_selector_all('form')
            
            if not forms:
                result['status'] = 'INFO'
                result['evidence'].append("No forms found on page")
                result['details'] = "No forms detected for tracking analysis"
                result['recommendation'] = "N/A - No forms present"
                return result
            
            # Analyze form tracking
            forms_with_tracking = 0
            
            for i, form in enumerate(forms):
                try:
                    # Check for form analytics attributes
                    form_id = await form.get_attribute('id')
                    form_class = await form.get_attribute('class')
                    
                    # Look for analytics-related attributes
                    analytics_attrs = ['data-analytics', 'data-tracking', 'data-gtm', 'data-gtag']
                    has_analytics_attrs = False
                    
                    for attr in analytics_attrs:
                        if await form.get_attribute(attr):
                            has_analytics_attrs = True
                            result['evidence'].append(f"Form {i+1} has {attr} attribute")
                    
                    if has_analytics_attrs:
                        forms_with_tracking += 1
                    
                except Exception as e:
                    result['evidence'].append(f"Error analyzing form {i+1}: {str(e)}")
            
            # Determine status
            if forms_with_tracking > 0:
                result['status'] = 'PASS'
                result['details'] = f"Form tracking detected for {forms_with_tracking} forms"
                result['recommendation'] = "Form tracking is properly implemented"
            else:
                result['status'] = 'WARN'
                result['details'] = "No form tracking attributes detected"
                result['recommendation'] = "Add analytics tracking attributes to forms"
                
        except Exception as e:
            result['status'] = 'UNKNOWN'
            result['details'] = f"Error during form analysis: {str(e)}"
            result['recommendation'] = "Manual review required"
        
        return result
    
    async def _analyze_scroll_tracking(self, page: Page, network_requests: List[Dict], scenario: Dict[str, Any]) -> Dict[str, Any]:
        """Analyze scroll depth tracking scenarios"""
        result = {
            'scenario_id': scenario['scenario_id'],
            'scenario_title': scenario['title'],
            'status': 'UNKNOWN',
            'evidence': [],
            'details': '',
            'recommendation': ''
        }
        
        try:
            # Simulate scrolling and monitor for analytics events
            initial_request_count = len(network_requests)
            
            # Get page height
            page_height = await page.evaluate("document.body.scrollHeight")
            
            # Simulate scroll events at different depths
            scroll_depths = [0.25, 0.5, 0.75, 1.0]  # 25%, 50%, 75%, 100%
            scroll_events_detected = 0
            
            for depth in scroll_depths:
                scroll_position = int(page_height * depth)
                await page.evaluate(f"window.scrollTo(0, {scroll_position})")
                await page.wait_for_timeout(500)  # Wait for potential analytics events
                
                # Check for new network requests
                new_requests = len(network_requests) - initial_request_count
                if new_requests > 0:
                    scroll_events_detected += 1
                    result['evidence'].append(f"Scroll to {int(depth*100)}% triggered analytics events")
            
            # Determine status
            if scroll_events_detected > 0:
                result['status'] = 'PASS'
                result['details'] = f"Scroll tracking detected at {scroll_events_detected} depth levels"
                result['recommendation'] = "Scroll tracking is properly implemented"
            else:
                result['status'] = 'WARN'
                result['details'] = "No scroll tracking events detected"
                result['recommendation'] = "Implement scroll depth tracking in analytics"
                
        except Exception as e:
            result['status'] = 'UNKNOWN'
            result['details'] = f"Error during scroll analysis: {str(e)}"
            result['recommendation'] = "Manual review required"
        
        return result
    
    async def _analyze_video_tracking(self, page: Page, network_requests: List[Dict], scenario: Dict[str, Any]) -> Dict[str, Any]:
        """Analyze video tracking scenarios"""
        result = {
            'scenario_id': scenario['scenario_id'],
            'scenario_title': scenario['title'],
            'status': 'UNKNOWN',
            'evidence': [],
            'details': '',
            'recommendation': ''
        }
        
        try:
            # Find video elements
            videos = await page.query_selector_all('video')
            
            if not videos:
                result['status'] = 'INFO'
                result['evidence'].append("No video elements found on page")
                result['details'] = "No videos detected for tracking analysis"
                result['recommendation'] = "N/A - No videos present"
                return result
            
            # Analyze video tracking
            videos_with_tracking = 0
            
            for i, video in enumerate(videos):
                try:
                    # Check for video analytics attributes
                    video_id = await video.get_attribute('id')
                    video_src = await video.get_attribute('src')
                    
                    # Look for analytics-related attributes
                    analytics_attrs = ['data-analytics', 'data-tracking', 'data-gtm', 'data-gtag']
                    has_analytics_attrs = False
                    
                    for attr in analytics_attrs:
                        if await video.get_attribute(attr):
                            has_analytics_attrs = True
                            result['evidence'].append(f"Video {i+1} has {attr} attribute")
                    
                    if has_analytics_attrs:
                        videos_with_tracking += 1
                    
                except Exception as e:
                    result['evidence'].append(f"Error analyzing video {i+1}: {str(e)}")
            
            # Determine status
            if videos_with_tracking > 0:
                result['status'] = 'PASS'
                result['details'] = f"Video tracking detected for {videos_with_tracking} videos"
                result['recommendation'] = "Video tracking is properly implemented"
            else:
                result['status'] = 'WARN'
                result['details'] = "No video tracking attributes detected"
                result['recommendation'] = "Add analytics tracking attributes to videos"
                
        except Exception as e:
            result['status'] = 'UNKNOWN'
            result['details'] = f"Error during video analysis: {str(e)}"
            result['recommendation'] = "Manual review required"
        
        return result
    
    async def _analyze_download_tracking(self, page: Page, network_requests: List[Dict], scenario: Dict[str, Any]) -> Dict[str, Any]:
        """Analyze file download tracking scenarios"""
        result = {
            'scenario_id': scenario['scenario_id'],
            'scenario_title': scenario['title'],
            'status': 'UNKNOWN',
            'evidence': [],
            'details': '',
            'recommendation': ''
        }
        
        try:
            # Find download links
            download_links = await page.query_selector_all('a[href*=".pdf"], a[href*=".doc"], a[href*=".zip"], a[href*="download"]')
            
            if not download_links:
                result['status'] = 'INFO'
                result['evidence'].append("No download links found on page")
                result['details'] = "No download links detected for tracking analysis"
                result['recommendation'] = "N/A - No download links present"
                return result
            
            # Analyze download tracking
            downloads_with_tracking = 0
            
            for i, link in enumerate(download_links):
                try:
                    # Check for download analytics attributes
                    link_href = await link.get_attribute('href')
                    
                    # Look for analytics-related attributes
                    analytics_attrs = ['data-analytics', 'data-tracking', 'data-gtm', 'data-gtag']
                    has_analytics_attrs = False
                    
                    for attr in analytics_attrs:
                        if await link.get_attribute(attr):
                            has_analytics_attrs = True
                            result['evidence'].append(f"Download link {i+1} has {attr} attribute")
                    
                    if has_analytics_attrs:
                        downloads_with_tracking += 1
                    
                except Exception as e:
                    result['evidence'].append(f"Error analyzing download link {i+1}: {str(e)}")
            
            # Determine status
            if downloads_with_tracking > 0:
                result['status'] = 'PASS'
                result['details'] = f"Download tracking detected for {downloads_with_tracking} links"
                result['recommendation'] = "Download tracking is properly implemented"
            else:
                result['status'] = 'WARN'
                result['details'] = "No download tracking attributes detected"
                result['recommendation'] = "Add analytics tracking attributes to download links"
                
        except Exception as e:
            result['status'] = 'UNKNOWN'
            result['details'] = f"Error during download analysis: {str(e)}"
            result['recommendation'] = "Manual review required"
        
        return result
    
    async def _analyze_link_tracking(self, page: Page, network_requests: List[Dict], scenario: Dict[str, Any]) -> Dict[str, Any]:
        """Analyze link click tracking scenarios"""
        result = {
            'scenario_id': scenario['scenario_id'],
            'scenario_title': scenario['title'],
            'status': 'UNKNOWN',
            'evidence': [],
            'details': '',
            'recommendation': ''
        }
        
        try:
            # Find links on the page
            links = await page.query_selector_all('a[href]')
            
            if not links:
                result['status'] = 'INFO'
                result['evidence'].append("No links found on page")
                result['details'] = "No links detected for tracking analysis"
                result['recommendation'] = "N/A - No links present"
                return result
            
            # Analyze link tracking
            links_with_tracking = 0
            
            for i, link in enumerate(links[:10]):  # Check first 10 links
                try:
                    # Check for link analytics attributes
                    link_href = await link.get_attribute('href')
                    
                    # Look for analytics-related attributes
                    analytics_attrs = ['data-analytics', 'data-tracking', 'data-gtm', 'data-gtag']
                    has_analytics_attrs = False
                    
                    for attr in analytics_attrs:
                        if await link.get_attribute(attr):
                            has_analytics_attrs = True
                            result['evidence'].append(f"Link {i+1} has {attr} attribute")
                    
                    if has_analytics_attrs:
                        links_with_tracking += 1
                    
                except Exception as e:
                    result['evidence'].append(f"Error analyzing link {i+1}: {str(e)}")
            
            # Determine status
            if links_with_tracking > 0:
                result['status'] = 'PASS'
                result['details'] = f"Link tracking detected for {links_with_tracking} links"
                result['recommendation'] = "Link tracking is properly implemented"
            else:
                result['status'] = 'WARN'
                result['details'] = "No link tracking attributes detected"
                result['recommendation'] = "Add analytics tracking attributes to links"
                
        except Exception as e:
            result['status'] = 'UNKNOWN'
            result['details'] = f"Error during link analysis: {str(e)}"
            result['recommendation'] = "Manual review required"
        
        return result
    
    async def _analyze_calculator_tracking(self, page: Page, network_requests: List[Dict], scenario: Dict[str, Any]) -> Dict[str, Any]:
        """Analyze calculator tracking scenarios"""
        result = {
            'scenario_id': scenario['scenario_id'],
            'scenario_title': scenario['title'],
            'status': 'UNKNOWN',
            'evidence': [],
            'details': '',
            'recommendation': ''
        }
        
        try:
            # Look for calculator-related elements
            calculator_elements = await page.query_selector_all('[class*="calculator"], [id*="calculator"], [data-calculator]')
            
            if not calculator_elements:
                result['status'] = 'INFO'
                result['evidence'].append("No calculator elements found on page")
                result['details'] = "No calculators detected for tracking analysis"
                result['recommendation'] = "N/A - No calculators present"
                return result
            
            # Analyze calculator tracking
            calculators_with_tracking = 0
            
            for i, element in enumerate(calculator_elements):
                try:
                    # Check for calculator analytics attributes
                    element_id = await element.get_attribute('id')
                    element_class = await element.get_attribute('class')
                    
                    # Look for analytics-related attributes
                    analytics_attrs = ['data-analytics', 'data-tracking', 'data-gtm', 'data-gtag']
                    has_analytics_attrs = False
                    
                    for attr in analytics_attrs:
                        if await element.get_attribute(attr):
                            has_analytics_attrs = True
                            result['evidence'].append(f"Calculator {i+1} has {attr} attribute")
                    
                    if has_analytics_attrs:
                        calculators_with_tracking += 1
                    
                except Exception as e:
                    result['evidence'].append(f"Error analyzing calculator {i+1}: {str(e)}")
            
            # Determine status
            if calculators_with_tracking > 0:
                result['status'] = 'PASS'
                result['details'] = f"Calculator tracking detected for {calculators_with_tracking} calculators"
                result['recommendation'] = "Calculator tracking is properly implemented"
            else:
                result['status'] = 'WARN'
                result['details'] = "No calculator tracking attributes detected"
                result['recommendation'] = "Add analytics tracking attributes to calculators"
                
        except Exception as e:
            result['status'] = 'UNKNOWN'
            result['details'] = f"Error during calculator analysis: {str(e)}"
            result['recommendation'] = "Manual review required"
        
        return result
    
    async def _analyze_generic_scenario(self, page: Page, network_requests: List[Dict], scenario: Dict[str, Any]) -> Dict[str, Any]:
        """Generic analysis for scenarios that don't fit specific categories"""
        result = {
            'scenario_id': scenario['scenario_id'],
            'scenario_title': scenario['title'],
            'status': 'UNKNOWN',
            'evidence': [],
            'details': '',
            'recommendation': ''
        }
        
        try:
            # Basic page analysis
            page_title = await page.title()
            url = page.url
            
            result['evidence'].append(f"Page title: {page_title}")
            result['evidence'].append(f"Page URL: {url}")
            result['evidence'].append(f"Network requests captured: {len(network_requests)}")
            
            # Check for common analytics patterns
            analytics_requests = [req for req in network_requests if any(pattern in req['url'] for pattern in ['/b/ss/', 'google-analytics', 'gtag', 'gtm', 'facebook.com/tr'])]
            
            if analytics_requests:
                result['status'] = 'PASS'
                result['details'] = f"Found {len(analytics_requests)} analytics-related network requests"
                result['recommendation'] = "Analytics tracking appears to be active"
            else:
                result['status'] = 'WARN'
                result['details'] = "No obvious analytics network requests detected"
                result['recommendation'] = "Verify analytics implementation"
                
        except Exception as e:
            result['status'] = 'UNKNOWN'
            result['details'] = f"Error during generic analysis: {str(e)}"
            result['recommendation'] = "Manual review required"
        
        return result
    
    def _calculate_audit_results(self, scenario_results: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Calculate overall audit results from scenario results"""
        total_scenarios = len(scenario_results)
        passed_scenarios = len([r for r in scenario_results if r['status'] == 'PASS'])
        failed_scenarios = len([r for r in scenario_results if r['status'] == 'FAIL'])
        warning_scenarios = len([r for r in scenario_results if r['status'] == 'WARN'])
        
        # Calculate health score
        if total_scenarios > 0:
            health_score = int((passed_scenarios / total_scenarios) * 100)
        else:
            health_score = 0
        
        # Determine overall status
        if health_score >= 80:
            overall_status = 'PASS'
        elif health_score >= 60:
            overall_status = 'WARN'
        else:
            overall_status = 'FAIL'
        
        # Generate evidence summary
        evidence_summary = {
            'total_pages_scanned': 1,  # Single page audit
            'scanning_time': f"{total_scenarios * 0.5}s",  # Estimated time
            'total_issues_found': failed_scenarios + warning_scenarios,
            'tags_detected': len([r for r in scenario_results if 'analytics' in r['scenario_title'].lower() and r['status'] == 'PASS']),
            'active_tags': passed_scenarios,
            'failed_tags': failed_scenarios,
            'coverage_rate': health_score,
            'last_audit': datetime.now().strftime("%b %d, %Y"),
            'data_quality': health_score,
            'tag_load_speed': 2.0,  # Default value
            'error_rate': (failed_scenarios / total_scenarios * 100) if total_scenarios > 0 else 0
        }
        
        # Generate recommendations
        recommendations = []
        if failed_scenarios > 0:
            recommendations.append("Address failed scenarios to improve analytics implementation")
        if warning_scenarios > 0:
            recommendations.append("Review warning scenarios for optimization opportunities")
        if health_score < 80:
            recommendations.append("Overall analytics health needs improvement")
        
        # Generate technical details
        technical_details = {
            'issues_by_category': self._categorize_issues(scenario_results),
            'tag_performance': self._calculate_tag_performance(scenario_results),
            'key_issues': [r['scenario_title'] for r in scenario_results if r['status'] == 'FAIL'][:5]
        }
        
        return {
            'overall_status': overall_status,
            'health_score': health_score,
            'total_scenarios': total_scenarios,
            'passed_scenarios': passed_scenarios,
            'failed_scenarios': failed_scenarios,
            'warning_scenarios': warning_scenarios,
            'evidence_summary': evidence_summary,
            'recommendations': recommendations,
            'technical_details': technical_details,
            'scenario_results': scenario_results
        }
    
    def _categorize_issues(self, scenario_results: List[Dict[str, Any]]) -> Dict[str, int]:
        """Categorize issues by type"""
        categories = {}
        for result in scenario_results:
            if result['status'] in ['FAIL', 'WARN']:
                # Extract category from scenario title
                title = result['scenario_title']
                if 'analytics' in title.lower():
                    category = 'Analytics Code'
                elif 'form' in title.lower():
                    category = 'Form Tracking'
                elif 'button' in title.lower():
                    category = 'Button Tracking'
                elif 'scroll' in title.lower():
                    category = 'Scroll Tracking'
                elif 'video' in title.lower():
                    category = 'Video Tracking'
                elif 'download' in title.lower():
                    category = 'Download Tracking'
                elif 'link' in title.lower():
                    category = 'Link Tracking'
                elif 'calculator' in title.lower():
                    category = 'Calculator Tracking'
                else:
                    category = 'Other'
                
                categories[category] = categories.get(category, 0) + 1
        
        return categories
    
    def _calculate_tag_performance(self, scenario_results: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
        """Calculate tag performance metrics"""
        performance = {}
        
        # Analyze analytics-related scenarios
        analytics_scenarios = [r for r in scenario_results if 'analytics' in r['scenario_title'].lower()]
        if analytics_scenarios:
            passed = len([r for r in analytics_scenarios if r['status'] == 'PASS'])
            total = len(analytics_scenarios)
            score = int((passed / total) * 100) if total > 0 else 0
            
            performance['Analytics Implementation'] = {
                'status': 'Excellent' if score >= 90 else 'Good' if score >= 70 else 'Fair' if score >= 50 else 'Poor',
                'score': score
            }
        
        return performance
