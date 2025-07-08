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

# Initialize Supabase client
import os
from config import Config

# Validate configuration
Config.validate()

supabase: Client = create_client(Config.SUPABASE_URL, Config.SUPABASE_KEY)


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

            # Process all user messages
            for content in user_messages:
                content_lower = content.lower()

                # Extract email (more lenient)
                emails = re.findall(email_pattern, content, re.IGNORECASE)
                if emails and not convo_lead["found_data"]["email"]:
                    # Take the first valid email
                    for email in emails:
                        if '@' in email and '.' in email.split('@')[1]:
                            convo_lead["found_data"]["email"] = email.lower()
                            has_valid_email = True
                            break

                # Extract phone (try multiple patterns)
                if not convo_lead["found_data"]["phone"]:
                    for pattern in phone_patterns:
                        phones = re.findall(pattern, content)
                        if phones:
                            for phone in phones:
                                # Clean phone number
                                clean_phone = re.sub(r'[^\d+]', '', phone)
                                digit_count = len(clean_phone.replace('+', ''))
                                
                                if digit_count >= MIN_PHONE_DIGITS:
                                    convo_lead["found_data"]["phone"] = clean_phone
                                    has_valid_phone = True
                                    break
                            if has_valid_phone:
                                break

                # Extract name (simplified and more flexible)
                if not convo_lead["found_data"]["name"]:
                    # Try with name prefixes
                    for prefix in name_prefixes:
                        if prefix in content_lower:
                            name_part = content_lower.split(prefix, 1)[1].strip()
                            
                            # Remove common punctuation and clean up
                            name_part = re.sub(r'[.,;!?\n\t].*', '', name_part).strip()
                            
                            # Remove phone and email patterns
                            for pattern in phone_patterns:
                                name_part = re.sub(pattern, '', name_part, flags=re.IGNORECASE)
                            name_part = re.sub(email_pattern, '', name_part, flags=re.IGNORECASE)
                            
                            # Extract potential name (first 1-3 words)
                            words = name_part.split()[:3]
                            potential_name = ' '.join(word for word in words if word.isalpha() and len(word) > 1)
                            
                            if potential_name and 2 <= len(potential_name) <= 50:
                                # Capitalize properly
                                convo_lead["found_data"]["name"] = ' '.join(word.capitalize() for word in potential_name.split())
                                break
                    
                    # If no name found with prefixes, try to extract from sentences mentioning names
                    if not convo_lead["found_data"]["name"]:
                        # Look for patterns like "Hi, I'm John" or "Hello, this is Mary"
                        name_patterns = [
                            r'hi,?\s*i\'?m\s+([a-zA-Z]+)',
                            r'hello,?\s*this\s+is\s+([a-zA-Z]+)',
                            r'my\s+name\s+([a-zA-Z]+)',
                        ]
                        
                        for pattern in name_patterns:
                            match = re.search(pattern, content_lower)
                            if match:
                                name = match.group(1).strip()
                                if name.isalpha() and len(name) > 1:
                                    convo_lead["found_data"]["name"] = name.capitalize()
                                    break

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

        try:
            for lead in chatbot_leads:
                # Get session_id from the conversation that this lead belongs to
                lead_conversation_id = lead.get("conversation_id")
                session_id = None

                # Find the conversation this lead belongs to
                for c in chatbot_convos:
                    if c.get("id") == lead_conversation_id:
                        session_id = c.get("session_id")
                        break

                lead_data = {
                    "chatbot_id": chatbot_id,
                    "name": lead["found_data"]["name"] or "000",
                    "email": lead["found_data"]["email"] or "000",
                    "phone": lead["found_data"]["phone"] or "000",
                    "session_id":
                    session_id  # This will be NULL if session_id is None
                }

                if lead_data["email"] != "000" or lead_data["phone"] != "000":
                    # Check for existing leads more comprehensively
                    is_duplicate = False
                    
                    # Check by email first
                    if lead_data["email"] != "000":
                        existing_email = supabase.table('collected_leads').select('chatbot_id, email').eq('email', lead_data["email"]).execute()
                        if existing_email.data:
                            is_duplicate = True
                            print(f"⚠ Duplicate email found: {lead_data['email']} (already exists for chatbot: {existing_email.data[0].get('chatbot_id')})")
                    
                    # Check by phone if not duplicate by email
                    if not is_duplicate and lead_data["phone"] != "000":
                        existing_phone = supabase.table('collected_leads').select('chatbot_id, phone').eq('phone', lead_data["phone"]).execute()
                        if existing_phone.data:
                            is_duplicate = True
                            print(f"⚠ Duplicate phone found: {lead_data['phone']} (already exists for chatbot: {existing_phone.data[0].get('chatbot_id')})")
                    
                    # Insert only if not duplicate
                    if not is_duplicate:
                        insert_result = supabase.table('collected_leads').insert(lead_data).execute()
                        print(f"✓ Inserted lead for chatbot: {chatbot_id}, name: '{lead_data['name']}', email: '{lead_data['email']}', phone: '{lead_data['phone']}', session_id: {lead_data['session_id']}")
                        
                        # Extra logging for specific chatbots
                        if chatbot_id == 'kalyani':
                            print(f"  🎯 KALYANI lead details - ID: {insert_result.data[0].get('id') if insert_result.data else 'unknown'}")
                        elif 'sibm' in chatbot_id.lower():
                            print(f"  🔍 SIBM lead details - ID: {insert_result.data[0].get('id') if insert_result.data else 'unknown'}")
                    else:
                        print(f"⚠ Skipped duplicate lead for chatbot: {chatbot_id}")
                else:
                    print(f"  ⚠ No valid email or phone found for conversation {lead_conversation_id}")
        except Exception as e:
            print(f"Error inserting leads for chatbot {chatbot_id}: {e}")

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
        
        print(f"\n=== FINAL SUMMARY ===")
        print(f"Successfully processed: {len(successfully_processed)} chatbots: {successfully_processed}")
        print(f"Failed: {len(failed_chatbots)} chatbots: {failed_chatbots}")
        print(f"Total conversations processed: {total_conversations_processed}")
        print(f"Total leads extracted: {total_leads}")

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
