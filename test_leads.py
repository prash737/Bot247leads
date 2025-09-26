import json
import sys
from datetime import datetime

class LeadTester:
    def __init__(self):
        self.test_results = {
            "easy": {"passed": 0, "failed": 0, "details": []},
            "medium": {"passed": 0, "failed": 0, "details": []},
            "advanced": {"passed": 0, "failed": 0, "details": []}
        }

        # Test data organized by difficulty
        self.test_data = {
            "easy": self._get_easy_test_cases(),
            "medium": self._get_medium_test_cases(),
            "advanced": self._get_advanced_test_cases()
        }

    def _get_easy_test_cases(self):
        """Easy test cases with clear, simple patterns"""
        return {
            "simple_name_email": {
                "messages": [
                    {"role": "assistant", "content": "Hi! What's your name?"},
                    {"role": "user", "content": "Hi, I'm John Smith"},
                    {"role": "assistant", "content": "Nice to meet you John! What's your email?"},
                    {"role": "user", "content": "My email is john.smith@email.com"},
                    {"role": "assistant", "content": "Thanks! I'll send you the information."}
                ],
                "expected": {"name": "John Smith", "email": "john.smith@email.com", "phone": None}
            },
            "basic_phone": {
                "messages": [
                    {"role": "assistant", "content": "Hello! How can I help you?"},
                    {"role": "user", "content": "I need information. I'm Sarah Johnson"},
                    {"role": "assistant", "content": "Hi Sarah! What's your phone number?"},
                    {"role": "user", "content": "You can call me at 555-123-4567"},
                    {"role": "assistant", "content": "Perfect, I'll give you a call!"}
                ],
                "expected": {"name": "Sarah Johnson", "email": None, "phone": "555-123-4567"}
            }
        }

    def _get_medium_test_cases(self):
        """Medium difficulty test cases"""
        return {
            "mixed_format_phone": {
                "messages": [
                    {"role": "assistant", "content": "What's your contact info?"},
                    {"role": "user", "content": "I'm Mike Davis, phone is (555) 987-6543"},
                    {"role": "assistant", "content": "Got it Mike, thanks!"}
                ],
                "expected": {"name": "Mike Davis", "email": None, "phone": "(555) 987-6543"}
            },
            "international_format": {
                "messages": [
                    {"role": "user", "content": "Hello, this is Emma Wilson"},
                    {"role": "assistant", "content": "Hi Emma! How can I reach you?"},
                    {"role": "user", "content": "My number is +1-555-234-5678 and email emma@company.com"},
                    {"role": "assistant", "content": "Perfect, I have both!"}
                ],
                "expected": {"name": "Emma Wilson", "email": "emma@company.com", "phone": "+1-555-234-5678"}
            }
        }

    def _get_advanced_test_cases(self):
        """Advanced test cases with complex scenarios"""
        return {
            "correction_scenario": {
                "messages": [
                    {"role": "assistant", "content": "What's your email?"},
                    {"role": "user", "content": "It's bob@oldcompany.com, wait no, use bob@newcompany.com instead"},
                    {"role": "assistant", "content": "Sure, I'll use bob@newcompany.com. What's your name?"},
                    {"role": "user", "content": "Bob Wilson"}
                ],
                "expected": {"name": "Bob Wilson", "email": "bob@newcompany.com", "phone": None}
            },
            "multiple_emails": {
                "messages": [
                    {"role": "user", "content": "I'm Dr. Emily Watson"},
                    {"role": "assistant", "content": "Hello Dr. Watson! What's your preferred email?"},
                    {"role": "user", "content": "My work email is e.watson@techinnovations.com and personal is emily.watson@gmail.com"},
                    {"role": "assistant", "content": "Which email would you prefer for communications?"},
                    {"role": "user", "content": "Use the work one. My office number is +1-415-555-7890 ext 123"},
                    {"role": "assistant", "content": "Perfect! I'll send the premium package details to your work email."}
                ],
                "expected": {"name": "Dr. Emily Watson", "email": "e.watson@techinnovations.com", "phone": "+1-415-555-7890 ext 123"}
            }
        }

    def test_lead_extraction(self, messages, expected, test_name, difficulty):
        """Test lead extraction for a single test case"""
        try:
            # Import here to avoid circular imports
            from main import extract_leads_with_fallback

            # Extract leads using the fallback system
            result, method = extract_leads_with_fallback(messages)

            # Check results
            passed = True
            details = {
                "test_name": test_name,
                "method_used": method,
                "expected": expected,
                "actual": result,
                "issues": []
            }

            # Check each field
            for field in ["name", "email", "phone"]:
                expected_val = expected.get(field)
                actual_val = result.get(field)

                if expected_val != actual_val:
                    passed = False
                    details["issues"].append(f"{field}: expected '{expected_val}', got '{actual_val}'")

            if passed:
                self.test_results[difficulty]["passed"] += 1
                print(f"✓ {test_name} ({difficulty}) - PASSED using {method}")
            else:
                self.test_results[difficulty]["failed"] += 1
                print(f"✗ {test_name} ({difficulty}) - FAILED using {method}")
                for issue in details["issues"]:
                    print(f"    {issue}")

            self.test_results[difficulty]["details"].append(details)

        except Exception as e:
            self.test_results[difficulty]["failed"] += 1
            print(f"✗ {test_name} ({difficulty}) - ERROR: {e}")
            self.test_results[difficulty]["details"].append({
                "test_name": test_name,
                "error": str(e),
                "expected": expected,
                "actual": None
            })

    def run_tests_for_difficulty(self, difficulty):
        """Run all tests for a specific difficulty level"""
        print(f"\n{'='*20} {difficulty.upper()} TESTS {'='*20}")

        test_cases = self.test_data[difficulty]
        for test_name, test_case in test_cases.items():
            self.test_lead_extraction(
                test_case["messages"],
                test_case["expected"],
                test_name,
                difficulty
            )

    def run_comprehensive_test(self):
        """Run all tests across all difficulty levels"""
        print("🚀 Starting Comprehensive Lead Extraction Tests")
        print("="*60)

        # Run tests for each difficulty level
        for difficulty in ["easy", "medium", "advanced"]:
            self.run_tests_for_difficulty(difficulty)

        # Print summary
        self.print_summary()

    def print_summary(self):
        """Print test results summary"""
        print(f"\n{'='*20} TEST SUMMARY {'='*20}")

        total_passed = 0
        total_failed = 0

        for difficulty in ["easy", "medium", "advanced"]:
            results = self.test_results[difficulty]
            passed = results["passed"]
            failed = results["failed"]
            total = passed + failed

            total_passed += passed
            total_failed += failed

            if total > 0:
                success_rate = (passed / total) * 100
                print(f"{difficulty.upper():>8}: {passed}/{total} passed ({success_rate:.1f}%)")
            else:
                print(f"{difficulty.upper():>8}: No tests")

        print("-" * 40)
        grand_total = total_passed + total_failed
        if grand_total > 0:
            overall_success_rate = (total_passed / grand_total) * 100
            print(f"{'OVERALL':>8}: {total_passed}/{grand_total} passed ({overall_success_rate:.1f}%)")

        print(f"\nTest completed at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print("="*60)

def run_lead_tests():
    """Main function to run all lead tests"""
    tester = LeadTester()
    tester.run_comprehensive_test()

if __name__ == "__main__":
    try:
        run_lead_tests()
    except Exception as e:
        print(f"Test execution error: {e}")
        import traceback
        traceback.print_exc()