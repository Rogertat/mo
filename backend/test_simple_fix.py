#!/usr/bin/env python3
"""
Simple test script to verify the database insertion fix
"""

import sys
import os

# Add the backend directory to the Python path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'backend')))

from utils.database_formatters import DatabaseFormatter, FormValidationStatusCalculator

def test_database_formatting():
    print("🧪 Testing database formatting utilities...")
    
    # Test 1: Recommendations formatting
    recommendations_list = [
        "Implement form start event tracking when users first interact with forms",
        "Set up field validation error tracking for better user experience insights", 
        "Add partial completion tracking for better form optimization insights",
        "Implement form completion event tracking to measure conversion success"
    ]
    
    formatted_recs = DatabaseFormatter.format_recommendations(recommendations_list)
    print(f"✅ Recommendations formatting: {type(formatted_recs)} - {len(formatted_recs)} chars")
    print(f"   Preview: {formatted_recs[:100]}...")
    
    # Test 2: Evidence formatting
    evidence_list = [
        "Forms detected: 3",
        "Scenarios tested: 24", 
        "Scenarios passed: 5",
        "Scenarios failed: 19"
    ]
    
    formatted_evidence = DatabaseFormatter.format_evidence(evidence_list)
    print(f"✅ Evidence formatting: {type(formatted_evidence)} - {len(formatted_evidence)} chars")
    
    # Test 3: Scenario data formatting
    scenario_data = {
        "scenario_id": "form_analytics",
        "scenario_title": "Form Analytics",
        "status": "FAIL",
        "evidence": evidence_list,
        "details": "Form validation completed: 5/24 scenarios passed",
        "recommendation": recommendations_list
    }
    
    formatted_scenario = DatabaseFormatter.format_scenario_data(scenario_data)
    print(f"✅ Scenario formatting:")
    print(f"   - Recommendation type: {type(formatted_scenario['recommendation'])}")
    print(f"   - Recommendation length: {len(formatted_scenario['recommendation'])}")
    print(f"   - Evidence type: {type(formatted_scenario['evidence'])}")
    print(f"   - Evidence count: {len(formatted_scenario['evidence'])}")
    
    # Test 4: Status calculation
    status = FormValidationStatusCalculator.calculate_form_validation_status(
        forms_detected=3,
        scenarios_tested=24,
        scenarios_passed=5,
        scenarios_failed=19,
        scenarios_warning=0
    )
    print(f"✅ Status calculation: {status}")
    
    # Verify all types are correct for database insertion
    assert isinstance(formatted_scenario['recommendation'], str), f"Expected string, got {type(formatted_scenario['recommendation'])}"
    assert isinstance(formatted_scenario['evidence'], list), f"Expected list, got {type(formatted_scenario['evidence'])}"
    assert len(formatted_scenario['recommendation']) <= 1000, "Recommendation too long"
    
    print("\n🎉 ALL DATABASE FORMATTING TESTS PASSED!")
    print("✅ The database insertion error should now be fixed!")
    
    return True

if __name__ == "__main__":
    test_database_formatting()
