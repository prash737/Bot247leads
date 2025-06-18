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


def fetch_all_conversations(chatbot_id):
    count_query = supabase.table('testing_zaps2').select(
        '*', count='exact').eq('chatbot_id', chatbot_id)
    count_response = count_query.execute()
    total_count = count_response.count

    all_conversations = []
    for offset in range(0, total_count, 1000):
        batch_query = supabase.table('testing_zaps2') \
            .select('messages, date_of_convo, created_at, id, chatbot_id, session_id') \
            .eq('chatbot_id', chatbot_id) \
            .range(offset, offset + 999)
        batch_response = batch_query.execute()
        all_conversations.extend(batch_response.data)
    return all_conversations


def get_distinct_chatbot_ids():
    try:
        all_ids = set()
        offset = 0
        while True:
            # Fetch from credentials table instead of testing_zaps2
            response = supabase.table('credentials').select(
                'chatbot_id').range(offset, offset + 999).execute()
            if not response.data:
                break

            batch_ids = set(item['chatbot_id'] for item in response.data
                            if item.get('chatbot_id'))
            all_ids.update(batch_ids)

            if len(response.data) < 1000:
                break

            offset += 1000

        sorted_ids = sorted(list(all_ids))
        print(f"Found {len(sorted_ids)} chatbot IDs from credentials table: {sorted_ids}")
        return sorted_ids
    except Exception as e:
        print(f"Error fetching distinct chatbot IDs from credentials table: {e}")
        # Fallback: try to get from testing_zaps2 if credentials table fails
        try:
            print("Attempting fallback to testing_zaps2 table...")
            fallback_response = supabase.table('testing_zaps2').select('chatbot_id').limit(1000).execute()
            fallback_ids = list(set(item['chatbot_id'] for item in fallback_response.data if item.get('chatbot_id')))
            print(f"Fallback found {len(fallback_ids)} chatbot IDs: {fallback_ids}")
            return fallback_ids
        except Exception as fallback_error:
            print(f"Fallback also failed: {fallback_error}")
            return []


def extract_leads(conversations):
    leads = {"total_leads": 0, "leads": []}

    chatbot_conversations = {}
    for convo in conversations:
        chatbot_id = convo.get("chatbot_id", "unknown")
        if chatbot_id not in chatbot_conversations:
            chatbot_conversations[chatbot_id] = []
        chatbot_conversations[chatbot_id].append(convo)

    email_pattern = r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b'
    phone_pattern = r'(?:\+?(?:91|1)?[-\s]?)?(?:\(?\d{3}\)?[-\s]?)?\d{3}[-\s]?\d{4}'
    name_prefixes = ['my name is', 'i am', 'this is', 'i\'m', 'call me']
    MIN_PHONE_DIGITS = 8

    for chatbot_id, chatbot_convos in chatbot_conversations.items():
        chatbot_leads = []

        for convo in chatbot_convos:
            if "messages" not in convo:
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

            for message in convo["messages"]:
                if message.get("role") != "user":
                    continue

                content = message.get("content", "")

                # Extract email
                emails = re.findall(email_pattern, content)
                if emails and not convo_lead["found_data"]["email"]:
                    convo_lead["found_data"]["email"] = emails[0]
                    has_valid_email = True

                # Extract phone
                phones = re.findall(phone_pattern, content)
                if phones and not convo_lead["found_data"]["phone"]:
                    phone = re.sub(r'[^0-9+]', '', phones[0])
                    if len(phone.replace('+', '')) >= MIN_PHONE_DIGITS:
                        convo_lead["found_data"]["phone"] = phone
                        has_valid_phone = True

                # Extract name
                if not convo_lead["found_data"]["name"]:
                    content_lower = content.lower()
                    for prefix in name_prefixes:
                        if prefix in content_lower:
                            name_part = content_lower.split(prefix,
                                                            1)[1].strip()
                            name_match = re.search(r'([^.,;!?\n]*)', name_part)
                            if name_match:
                                potential_name = name_match.group(1).strip()
                                stopwords = [
                                    ' and ', ' from ', ' i ', ' am ', ' a ',
                                    ' an ', ' the ', ' here ', ' to ', ' for '
                                ]
                                for word in stopwords:
                                    if f" {word} " in f" {potential_name} ":
                                        potential_name = potential_name.split(
                                            word)[0].strip()
                                potential_name = ' '.join(
                                    word.capitalize()
                                    for word in potential_name.split())
                                if 1 <= len(potential_name.split(
                                )) <= 3 and 2 < len(potential_name) < 40:
                                    convo_lead["found_data"][
                                        "name"] = potential_name
                                    break

            if has_valid_email or has_valid_phone:
                chatbot_leads.append(convo_lead)
                leads["leads"].append(convo_lead)
                leads["total_leads"] += 1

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
                        supabase.table('collected_leads').insert(lead_data).execute()
                        print(f"✓ Inserted lead for chatbot: {chatbot_id}, name: {lead_data['name']}, email: {lead_data['email']}, phone: {lead_data['phone']}")
                    else:
                        print(f"⚠ Skipped duplicate lead for chatbot: {chatbot_id}")
        except Exception as e:
            print(f"Error inserting leads for chatbot {chatbot_id}: {e}")

    return leads


def process_chatbot_data():
    job_statuses = []
    try:
        all_ids = get_distinct_chatbot_ids()
        print(f"Found {len(all_ids)} distinct chatbot IDs: {all_ids}")

        # Collect all conversations from all chatbots
        all_conversations = []
        total_leads = 0

        successfully_processed = []
        failed_chatbots = []
        
        for i, chatbot_id in enumerate(all_ids, 1):
            try:
                print(f"[{i}/{len(all_ids)}] Fetching conversations for chatbot: {chatbot_id}")
                conversations = fetch_all_conversations(chatbot_id)
                if conversations:
                    all_conversations.extend(conversations)
                    successfully_processed.append(chatbot_id)
                    print(f"✓ Fetched {len(conversations)} conversations for chatbot {chatbot_id}")
                else:
                    print(f"⚠ No conversations found for chatbot {chatbot_id}")
            except Exception as e:
                failed_chatbots.append(chatbot_id)
                print(f"✗ Error fetching conversations for chatbot {chatbot_id}: {e}")
        
        print(f"\nSummary:")
        print(f"Successfully processed: {len(successfully_processed)} chatbots: {successfully_processed}")
        print(f"Failed: {len(failed_chatbots)} chatbots: {failed_chatbots}")

        print(f"Total conversations collected: {len(all_conversations)}")

        # Process all conversations at once
        if all_conversations:
            leads = extract_leads(all_conversations)
            total_leads = leads['total_leads']
            print(f"Total leads extracted: {total_leads}")
        else:
            print("No conversations found to process")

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
            "total_conversations": len(all_conversations),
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
