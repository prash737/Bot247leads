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
            response = supabase.table('testing_zaps2').select(
                'chatbot_id').range(offset, offset + 999).execute()
            if not response.data:
                break

            batch_ids = set(item['chatbot_id'] for item in response.data
                            if item.get('chatbot_id'))
            all_ids.update(batch_ids)

            if len(response.data) < 1000:
                break

            offset += 1000

        print(f"Found chatbot IDs from credentials table: {list(all_ids)}")
        return list(all_ids)
    except Exception as e:
        print(
            f"Error fetching distinct chatbot IDs from credentials table: {e}")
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
                    existing_lead = None
                    if lead_data["email"] != "000":
                        existing_lead = supabase.table(
                            'collected_leads').select('*').eq(
                                'email', lead_data["email"]).execute()

                    if not existing_lead or not existing_lead.data:
                        if lead_data["phone"] != "000":
                            existing_lead = supabase.table(
                                'collected_leads').select('*').eq(
                                    'phone', lead_data["phone"]).execute()

                    if not existing_lead or not existing_lead.data:
                        supabase.table('collected_leads').insert(
                            lead_data).execute()
                        print(
                            f"Inserted lead for chatbot: {chatbot_id}, name: {lead_data['name']}, email: {lead_data['email']}, phone: {lead_data['phone']}"
                        )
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

        for chatbot_id in all_ids:
            try:
                print(f"Fetching conversations for chatbot: {chatbot_id}")
                conversations = fetch_all_conversations(chatbot_id)
                all_conversations.extend(conversations)
                print(
                    f"Fetched {len(conversations)} conversations for chatbot {chatbot_id}"
                )
            except Exception as e:
                print(
                    f"Error fetching conversations for chatbot {chatbot_id}: {e}"
                )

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
