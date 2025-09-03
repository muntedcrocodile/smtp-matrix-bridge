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

    async def send_to_matrix(self, recipient_matrix_ids, subject, body, sender):
        """
        Send message to Matrix recipients by creating a new room
        """
        try:
            # Ensure we're connected
            if not self.client.access_token:
                await self.connect_matrix()

            formatted_message = f"**Email from {sender}**\n\n**Subject:** {subject}\n\n{body}"

            # Create a new room for this email with all recipients
            email_room_id = await self.create_email_room(recipient_matrix_ids, subject, sender)

            if email_room_id:
                await self.client.room_send(
                    room_id=email_room_id,
                    message_type="m.room.message",
                    content={
                        "msgtype": "m.text",
                        "body": formatted_message
                    }
                )
                logger.info(f"Sent message to Matrix recipients: {recipient_matrix_ids} in room: {email_room_id}")
            else:
                logger.error(f"Could not create email room for recipients: {recipient_matrix_ids}")
                raise Exception("Failed to create email room")

        except Exception as e:
            logger.error(f"Failed to send message to Matrix: {e}")
            raise

    async def create_email_room(self, recipient_matrix_ids, subject, sender):
        """
        Create a new Matrix room for the email with all recipients invited
        """
        try:
            # Sanitize and truncate subject for room name
            room_name = subject.replace('\n', ' ').replace('\r', ' ').strip()
            # Truncate to reasonable length (Matrix allows up to 255, but keep it readable)
            if len(room_name) > 100:
                room_name = room_name[:97] + "..."

            # Create topic with sender and subject
            if len(subject) > 50:
                short_subject = subject[:47] + "..."
            else:
                short_subject = subject
            topic = f"Email from {sender} - {short_subject}"

            logger.info(f"Creating new email room '{room_name}' with recipients {recipient_matrix_ids}")

            room_response = await self.client.room_create(
                name=room_name,
                invite=recipient_matrix_ids,  # List of users to invite
                is_direct=False,  # Not a DM
                initial_state=[{
                    "type": "m.room.topic",
                    "state_key": "",
                    "content": {
                        "topic": topic
                    }
                }, {
                    "type": "m.room.join_rules",
                    "state_key": "",
                    "content": {
                        "join_rule": "invite"
                    }
                }]
            )

            if room_response.room_id:
                room_id = room_response.room_id
                logger.info(f"Created email room {room_id} with name '{room_name}' for recipients {recipient_matrix_ids}")
                return room_id
            else:
                logger.error(f"Failed to create email room: {room_response}")
                return None

        except Exception as e:
            logger.error(f"Failed to create email room: {e}")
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
            sender = envelope.mail_from or 'Unknown Sender'
            body = ""

            # Extract body (support both plain text and HTML)
            if msg.is_multipart():
                for part in msg.walk():
                    if part.get_content_type() == "text/plain":
                        body = part.get_payload(decode=True).decode('utf-8', errors='ignore')
                        break
            else:
                body = msg.get_payload(decode=True).decode('utf-8', errors='ignore')

            # Collect all recipients in Matrix format
            recipient_matrix_ids = []
            for recipient_email in envelope.rcpt_tos:
                if recipient_email:
                    # Convert email to Matrix format
                    recipient_matrix = self.matrix_handler.convert_email_to_matrix(recipient_email.strip())
                    recipient_matrix_ids.append(recipient_matrix)

            # Send to Matrix (creates one room for all recipients)
            if recipient_matrix_ids:
                await self.matrix_handler.send_to_matrix(recipient_matrix_ids, subject, body, sender)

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