# Updated get_conversation_insights function to store insights in the "insights" table with specified JSON formats and date.
from supabase import create_client, Client
import time
from datetime import datetime, timedelta
from collections import Counter
import matplotlib.pyplot as plt
import numpy as np
from textblob import TextBlob
import re
import io
import calendar
import json
from openai import OpenAI
import google.generativeai as genai

# Initialize Supabase client
import os
from config import Config

# Validate configuration
Config.validate()

supabase: Client = create_client(Config.SUPABASE_URL, Config.SUPABASE_KEY)

# Initialize AI clients with error handling
openai_client = None
gemini_model = None

try:
    if Config.OPENAI_API_KEY:
        openai_client = OpenAI(api_key=Config.OPENAI_API_KEY)
        print("✓ OpenAI client initialized")
except Exception as e:
    print(f"⚠ OpenAI initialization failed: {e}")

try:
    if Config.GEMINI_API_KEY:
        genai.configure(api_key=Config.GEMINI_API_KEY)
        gemini_model = genai.GenerativeModel('gemini-pro')
        print("✓ Gemini client initialized")
except Exception as e:
    print(f"⚠ Gemini initialization failed: {e}")


def fetch_all_conversations(chatbot_id, batch_size=500):
    """Fetch conversations with optimized batch size for memory management"""
    try:
        count_query = supabase.table('testing_zaps2').select(
            '*', count='exact').eq('chatbot_id', chatbot_id)
        count_response = count_query.execute()
        total_count = count_response.count
        
        print(f"  Total conversations for {chatbot_id}: {total_count}")
        
        all_conversations = []
        batch_count = 0
        
        for offset in range(0, total_count, batch_size):
            batch_count += 1
            try:
                batch_query = supabase.table('testing_zaps2') \
                    .select('messages, date_of_convo, created_at, id, chatbot_id, session_id') \
                    .eq('chatbot_id', chatbot_id) \
                    .range(offset, offset + batch_size - 1) \
                    .order('created_at', desc=True)
                    
                batch_response = batch_query.execute()
                all_conversations.extend(batch_response.data)
                
                print(f"    Batch {batch_count}: Fetched {len(batch_response.data)} conversations (offset: {offset})")
                
                # Add small delay to prevent overwhelming the database
                time.sleep(0.1)
                
            except Exception as batch_error:
                print(f"    Error in batch {batch_count} (offset {offset}): {batch_error}")
                continue
                
        print(f"  Successfully fetched {len(all_conversations)} conversations for {chatbot_id}")
        return all_conversations
        
    except Exception as e:
        print(f"Error fetching conversations for chatbot {chatbot_id}: {e}")
        return []


def get_distinct_chatbot_ids():
    try:
        all_ids = set()
        offset = 0
        batch_count = 0
        
        while True:
            batch_count += 1
            # Fetch chatbot IDs directly from testing_zaps2 table
            response = supabase.table('testing_zaps2').select(
                'chatbot_id').range(offset, offset + 999).execute()
            if not response.data:
                break

            batch_ids = set(item['chatbot_id'] for item in response.data
                            if item.get('chatbot_id'))
            all_ids.update(batch_ids)
            
            print(f"Batch {batch_count}: Found {len(batch_ids)} unique chatbot IDs in this batch")
            
            # Check specifically for kalyani
            if 'kalyani' in batch_ids:
                print(f"🎯 Found 'kalyani' chatbot in batch {batch_count}!")

            if len(response.data) < 1000:
                break

            offset += 1000

        sorted_ids = sorted(list(all_ids))
        print(f"\n=== ALL CHATBOT IDs FOUND ===")
        print(f"Total: {len(sorted_ids)} chatbot IDs")
        for i, cid in enumerate(sorted_ids, 1):
            marker = "🎯" if cid == "kalyani" else "  "
            print(f"{marker} {i:2d}. {cid}")
        print("=" * 30)
        
        return sorted_ids
    except Exception as e:
        print(f"Error fetching distinct chatbot IDs from testing_zaps2 table: {e}")
        return []


