
import asyncio
import json
from datetime import datetime
from supabase import create_client
from config import Config
from main import extract_leads_with_openai, extract_leads, get_distinct_chatbot_ids
import random

# Initialize Supabase client
supabase = create_client(Config.SUPABASE_URL, Config.SUPABASE_KEY)

class LeadTester:
    def __init__(self):
        self.test_results = {
            "easy": {"passed": 0, "failed": 0, "details": []},
            "medium": {"passed": 0, "failed": 0, "details": []},
            "advanced": {"passed": 0, "failed": 0, "details": []},
            "chatbot_summary": {}
        }
    
    def create_test_conversation(self, level, scenario_type):
        """Create test conversations for different difficulty levels"""
        
        # Easy level test cases
        easy_scenarios = {
            "simple_email": {
                "messages": [
                    {"role": "assistant", "content": "Hello! How can I help you today?"},
                    {"role": "user", "content": "Hi, my email is john.doe@email.com"},
                    {"role": "assistant", "content": "Thank you! I'll send you information."}
                ],
                "expected": {"name": None, "email": "john.doe@email.com", "phone": None}
            },
            "simple_phone": {
                "messages": [
                    {"role": "assistant", "content": "What's your contact number?"},
                    {"role": "user", "content": "My phone number is 9876543210"},
                    {"role": "assistant", "content": "Got it, thanks!"}
                ],
                "expected": {"name": None, "email": None, "phone": "9876543210"}
            },
            "simple_name": {
                "messages": [
                    {"role": "assistant", "content": "May I know your name?"},
                    {"role": "user", "content": "I'm Sarah Johnson"},
                    {"role": "assistant", "content": "Nice to meet you Sarah!"}
                ],
                "expected": {"name": "Sarah Johnson", "email": None, "phone": None}
            }
        }
        
        # Medium level test cases
        medium_scenarios = {
            "full_contact": {
                "messages": [
                    {"role": "assistant", "content": "Welcome! Can you share your details?"},
                    {"role": "user", "content": "Sure! I'm Mike Davis, my email is mike.davis@company.com and phone is +1-555-123-4567"},
                    {"role": "assistant", "content": "Perfect, I have all your information."}
                ],
                "expected": {"name": "Mike Davis", "email": "mike.davis@company.com", "phone": "+1-555-123-4567"}
            },
            "scattered_info": {
                "messages": [
                    {"role": "assistant", "content": "Hello! What's your name?"},
                    {"role": "user", "content": "I'm Lisa Chen"},
                    {"role": "assistant", "content": "Great! And your email?"},
                    {"role": "user", "content": "It's lisa.chen@gmail.com"},
                    {"role": "assistant", "content": "Phone number?"},
                    {"role": "user", "content": "Call me at (555) 987-6543"}
                ],
                "expected": {"name": "Lisa Chen", "email": "lisa.chen@gmail.com", "phone": "(555) 987-6543"}
            },
            "with_noise": {
                "messages": [
                    {"role": "assistant", "content": "Hi there! How can I assist you?"},
                    {"role": "user", "content": "Hello, I need help with pricing. My name is Alex Rodriguez"},
                    {"role": "assistant", "content": "Sure Alex! What's your email for the quote?"},
                    {"role": "user", "content": "You can reach me at alex.r@startup.io or call 555-111-2222"},
                    {"role": "assistant", "content": "Got it! I'll send you the details."}
                ],
                "expected": {"name": "Alex Rodriguez", "email": "alex.r@startup.io", "phone": "555-111-2222"}
            }
        }
        
        # Advanced level test cases
        advanced_scenarios = {
            "complex_conversation": {
                "messages": [
                    {"role": "assistant", "content": "Welcome to our service! How can I help you today?"},
                    {"role": "user", "content": "Hi, I'm interested in your premium package"},
                    {"role": "assistant", "content": "Great choice! The premium package includes advanced features. May I get your details?"},
                    {"role": "user", "content": "Of course. I'm Dr. Emily Watson, working at Tech Innovations Inc."},
                    {"role": "assistant", "content": "Thank you Dr. Watson! What's the best way to reach you?"},
                    {"role": "user", "content": "My work email is e.watson@techinnovations.com and personal is emily.watson@gmail.com"},
                    {"role": "assistant", "content": "Which email would you prefer for communications?"},
                    {"role": "user", "content": "Use the work one. My office number is +1-415-555-7890 ext 123"},
                    {"role": "assistant", "content": "Perfect! I'll send the premium package details to your work email."}
                ],
                "expected": {"name": "Dr. Emily Watson", "email": "e.watson@techinnovations.com", "phone": "+1-415-555-7890 ext 123"}
            },
            "multiple_people": {
                "messages": [
                    {"role": "assistant", "content": "Hello! Are you inquiring for yourself or someone else?"},
                    {"role": "user", "content": "I'm John Smith, but I'm asking for my colleague Maria Garcia"},
                    {"role": "assistant", "content": "I see. Whose contact information should I collect?"},
                    {"role": "user", "content": "Mine please. John Smith, john.smith@company.org, phone 555-444-3333"},
                    {"role": "assistant", "content": "Got it John! I'll use your details for follow-up."}
                ],
                "expected": {"name": "John Smith", "email": "john.smith@company.org", "phone": "555-444-3333"}
            },
            "correction_scenario": {
                "messages": [
                    {"role": "assistant", "content": "What's your contact information?"},
                    {"role": "user", "content": "I'm Tom Wilson, email is tom@oldcompany.com"},
                    {"role": "assistant", "content": "Thank you Tom!"},
                    {"role": "user", "content": "Actually, I changed jobs. Use tom.wilson@newcompany.com instead"},
                    {"role": "assistant", "content": "No problem, I'll update that."},
                    {"role": "user", "content": "And my new number is 555-999-8888"}
                ],
                "expected": {"name": "Tom Wilson", "email": "tom.wilson@newcompany.com", "phone": "555-999-8888"}
            }
        }
        
        scenarios = {
            "easy": easy_scenarios,
            "medium": medium_scenarios, 
            "advanced": advanced_scenarios
        }
        
        return scenarios[level][scenario_type]
    
    def test_openai_extraction(self, level, scenario_name, test_data):
        """Test OpenAI lead extraction with specific scenario"""
        print(f"  Testing {level.upper()} - {scenario_name}")
        
        try:
            # Extract leads using OpenAI
            extracted = extract_leads_with_openai(test_data["messages"])
            expected = test_data["expected"]
            
            # Compare results
            passed = True
            details = {
                "scenario": scenario_name,
                "expected": expected,
                "extracted": extracted,
                "issues": []
            }
            
            # Check each field
            for field in ["name", "email", "phone"]:
                if expected[field] != extracted[field]:
                    passed = False
                    details["issues"].append(f"{field}: expected '{expected[field]}', got '{extracted[field]}'")
            
            if passed:
                print(f"    ✓ PASSED - All fields extracted correctly")
                self.test_results[level]["passed"] += 1
            else:
                print(f"    ✗ FAILED - {details['issues']}")
                self.test_results[level]["failed"] += 1
            
            self.test_results[level]["details"].append(details)
            return passed
            
        except Exception as e:
            print(f"    ✗ ERROR - {str(e)}")
            self.test_results[level]["failed"] += 1
            self.test_results[level]["details"].append({
                "scenario": scenario_name,
                "error": str(e)
            })
            return False
    
    def test_full_pipeline(self, chatbot_id, level, scenario_name, test_data):
        """Test the full lead extraction and storage pipeline"""
        print(f"  Testing FULL PIPELINE for {chatbot_id} - {level.upper()} - {scenario_name}")
        
        try:
            # Create a mock conversation structure
            mock_conversation = {
                "id": f"test_{chatbot_id}_{level}_{scenario_name}_{random.randint(1000, 9999)}",
                "chatbot_id": chatbot_id,
                "session_id": f"test_session_{random.randint(100, 999)}",
                "date_of_convo": datetime.now().isoformat(),
                "created_at": datetime.now().isoformat(),
                "messages": test_data["messages"]
            }
            
            # Test extraction
            leads = extract_leads([mock_conversation])
            expected = test_data["expected"]
            
            # Check if lead was found
            found_lead = None
            if leads["leads"]:
                found_lead = leads["leads"][0]["found_data"]
            
            # Verify extraction
            passed = True
            issues = []
            
            if not found_lead:
                if any(expected.values()):  # If we expected to find something
                    passed = False
                    issues.append("No lead extracted when one was expected")
            else:
                for field in ["name", "email", "phone"]:
                    if expected[field] != found_lead[field]:
                        passed = False
                        issues.append(f"{field}: expected '{expected[field]}', got '{found_lead[field]}'")
            
            # Check database storage
            if found_lead and (found_lead["email"] or found_lead["phone"]):
                try:
                    # Check if lead was stored in database
                    stored_leads = supabase.table('collected_leads').select('*').eq('chatbot_id', chatbot_id).execute()
                    print(f"    Database check: Found {len(stored_leads.data) if stored_leads.data else 0} stored leads for {chatbot_id}")
                except Exception as db_error:
                    issues.append(f"Database check failed: {db_error}")
            
            result = {
                "chatbot_id": chatbot_id,
                "scenario": scenario_name,
                "level": level,
                "expected": expected,
                "extracted": found_lead,
                "passed": passed,
                "issues": issues
            }
            
            if passed:
                print(f"    ✓ PASSED - Full pipeline working correctly")
            else:
                print(f"    ✗ FAILED - {issues}")
            
            return result
            
        except Exception as e:
            print(f"    ✗ ERROR - {str(e)}")
            return {
                "chatbot_id": chatbot_id,
                "scenario": scenario_name,
                "level": level,
                "error": str(e),
                "passed": False
            }
    
    def run_comprehensive_test(self):
        """Run comprehensive testing across all levels and chatbots"""
        print("🚀 Starting Comprehensive Lead Storage Testing\n")
        
        # Get all chatbot IDs
        try:
            chatbot_ids = get_distinct_chatbot_ids()
            print(f"Found {len(chatbot_ids)} chatbots to test: {chatbot_ids[:5]}..." if len(chatbot_ids) > 5 else chatbot_ids)
        except Exception as e:
            print(f"Error getting chatbot IDs: {e}")
            chatbot_ids = ["test_chatbot"]  # Fallback for testing
        
        # Test scenarios for each level
        test_scenarios = {
            "easy": ["simple_email", "simple_phone", "simple_name"],
            "medium": ["full_contact", "scattered_info", "with_noise"],
            "advanced": ["complex_conversation", "multiple_people", "correction_scenario"]
        }
        
        print("\n=== PHASE 1: OpenAI Extraction Testing ===")
        
        # Test OpenAI extraction capability
        for level in ["easy", "medium", "advanced"]:
            print(f"\n--- Testing {level.upper()} Level Scenarios ---")
            for scenario in test_scenarios[level]:
                test_data = self.create_test_conversation(level, scenario)
                self.test_openai_extraction(level, scenario, test_data)
        
        print("\n=== PHASE 2: Full Pipeline Testing with Sample Chatbots ===")
        
        # Test full pipeline with a subset of chatbots (to avoid overwhelming)
        sample_chatbots = chatbot_ids[:3] if len(chatbot_ids) >= 3 else chatbot_ids
        pipeline_results = []
        
        for chatbot_id in sample_chatbots:
            print(f"\n--- Testing Full Pipeline for Chatbot: {chatbot_id} ---")
            chatbot_results = {"chatbot_id": chatbot_id, "results": []}
            
            # Test one scenario from each level for this chatbot
            for level in ["easy", "medium", "advanced"]:
                scenario = test_scenarios[level][0]  # Take first scenario from each level
                test_data = self.create_test_conversation(level, scenario)
                result = self.test_full_pipeline(chatbot_id, level, scenario, test_data)
                chatbot_results["results"].append(result)
            
            pipeline_results.append(chatbot_results)
            self.test_results["chatbot_summary"][chatbot_id] = chatbot_results
        
        print("\n=== PHASE 3: Database Validation ===")
        
        # Check current database state
        try:
            total_leads = supabase.table('collected_leads').select('id', count='exact').execute()
            total_count = total_leads.count if total_leads.count is not None else 0
            print(f"Total leads in database: {total_count}")
            
            # Check leads per chatbot
            for chatbot_id in sample_chatbots:
                chatbot_leads = supabase.table('collected_leads').select('id', count='exact').eq('chatbot_id', chatbot_id).execute()
                count = chatbot_leads.count if chatbot_leads.count is not None else 0
                print(f"  {chatbot_id}: {count} leads")
                
        except Exception as e:
            print(f"Database validation error: {e}")
        
        self.print_final_report()
    
    def print_final_report(self):
        """Print comprehensive test results"""
        print("\n" + "="*60)
        print("🏁 COMPREHENSIVE TESTING REPORT")
        print("="*60)
        
        # Summary by difficulty level
        total_passed = 0
        total_failed = 0
        
        for level in ["easy", "medium", "advanced"]:
            passed = self.test_results[level]["passed"]
            failed = self.test_results[level]["failed"]
            total = passed + failed
            
            total_passed += passed
            total_failed += failed
            
            if total > 0:
                success_rate = (passed / total) * 100
                print(f"\n{level.upper()} Level:")
                print(f"  ✓ Passed: {passed}/{total} ({success_rate:.1f}%)")
                print(f"  ✗ Failed: {failed}/{total}")
                
                # Show failed test details
                if failed > 0:
                    print(f"  Failed scenarios:")
                    for detail in self.test_results[level]["details"]:
                        if detail.get("issues") or detail.get("error"):
                            scenario = detail.get("scenario", "unknown")
                            issues = detail.get("issues", [detail.get("error", "unknown error")])
                            print(f"    - {scenario}: {', '.join(issues)}")
        
        # Overall summary
        overall_total = total_passed + total_failed
        if overall_total > 0:
            overall_success = (total_passed / overall_total) * 100
            print(f"\n🎯 OVERALL RESULTS:")
            print(f"  Total Tests: {overall_total}")
            print(f"  Passed: {total_passed} ({overall_success:.1f}%)")
            print(f"  Failed: {total_failed}")
            
            if overall_success >= 90:
                print("  Status: 🟢 EXCELLENT - Lead storage system is working very well!")
            elif overall_success >= 75:
                print("  Status: 🟡 GOOD - Lead storage system is mostly working, minor issues detected")
            elif overall_success >= 50:
                print("  Status: 🟠 NEEDS IMPROVEMENT - Several issues detected")
            else:
                print("  Status: 🔴 CRITICAL - Major issues with lead storage system")
        
        # Chatbot-specific results
        if self.test_results["chatbot_summary"]:
            print(f"\n📊 CHATBOT-SPECIFIC RESULTS:")
            for chatbot_id, summary in self.test_results["chatbot_summary"].items():
                results = summary["results"]
                passed_count = sum(1 for r in results if r.get("passed", False))
                total_count = len(results)
                if total_count > 0:
                    success_rate = (passed_count / total_count) * 100
                    print(f"  {chatbot_id}: {passed_count}/{total_count} ({success_rate:.1f}%)")
        
        print("\n" + "="*60)
        print("✅ Testing Complete! Check the results above.")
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
