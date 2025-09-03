#!/usr/bin/env python3
"""
SMTP to Matrix Bridge Server
Receives emails via SMTP and forwards them to Matrix rooms/recipients
No authentication required for SMTP
"""

import os
import asyncio
import smtplib
from email import message_from_bytes
from email.parser import Parser
from email.mime.text import MIMEText
import nio
from aiosmtpd.controller import Controller
from aiosmtpd.handlers import Sink
from aiosmtpd import smtp
import logging

# Load environment variables from .env file only for local development
# In Docker/production, environment variables are passed directly
if os.path.exists('.env') and os.getenv('DOCKER_CONTAINER') is None:
    try:
        from dotenv import load_dotenv
        load_dotenv()
    except ImportError:
        pass  # python-dotenv not available in production Docker container

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class MatrixEmailHandler:
    def __init__(self):
        # Load Matrix credentials from environment variables
        self.matrix_home_server = os.getenv('MATRIX_HOME_SERVER', 'matrix.example.com')
        self.matrix_username = os.getenv('MATRIX_USERNAME', '')
        self.matrix_password = os.getenv('MATRIX_PASSWORD', '')
        self.matrix_access_token = os.getenv('MATRIX_ACCESS_TOKEN', '')  # Optional, if using token auth

        if not self.matrix_access_token and (not self.matrix_username or not self.matrix_password):
            raise ValueError("Either MATRIX_USERNAME and MATRIX_PASSWORD or MATRIX_ACCESS_TOKEN must be set")

        # Initialize Matrix client
        self.client = nio.AsyncClient(homeserver=self.matrix_home_server, user=self.matrix_username)

    async def find_existing_dm_room(self, user_id):
        """
        Find an existing DM room with the specified user by checking account data
        Returns the room_id if found, None otherwise
        """
        try:
            # Sync to load account data and get room state
            await self.client.sync()
            logger.info("Synced with server to get account data and room state")

            # Get direct rooms from account data
            direct_rooms = self.client.account_data.get('m.direct', {})
            recipient_localpart = user_id.split(':')[0].lstrip('@')  # Extract username part
            direct_room_ids = direct_rooms.get(recipient_localpart, [])

            if direct_room_ids:
                # Use the first (or newest) DM room
                room_id = direct_room_ids[0]
                logger.info(f"Found existing DM room {room_id} with user {user_id}")

                # Verify the room still exists and we're a member
                try:
                    # Try to get room member state to verify existence
                    room_members = await self.client.room_members(room_id=room_id)
                    # Check if we're still in the room
                    if room_members.room_id:
                        return room_id
                    else:
                        logger.info(f"DM room {room_id} no longer exists or accessible")
                except Exception as e:
                    logger.info(f"Could not verify existing DM room {room_id}: {e}")

            logger.info(f"No existing DM room found with user {user_id}")
            return None

        except Exception as e:
            logger.error(f"Error finding existing DM room with {user_id}: {e}")
            return None

    async def connect_matrix(self):
        """Connect to Matrix"""
        try:
            # Login to Matrix
            if self.matrix_access_token:
                await self.client.login_token(self.matrix_access_token)
            else:
                await self.client.login(password=self.matrix_password)
            logger.info("Logged in to Matrix")

            # Perform initial sync to get rooms list
            await self.client.sync()
            logger.info("Initial sync completed, connected to Matrix")
        except Exception as e:
            logger.error(f"Failed to connect to Matrix: {e}")
            raise

    def convert_email_to_matrix(self, email_address):
        """
        Convert email address to Matrix format
        Example: user@example.com -> @user:example.com
        """
        if '@' not in email_address:
            return email_address

        local_part, domain = email_address.split('@', 1)
        return f"@{local_part}:{domain}"

    async def send_to_matrix(self, recipient_matrix_id, subject, body):
        """
        Send message to Matrix recipient
        """
        try:
            # Ensure we're connected
            if not self.client.access_token:
                await self.connect_matrix()

            formatted_message = f"**{subject}**\n\n{body}"

            # First, try to create a DM room with the recipient if not already exists
            dm_room_id = await self.create_or_get_dm_room(recipient_matrix_id)

            if dm_room_id:
                await self.client.room_send(
                    room_id=dm_room_id,
                    message_type="m.room.message",
                    content={
                        "msgtype": "m.text",
                        "body": formatted_message
                    }
                )
                logger.info(f"Sent message to Matrix recipient: {recipient_matrix_id} in DM room: {dm_room_id}")
            else:
                logger.error(f"Could not create DM room for recipient: {recipient_matrix_id}")
                raise Exception("Failed to create DM room")

        except Exception as e:
            logger.error(f"Failed to send message to Matrix: {e}")
            raise

    async def create_or_get_dm_room(self, user_id):
        """
        Get existing DM room with the user or create a new one if none exists
        Always checks server for existing rooms instead of using local cache
        """
        try:
            # Check server for existing DM room with this user
            existing_room_id = await self.find_existing_dm_room(user_id)
            if existing_room_id:
                logger.info(f"Using existing DM room {existing_room_id} with user {user_id}")
                return existing_room_id

            # No existing room found, create a new DM
            logger.info(f"Creating new DM room with user {user_id}")

            dm_response = await self.client.room_create(
                name="Direct Message",  # Optional room name
                invite=[user_id],  # List of users to invite
                is_direct=True,  # Marks it as a DM in clients
                initial_state=[{  # Set room name and add tag
                    "type": "m.room.canonical_alias",
                    "state_key": "",
                    "content": {}
                }, {
                    "type": "m.room.topic",
                    "state_key": "",
                    "content": {
                        "topic": "Direct Message"
                    }
                }, {
                    "type": "m.room.join_rules",
                    "state_key": "",
                    "content": {
                        "join_rule": "invite"
                    }
                }]
            )

            if dm_response.room_id:
                room_id = dm_response.room_id
                logger.info(f"Created DM room {room_id} with user {user_id}")
                return room_id
            else:
                logger.error(f"Failed to create DM room: {dm_response}")
                return None

        except Exception as e:
            logger.error(f"Failed to create DM room with {user_id}: {e}")
            return None