def extract_leads_with_openai(conversation_messages):
    """Use OpenAI to extract lead information from conversation messages"""
    if not openai_client:
        raise Exception("OpenAI client not available")
        
    try:
        # Prepare conversation text for OpenAI
        conversation_text = ""
        
        for message in conversation_messages:
            role = message.get("role", "unknown")
            content = message.get("content", "").strip()
            if content:
                conversation_text += f"{role}: {content}\n"
        
        if not conversation_text.strip():
            return {"name": None, "email": None, "phone": None}
        
        # Enhanced OpenAI prompt for better lead extraction
        prompt = f"""
You are an expert lead extraction assistant. Analyze this conversation and extract contact information.

RULES:
1. Extract ONLY genuine contact information that the user provides about themselves
2. Ignore any example data, test data, or placeholder information
3. Names should be real personal names (not company names or generic terms)
4. Emails must have valid format with @ symbol and domain
5. Phone numbers should be at least 7 digits when cleaned

CONVERSATION:
{conversation_text}

Return ONLY valid JSON with these exact fields:
{{"name": null, "email": null, "phone": null}}

Replace null with actual values if found, keep null if not found.
"""
        
        response = openai_client.chat.completions.create(
            model="gpt-3.5-turbo",
            messages=[
                {"role": "system", "content": "You are a precise lead extraction assistant. Extract only genuine contact information and return valid JSON."},
                {"role": "user", "content": prompt}
            ],
            max_tokens=150,
            temperature=0.0
        )
        
        # Parse OpenAI response with enhanced validation
        response_text = response.choices[0].message.content.strip()
        
        try:
            # Clean up response to extract JSON
            json_start = response_text.find('{')
            json_end = response_text.rfind('}') + 1
            
            if json_start != -1 and json_end != -1:
                json_text = response_text[json_start:json_end]
                lead_data = json.loads(json_text)
                
                return validate_and_clean_lead_data(lead_data)
            else:
                return {"name": None, "email": None, "phone": None}
                
        except json.JSONDecodeError as je:
            print(f"JSON parse error for OpenAI response: {response_text}. Error: {je}")
            return {"name": None, "email": None, "phone": None}
            
    except Exception as e:
        print(f"OpenAI lead extraction error: {e}")
        raise e


def extract_leads_with_gemini(conversation_messages):
    """Use Gemini to extract lead information from conversation messages"""
    if not gemini_model:
        raise Exception("Gemini client not available")
        
    try:
        # Prepare conversation text for Gemini
        conversation_text = ""
        
        for message in conversation_messages:
            role = message.get("role", "unknown")
            content = message.get("content", "").strip()
            if content:
                conversation_text += f"{role}: {content}\n"
        
        if not conversation_text.strip():
            return {"name": None, "email": None, "phone": None}
        
        # Enhanced Gemini prompt for better lead extraction
        prompt = f"""
You are an expert lead extraction assistant. Analyze this conversation and extract contact information.

RULES:
1. Extract ONLY genuine contact information that the user provides about themselves
2. Ignore any example data, test data, or placeholder information
3. Names should be real personal names (not company names or generic terms)
4. Emails must have valid format with @ symbol and domain
5. Phone numbers should be at least 7 digits when cleaned

CONVERSATION:
{conversation_text}

Return ONLY valid JSON with these exact fields:
{{"name": null, "email": null, "phone": null}}

Replace null with actual values if found, keep null if not found.
"""
        
        response = gemini_model.generate_content(prompt)
        response_text = response.text.strip()
        
        try:
            # Clean up response to extract JSON
            json_start = response_text.find('{')
            json_end = response_text.rfind('}') + 1
            
            if json_start != -1 and json_end != -1:
                json_text = response_text[json_start:json_end]
                lead_data = json.loads(json_text)
                
                return validate_and_clean_lead_data(lead_data)
            else:
                return {"name": None, "email": None, "phone": None}
                
        except json.JSONDecodeError as je:
            print(f"JSON parse error for Gemini response: {response_text}. Error: {je}")
            return {"name": None, "email": None, "phone": None}
            
    except Exception as e:
        print(f"Gemini lead extraction error: {e}")
        raise e


