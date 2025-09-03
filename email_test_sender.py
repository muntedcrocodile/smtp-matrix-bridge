#!/usr/bin/env python3
"""
Simple email sender for testing SMTP-Matrix bridge
Sends test emails to the SMTP server running on localhost:2525
"""

import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
import sys
import os

# Load environment variables from .env file only for local development
# In Docker/production, environment variables are passed directly
if os.path.exists('.env') and os.getenv('DOCKER_CONTAINER') is None:
    try:
        from dotenv import load_dotenv
        load_dotenv()
    except ImportError:
        pass  # python-dotenv not available in production Docker container

def send_test_email(recipient, subject="Test Email from SMTP-Matrix Bridge", body="This is a test email sent to test the SMTP-Matrix bridge functionality."):
    """
    Send a test email to the SMTP server

    Args:
        recipient (str): Email address to send to (will be converted to Matrix format)
        subject (str): Email subject
        body (str): Email body
    """
    try:
        # If recipient doesn't contain @, add a default domain
        if '@' not in recipient:
            recipient = f"{recipient}@example.com"

        # Create message
        msg = MIMEMultipart()
        msg['From'] = 'test@example.com'
        msg['To'] = recipient
        msg['Subject'] = subject

        # Add body
        msg.attach(MIMEText(body, 'plain'))

        # Connect to SMTP server (no authentication required)
        server = smtplib.SMTP('localhost', 2525)
        server.set_debuglevel(0)  # Set to 1 for verbose output

        # Send email
        server.sendmail(msg['From'], msg['To'], msg.as_string())

        # Close connection
        server.quit()

        print(f"Test email sent successfully to: {recipient}")
        print(f"Matrix recipient will be: {convert_email_to_matrix(recipient)}")

    except Exception as e:
        print(f"Failed to send email: {e}")
        return False

    return True

def convert_email_to_matrix(email_address):
    """
    Convert email address to Matrix format for display
    """
    if '@' not in email_address:
        return email_address

    local_part, domain = email_address.split('@', 1)
    return f"@{local_part}:{domain}"

def main():
    """
    Main function for command line usage
    """
    if len(sys.argv) < 2:
        print("Usage: python email_test_sender.py <recipient> [subject] [body]")
        print("Example: python email_test_sender.py user@example.com \"Test Subject\" \"Test message body\"")
        print("Or: python email_test_sender.py user@example.com")
        return

    recipient = sys.argv[1]
    subject = sys.argv[2] if len(sys.argv) > 2 else "Test Email from SMTP-Matrix Bridge"
    body = sys.argv[3] if len(sys.argv) > 3 else "This is a test email sent to test the SMTP-Matrix bridge functionality."

    success = send_test_email(recipient, subject, body)

    if success:
        print("\nNote: Make sure the SMTP server is running on localhost:2525")
        print("Also ensure Matrix credentials are configured in environment variables")

if __name__ == "__main__":
    main()