class SMTPHandler:
    def __init__(self, matrix_handler):
        self.matrix_handler = matrix_handler

    async def handle_DATA(self, server, session, envelope, **kwargs):
        """
        Handle incoming email data
        """
        try:
            logger.info(f"Received email from {envelope.mail_from} to {envelope.rcpt_tos}")

            # Parse the email
            msg = message_from_bytes(envelope.content)
            subject = msg.get('Subject', 'No Subject')
            body = ""

            # Extract body (support both plain text and HTML)
            if msg.is_multipart():
                for part in msg.walk():
                    if part.get_content_type() == "text/plain":
                        body = part.get_payload(decode=True).decode('utf-8', errors='ignore')
                        break
            else:
                body = msg.get_payload(decode=True).decode('utf-8', errors='ignore')

            # Process each recipient
            for recipient_email in envelope.rcpt_tos:
                if recipient_email:
                    # Convert email to Matrix format
                    recipient_matrix = self.matrix_handler.convert_email_to_matrix(recipient_email.strip())

                    # Send to Matrix
                    await self.matrix_handler.send_to_matrix(recipient_matrix, subject, body)

            # Return success
            return '250 Message accepted for delivery'

        except Exception as e:
            logger.error(f"Error processing email: {e}")
            return '554 Transaction failed'

async def main():
    """
    Main function to start the SMTP server
    """
    try:
        # Initialize Matrix handler
        matrix_handler = MatrixEmailHandler()

        # Create SMTP handler
        handler = SMTPHandler(matrix_handler)

        # Start SMTP server
        controller = Controller(handler, hostname='0.0.0.0', port=2525)
        controller.start()

        logger.info("SMTP Matrix Bridge Server started on port 2525")

        # Keep the server running
        try:
            while True:
                await asyncio.sleep(1)
        except KeyboardInterrupt:
            logger.info("Shutting down server...")
            controller.stop()

    except Exception as e:
        logger.error(f"Server startup failed: {e}")
        raise

if __name__ == "__main__":
    asyncio.run(main())