def extract_leads_with_patterns(conversation_messages):
    """Fallback function using pattern matching to extract lead information"""
    try:
        # Combine all user messages
        all_text = ""
        for message in conversation_messages:
            if message.get("role") == "user":
                content = message.get("content", "").strip()
                if content:
                    all_text += f" {content}"
        
        if not all_text.strip():
            return {"name": None, "email": None, "phone": None}
        
        # Enhanced patterns for better matching
        email_pattern = r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b'
        phone_patterns = [
            r'\+?\d{1,4}[-.\s]?\(?\d{1,4}\)?[-.\s]?\d{1,4}[-.\s]?\d{1,9}',  # International format
            r'\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}',  # US format
            r'\d{10,15}',  # Simple digits
            r'\+\d{8,15}'  # International with plus
        ]
        
        # Enhanced name patterns
        name_prefixes = [
            'my name is', 'i am', 'this is', 'i\'m', 'call me', 'name is',
            'i\'m called', 'you can call me', 'my name\'s', 'name:', 'i go by'
        ]
        
        # Extract email
        email_matches = re.findall(email_pattern, all_text, re.IGNORECASE)
        valid_email = None
        for email in email_matches:
            email = email.lower().strip()
            if email not in ['test@test.com', 'example@example.com', 'user@example.com']:
                valid_email = email
                break
        
        # Extract phone
        valid_phone = None
        for pattern in phone_patterns:
            phone_matches = re.findall(pattern, all_text)
            for phone in phone_matches:
                cleaned_phone = re.sub(r'[^\d+]', '', phone.strip())
                if len(cleaned_phone) >= 7 and cleaned_phone not in ['1234567890', '0000000000']:
                    valid_phone = phone.strip()
                    break
            if valid_phone:
                break
        
        # Extract name (simplified pattern matching)
        valid_name = None
        text_lower = all_text.lower()
        for prefix in name_prefixes:
            if prefix in text_lower:
                # Find the text after the prefix
                start_idx = text_lower.find(prefix) + len(prefix)
                remaining_text = all_text[start_idx:start_idx+50].strip()  # Look ahead 50 chars
                
                # Extract potential name (first 1-3 words that look like names)
                words = remaining_text.split()[:3]
                potential_name = ""
                
                for word in words:
                    clean_word = re.sub(r'[^\w\s]', '', word).strip()
                    if (clean_word and clean_word[0].isupper() and 
                        clean_word.lower() not in ['null', 'none', 'user', 'customer', 'client', 'test', 'example'] and
                        not clean_word.isdigit() and '@' not in clean_word and len(clean_word) > 1):
                        potential_name += f"{clean_word} "
                    else:
                        break
                
                if potential_name.strip():
                    valid_name = potential_name.strip()
                    break
        
        return {
            "name": valid_name,
            "email": valid_email,
            "phone": valid_phone
        }
        
    except Exception as e:
        print(f"Pattern matching lead extraction error: {e}")
        return {"name": None, "email": None, "phone": None}


def validate_and_clean_lead_data(lead_data):
    """Common validation and cleaning for lead data from AI responses"""
    # Enhanced validation and cleaning
    name = lead_data.get("name")
    email = lead_data.get("email") 
    phone = lead_data.get("phone")
    
    # Validate name (should be actual names, not generic terms)
    valid_name = None
    if name and isinstance(name, str):
        name = name.strip()
        if (name.lower() not in ['null', 'none', '', 'user', 'customer', 'client', 'test', 'example'] and
            len(name) > 1 and not name.isdigit()):
            valid_name = name
    
    # Validate email
    valid_email = None
    if email and isinstance(email, str):
        email = email.strip().lower()
        if ('@' in email and '.' in email.split('@')[1] and 
            email not in ['test@test.com', 'example@example.com', 'user@example.com']):
            valid_email = email
    
    # Validate phone
    valid_phone = None
    if phone and isinstance(phone, str):
        # Clean phone number
        cleaned_phone = re.sub(r'[^\d+]', '', phone.strip())
        if len(cleaned_phone) >= 7 and cleaned_phone not in ['1234567890', '0000000000']:
            valid_phone = phone.strip()
    
    return {
        "name": valid_name,
        "email": valid_email,
        "phone": valid_phone
    }


def extract_leads_with_fallback(conversation_messages):
    """Extract leads with AI fallback system: OpenAI -> Gemini -> Pattern Matching"""
    extraction_method = "unknown"
    
    # Try OpenAI first
    if openai_client:
        try:
            result = extract_leads_with_openai(conversation_messages)
            extraction_method = "openai"
            print(f"    ✓ Used OpenAI for lead extraction")
            return result, extraction_method
        except Exception as e:
            print(f"    ⚠ OpenAI failed: {e}")
    
    # Try Gemini if OpenAI fails
    if gemini_model:
        try:
            result = extract_leads_with_gemini(conversation_messages)
            extraction_method = "gemini"
            print(f"    ✓ Used Gemini for lead extraction (OpenAI fallback)")
            return result, extraction_method
        except Exception as e:
            print(f"    ⚠ Gemini failed: {e}")
    
    # Use pattern matching as final fallback
    try:
        result = extract_leads_with_patterns(conversation_messages)
        extraction_method = "patterns"
        print(f"    ✓ Used pattern matching for lead extraction (AI fallback)")
        return result, extraction_method
    except Exception as e:
        print(f"    ✗ All extraction methods failed: {e}")
        return {"name": None, "email": None, "phone": None}, "failed"


