
#!/usr/bin/env python3
"""
Quick test runner for lead collection system
Usage: python run_tests.py [level]
Where level can be: easy, medium, advanced, or all (default)
"""

import sys
from test_leads import LeadTester

def main():
    level = sys.argv[1] if len(sys.argv) > 1 else "all"
    
    print(f"🧪 Running Lead Collection Tests - Level: {level}")
    print("=" * 50)
    
    tester = LeadTester()
    
    if level == "all":
        tester.run_comprehensive_test()
    else:
        # Run specific level tests
        test_scenarios = {
            "easy": ["simple_email", "simple_phone", "simple_name"],
            "medium": ["full_contact", "scattered_info", "with_noise"],
            "advanced": ["complex_conversation", "multiple_people", "correction_scenario"]
        }
        
        if level in test_scenarios:
            print(f"Testing {level.upper()} level scenarios...")
            for scenario in test_scenarios[level]:
                test_data = tester.create_test_conversation(level, scenario)
                tester.test_openai_extraction(level, scenario, test_data)
            
            # Print results for this level
            passed = tester.test_results[level]["passed"]
            failed = tester.test_results[level]["failed"]
            total = passed + failed
            success_rate = (passed / total * 100) if total > 0 else 0
            
            print(f"\n{level.upper()} Results: {passed}/{total} passed ({success_rate:.1f}%)")
        else:
            print(f"Invalid level: {level}. Use: easy, medium, advanced, or all")

if __name__ == "__main__":
    main()
