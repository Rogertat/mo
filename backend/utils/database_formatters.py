"""
Database formatting utilities for audit data
Handles conversion of complex data types to database-compatible formats
"""

import json
import logging
from typing import List, Dict, Any, Union, Optional

logger = logging.getLogger(__name__)

class DatabaseFormatter:
    """Utility class for formatting data for database storage"""
    
    @staticmethod
    def format_recommendations(recommendations: Union[List[str], str, None]) -> str:
        """
        Convert recommendations list to database-compatible string format
        
        Args:
            recommendations: List of recommendations, string, or None
            
        Returns:
            Formatted string for database storage
        """
        if not recommendations:
            return "No recommendations"
        
        if isinstance(recommendations, str):
            return recommendations
        
        if isinstance(recommendations, list):
            if not recommendations:
                return "No recommendations"
            
            # Join with semicolon separator for readability
            return "; ".join(str(rec) for rec in recommendations if rec)
        
        # Fallback for other types
        return str(recommendations)
    
    @staticmethod
    def format_evidence(evidence: Union[List[str], str, Dict, None]) -> str:
        """
        Convert evidence to database-compatible string format
        
        Args:
            evidence: Evidence data in various formats
            
        Returns:
            Formatted string for database storage
        """
        if not evidence:
            return "No evidence"
        
        if isinstance(evidence, str):
            return evidence
        
        if isinstance(evidence, list):
            if not evidence:
                return "No evidence"
            
            # Join with newline separator for readability
            return "\n".join(str(item) for item in evidence if item)
        
        if isinstance(evidence, dict):
            try:
                return json.dumps(evidence, indent=2)
            except (TypeError, ValueError):
                return str(evidence)
        
        # Fallback for other types
        return str(evidence)
    
    @staticmethod
    def format_details(details: Union[str, Dict, List, None]) -> str:
        """
        Convert details to database-compatible string format
        
        Args:
            details: Details data in various formats
            
        Returns:
            Formatted string for database storage
        """
        if not details:
            return "No details"
        
        if isinstance(details, str):
            return details
        
        if isinstance(details, (dict, list)):
            try:
                return json.dumps(details, indent=2)
            except (TypeError, ValueError):
                return str(details)
        
        # Fallback for other types
        return str(details)
    
    @staticmethod
    def truncate_for_database(text: str, max_length: int = 1000) -> str:
        """
        Truncate text to fit database field constraints
        
        Args:
            text: Text to truncate
            max_length: Maximum allowed length
            
        Returns:
            Truncated text with ellipsis if needed
        """
        if not text:
            return ""
        
        text_str = str(text)
        if len(text_str) <= max_length:
            return text_str
        
        return text_str[:max_length-3] + "..."
    
    @staticmethod
    def format_scenario_data(scenario_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Format scenario data for database insertion
        
        Args:
            scenario_data: Raw scenario data
            
        Returns:
            Formatted scenario data with proper types for database
        """
        formatted = scenario_data.copy()
        
        # Ensure recommendation is a string (database expects str)
        if isinstance(formatted.get('recommendation'), list):
            formatted['recommendation'] = DatabaseFormatter.format_recommendations(formatted['recommendation'])
        elif not isinstance(formatted.get('recommendation'), str):
            formatted['recommendation'] = str(formatted.get('recommendation', ''))
        
        # Ensure evidence is a list of strings (database expects List[str])
        if isinstance(formatted.get('evidence'), list):
            # Truncate individual evidence items if too long
            truncated_evidence = []
            for item in formatted['evidence']:
                if isinstance(item, str) and len(item) > 2000:
                    truncated_evidence.append(item[:1997] + "...")
                else:
                    truncated_evidence.append(str(item))
            formatted['evidence'] = truncated_evidence
        else:
            formatted['evidence'] = [str(formatted.get('evidence', ''))]
        
        # Ensure details is a string and truncate if needed
        if len(formatted.get('details', '')) > 1000:
            formatted['details'] = formatted['details'][:997] + "..."
        
        # Ensure recommendation is truncated if needed
        if len(formatted.get('recommendation', '')) > 1000:
            formatted['recommendation'] = formatted['recommendation'][:997] + "..."
        
        return formatted

class FormValidationStatusCalculator:
    """Utility class for calculating form validation status"""
    
    @staticmethod
    def calculate_form_validation_status(
        forms_detected: int,
        scenarios_tested: int,
        scenarios_passed: int,
        scenarios_failed: int,
        scenarios_warning: int = 0
    ) -> str:
        """
        Calculate form validation status based on comprehensive criteria
        
        Args:
            forms_detected: Number of forms detected
            scenarios_tested: Number of scenarios tested
            scenarios_passed: Number of scenarios that passed
            scenarios_failed: Number of scenarios that failed
            scenarios_warning: Number of scenarios with warnings
            
        Returns:
            Status: PASS, WARN, FAIL, or UNKNOWN
        """
        # If no forms detected, it's a failure
        if forms_detected == 0:
            return "FAIL"
        
        # If no scenarios tested, it's unknown
        if scenarios_tested == 0:
            return "UNKNOWN"
        
        # Calculate success rate
        success_rate = scenarios_passed / scenarios_tested if scenarios_tested > 0 else 0
        
        # Determine status based on success rate and other factors
        if success_rate >= 0.8:  # 80% or higher success rate
            return "PASS"
        elif success_rate >= 0.5:  # 50-79% success rate
            return "WARN"
        else:  # Less than 50% success rate
            return "FAIL"
    
    @staticmethod
    def calculate_health_score(
        forms_detected: int,
        scenarios_tested: int,
        scenarios_passed: int,
        scenarios_failed: int,
        scenarios_warning: int = 0
    ) -> int:
        """
        Calculate health score (0-100) for form validation
        
        Args:
            forms_detected: Number of forms detected
            scenarios_tested: Number of scenarios tested
            scenarios_passed: Number of scenarios that passed
            scenarios_failed: Number of scenarios that failed
            scenarios_warning: Number of scenarios with warnings
            
        Returns:
            Health score from 0-100
        """
        # Base score for form detection
        if forms_detected == 0:
            return 0
        
        if scenarios_tested == 0:
            return 25  # Partial credit for detecting forms
        
        # Calculate base score from success rate
        success_rate = scenarios_passed / scenarios_tested if scenarios_tested > 0 else 0
        base_score = int(success_rate * 100)
        
        # Bonus points for warnings (partial success)
        warning_bonus = int(scenarios_warning * 5)  # 5 points per warning
        
        # Final score with bonus
        final_score = min(100, base_score + warning_bonus)
        
        return max(0, final_score)