def extract_leads(conversations):
    leads = {"total_leads": 0, "leads": []}

    chatbot_conversations = {}
    for convo in conversations:
        chatbot_id = convo.get("chatbot_id", "unknown")
        if chatbot_id not in chatbot_conversations:
            chatbot_conversations[chatbot_id] = []
        chatbot_conversations[chatbot_id].append(convo)

    # Improved patterns for better matching
    email_pattern = r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b'
    phone_patterns = [
        r'\+?\d{1,4}[-.\s]?\(?\d{1,4}\)?[-.\s]?\d{1,4}[-.\s]?\d{1,9}',  # International format
        r'\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}',  # US format
        r'\d{10,15}',  # Simple digits
        r'\+\d{8,15}'  # International with plus
    ]
    
    # More comprehensive name patterns
    name_prefixes = [
        'my name is', 'i am', 'this is', 'i\'m', 'call me', 'name is',
        'i\'m called', 'you can call me', 'my name\'s', 'name:', 'i go by'
    ]
    MIN_PHONE_DIGITS = 7  # Reduced from 8 to catch more numbers

    for chatbot_id, chatbot_convos in chatbot_conversations.items():
        chatbot_leads = []
        print(f"  Processing {len(chatbot_convos)} conversations for {chatbot_id}")

        for convo in chatbot_convos:
            if "messages" not in convo or not convo["messages"]:
                continue

            convo_lead = {
                "conversation_id": convo.get("id", "unknown"),
                "date": convo.get("date_of_convo", ""),
                "found_data": {
                    "name": None,
                    "email": None,
                    "phone": None
                }
            }

            has_valid_email = False
            has_valid_phone = False
            user_messages = []

            # Collect all user messages for analysis
            for message in convo["messages"]:
                if message.get("role") == "user":
                    content = message.get("content", "").strip()
                    if content:
                        user_messages.append(content)

            # Use AI fallback system to extract lead information
            if user_messages:
                ai_lead_data, method_used = extract_leads_with_fallback(convo["messages"])
                
                # Update conversation lead with AI extracted data
                convo_lead["found_data"]["name"] = ai_lead_data.get("name")
                convo_lead["found_data"]["email"] = ai_lead_data.get("email")
                convo_lead["found_data"]["phone"] = ai_lead_data.get("phone")
                convo_lead["extraction_method"] = method_used
                
                has_valid_email = bool(convo_lead["found_data"]["email"])
                has_valid_phone = bool(convo_lead["found_data"]["phone"])

            # More lenient lead qualification - consider ANY contact info as a lead
            if has_valid_email or has_valid_phone or convo_lead["found_data"]["name"]:
                chatbot_leads.append(convo_lead)
                leads["leads"].append(convo_lead)
                leads["total_leads"] += 1
                
                # Debug output for specific chatbots
                if chatbot_id in ['kalyani', 'sibm'] or 'sibm' in chatbot_id.lower():
                    print(f"    🎯 Found lead in {chatbot_id}: Name='{convo_lead['found_data']['name']}', Email='{convo_lead['found_data']['email']}', Phone='{convo_lead['found_data']['phone']}'")
                    print(f"       Conversation ID: {convo_lead['conversation_id']}")
                    if user_messages:
                        print(f"       Sample user message: {user_messages[0][:100]}...")

        print(f"  Found {len(chatbot_leads)} leads for {chatbot_id}")

        # Enhanced lead storage with better accuracy
        try:
            for lead in chatbot_leads:
                # Get session_id and other metadata from the conversation
                lead_conversation_id = lead.get("conversation_id")
                session_id = None
                conversation_date = None

                # Find the conversation this lead belongs to
                for c in chatbot_convos:
                    if c.get("id") == lead_conversation_id:
                        session_id = c.get("session_id")
                        conversation_date = c.get("date_of_convo") or c.get("created_at")
                        break

                # Prepare lead data with proper validation
                name = lead["found_data"]["name"]
                email = lead["found_data"]["email"] 
                phone = lead["found_data"]["phone"]

                # Only store leads that have at least email or phone
                if not email and not phone:
                    print(f"  ⚠ Skipping lead with no contact info for conversation {lead_conversation_id}")
                    continue

                lead_data = {
                    "chatbot_id": chatbot_id,
                    "name": name or "000",
                    "email": email or "000", 
                    "phone": phone or "000",
                    "session_id": session_id,
                    "conversation_date": conversation_date,
                    "created_at": datetime.now().isoformat()
                }

                # Enhanced duplicate checking with better logic
                is_duplicate = False
                duplicate_reason = ""
                
                # Check for duplicates within the same chatbot first
                if email and email != "000":
                    existing_email = supabase.table('collected_leads').select('id, chatbot_id, email, phone').eq('chatbot_id', chatbot_id).eq('email', email).execute()
                    if existing_email.data:
                        is_duplicate = True
                        duplicate_reason = f"email {email} already exists for same chatbot {chatbot_id}"
                
                # Check for phone duplicates within same chatbot
                if not is_duplicate and phone and phone != "000":
                    existing_phone = supabase.table('collected_leads').select('id, chatbot_id, email, phone').eq('chatbot_id', chatbot_id).eq('phone', phone).execute()
                    if existing_phone.data:
                        is_duplicate = True
                        duplicate_reason = f"phone {phone} already exists for same chatbot {chatbot_id}"
                
                # Cross-chatbot duplicate check (optional - you might want different contacts for different chatbots)
                if not is_duplicate and email and email != "000":
                    cross_chatbot_email = supabase.table('collected_leads').select('id, chatbot_id').eq('email', email).execute()
                    if cross_chatbot_email.data:
                        existing_chatbot = cross_chatbot_email.data[0].get('chatbot_id')
                        print(f"  ℹ Email {email} exists for different chatbot: {existing_chatbot}")
                        # Not marking as duplicate for cross-chatbot - allowing same contact for different bots
                
                # Insert only if not duplicate
                if not is_duplicate:
                    try:
                        insert_result = supabase.table('collected_leads').insert(lead_data).execute()
                        if insert_result.data:
                            inserted_id = insert_result.data[0].get('id', 'unknown')
                            print(f"✓ Successfully stored lead (ID: {inserted_id}) for chatbot: {chatbot_id}")
                            print(f"  Name: '{name}', Email: '{email}', Phone: '{phone}', Session: {session_id}")
                            
                            # Special logging for monitored chatbots
                            if chatbot_id == 'kalyani':
                                print(f"  🎯 KALYANI lead stored - Database ID: {inserted_id}")
                            elif 'sibm' in chatbot_id.lower():
                                print(f"  🔍 SIBM lead stored - Database ID: {inserted_id}")
                        else:
                            print(f"  ⚠ Insert succeeded but no data returned for {chatbot_id}")
                            
                    except Exception as insert_error:
                        print(f"  ✗ Database insert failed for chatbot {chatbot_id}: {insert_error}")
                        print(f"    Lead data: {lead_data}")
                else:
                    print(f"  ⚠ Skipped duplicate lead for chatbot {chatbot_id}: {duplicate_reason}")
                    
        except Exception as e:
            print(f"Error in lead storage process for chatbot {chatbot_id}: {e}")
            import traceback
            traceback.print_exc()

    return leads


def process_chatbot_data():
    job_statuses = []
    try:
        all_ids = get_distinct_chatbot_ids()
        print(f"Found {len(all_ids)} distinct chatbot IDs: {all_ids}")

        total_leads = 0
        successfully_processed = []
        failed_chatbots = []
        total_conversations_processed = 0
        
        # Process chatbots one by one to manage memory better
        for i, chatbot_id in enumerate(all_ids, 1):
            try:
                print(f"\n[{i}/{len(all_ids)}] Processing chatbot: {chatbot_id}")
                conversations = fetch_all_conversations(chatbot_id)
                
                if conversations:
                    total_conversations_processed += len(conversations)
                    print(f"  Processing {len(conversations)} conversations for lead extraction...")
                    
                    # Add specific debugging for kalyani chatbot
                    if chatbot_id == 'kalyani':
                        print(f"  🎯 KALYANI chatbot detected - enabling detailed logging")
                        # Show sample conversations for debugging
                        print(f"  📝 Found {len(conversations)} conversations for kalyani")
                        
                        # Show first few conversations with messages
                        for idx, convo in enumerate(conversations[:3]):
                            print(f"    Conversation {idx+1} (ID: {convo.get('id')}):")
                            print(f"      Session ID: {convo.get('session_id')}")
                            print(f"      Date: {convo.get('date_of_convo')}")
                            if 'messages' in convo and convo['messages']:
                                print(f"      Messages count: {len(convo['messages'])}")
                                for msg_idx, msg in enumerate(convo['messages'][:5]):  # Show first 5 messages
                                    role = msg.get('role', 'unknown')
                                    content = msg.get('content', '')[:150]
                                    print(f"        {msg_idx+1}. {role}: {content}...")
                            else:
                                print(f"      No messages found in this conversation")
                    
                    # Add specific debugging for SIBM or problematic chatbots
                    elif 'sibm' in chatbot_id.lower():
                        print(f"  🔍 SIBM chatbot detected - enabling detailed logging")
                        # Show sample conversation for debugging
                        if conversations:
                            sample_convo = conversations[0]
                            print(f"  📝 Sample conversation ID: {sample_convo.get('id')}")
                            if 'messages' in sample_convo and sample_convo['messages']:
                                for msg in sample_convo['messages'][:3]:  # Show first 3 messages
                                    print(f"    {msg.get('role', 'unknown')}: {msg.get('content', '')[:100]}...")
                    
                    # Extract leads for this chatbot only
                    leads = extract_leads(conversations)
                    chatbot_leads = leads['total_leads']
                    total_leads += chatbot_leads
                    
                    successfully_processed.append(chatbot_id)
                    print(f"✓ Processed chatbot {chatbot_id}: {len(conversations)} conversations, {chatbot_leads} leads extracted")
                    
                    # Clear conversations from memory after processing
                    del conversations
                    
                else:
                    print(f"⚠ No conversations found for chatbot {chatbot_id}")
                    
            except Exception as e:
                failed_chatbots.append(chatbot_id)
                print(f"✗ Error processing chatbot {chatbot_id}: {e}")
        
        # Validate stored leads count
        try:
            stored_leads_count = supabase.table('collected_leads').select('id', count='exact').execute()
            actual_stored_count = stored_leads_count.count if stored_leads_count.count is not None else 0
        except Exception as e:
            print(f"Error validating stored leads count: {e}")
            actual_stored_count = "unknown"

        print(f"\n=== FINAL SUMMARY ===")
        print(f"Successfully processed: {len(successfully_processed)} chatbots: {successfully_processed}")
        print(f"Failed: {len(failed_chatbots)} chatbots: {failed_chatbots}")
        print(f"Total conversations processed: {total_conversations_processed}")
        print(f"Total leads extracted: {total_leads}")
        print(f"Total leads stored in database: {actual_stored_count}")
        
        # Validate lead storage by chatbot
        if successfully_processed:
            print(f"\n=== LEAD STORAGE VALIDATION ===")
            for chatbot_id in successfully_processed:
                try:
                    chatbot_leads_count = supabase.table('collected_leads').select('id', count='exact').eq('chatbot_id', chatbot_id).execute()
                    count = chatbot_leads_count.count if chatbot_leads_count.count is not None else 0
                    print(f"  {chatbot_id}: {count} leads stored")
                except Exception as e:
                    print(f"  {chatbot_id}: Error validating - {e}")

        # Update job_status in insights_schedule table
        status = {
            "error": None,
            "status": "success",
            "job_name": "collect_leads",
            "total_chatbots": len(all_ids),
            "processed_chatbots": len(successfully_processed),
            "failed_chatbots": len(failed_chatbots),
            "chatbot_ids_processed": successfully_processed,
            "chatbot_ids_failed": failed_chatbots,
            "total_conversations": total_conversations_processed,
            "total_leads": total_leads,
            "timestamp": datetime.now().isoformat()
        }

    except Exception as e:
        print(f"Error in process_chatbot_data: {e}")
        status = {
            "error": str(e),
            "status": "error",
            "job_name": "collect_leads",
            "timestamp": datetime.now().isoformat()
        }

    try:
        supabase.table('insights_schedule').upsert({
            'job_status': [status],
            'created_at':
            datetime.now().isoformat()
        }).execute()
        print("Job status updated successfully")
    except Exception as e:
        print(f"Error updating job status: {e}")


if __name__ == "__main__":
    try:
        process_chatbot_data()
    except Exception as e:
        print(f"Error in main execution: {e}")
