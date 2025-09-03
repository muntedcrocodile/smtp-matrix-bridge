# SMTP Matrix Bridge

A Python-based SMTP server that receives email messages (with no authentication required) and forwards them to Matrix recipients using string-based email-to-Matrix address conversion without encryption.

## Features

- **SMTP Server**: Accepts email messages on port 2525 without requiring authentication
- **Email to Matrix Conversion**: Automatically converts email addresses to Matrix format (e.g., `user@example.com` → `@user:example.com`)
- **Matrix Integration**: Uses a Matrix account to send messages to recipients, creating DM rooms automatically
- **Docker Support**: Fully containerized deployment using Docker and Docker Compose
- **Testing Tools**: Includes an email test sender script for validation

## Prerequisites

- **Docker** and **Docker Compose**
- **Matrix Account**: A Matrix account for sending messages
- **Python 3.10+** (for local development only)

## Quick Start

### Using Docker Compose

1. **Clone or navigate to the project directory**

2. **Create environment file**:
   ```bash
   cp .env.example .env
   ```

3. **Configure your Matrix credentials in `.env`**:
   ```env
   MATRIX_HOME_SERVER=https://matrix.example.com
   MATRIX_USERNAME=your_bot_username
   MATRIX_PASSWORD=your_bot_password
   # OR use access token (recommended for better security)
   MATRIX_ACCESS_TOKEN=your_access_token_here
   ```

4. **Run the service**:
   ```bash
   docker compose up -d
   ```

5. **Send a test email** to test the service:
   ```bash
   docker compose exec smtp-matrix-bridge python email_test_sender.py user@example.com "Test Subject" "Test message body"
   ```

### Local Development

1. **Install dependencies**:
   ```bash
   pip install -r requirements-local.txt
   ```
   **NOTE**: `python-dotenv` is only included in `requirements-local.txt` and is not installed in production Docker builds.

2. **Set up local environment**:
   ```bash
   cp .env.example .env
   # Edit .env with your Matrix credentials
   ```

3. **Run the SMTP server**:
   ```bash
   python smtp_matrix_server.py
   ```

4. **Send test emails** (in another terminal):
   ```bash
   python email_test_sender.py user@example.com "Test Subject" "Test message body"
   ```

## Configuration

### Environment Variables

| Variable | Description | Required | Example |
|----------|-------------|----------|---------|
| `MATRIX_HOME_SERVER` | Matrix homeserver URL | Yes | `https://matrix.example.com` |
| `MATRIX_USERNAME` | Matrix account username | No (if using access token) | `@bot:example.com` |
| `MATRIX_PASSWORD` | Matrix account password | No (if using access token) | `your_password` |
| `MATRIX_ACCESS_TOKEN` | Matrix access token for authentication | No (if using username/password) | `syt_...` |

### Port Configuration

The service exposes the following ports:
- `2525`: Primary SMTP port (exposed for SMTP communication)
- `465`: SMTPS (SMTP over SSL) port (maps to internal port 25, optional)
- `587`: SMTP submission port (maps to internal port 25, optional)

## Architecture

### Components

1. **SMTP Server** (`smtp_matrix_server.py`)
   - Uses `aiosmtpd` library to handle SMTP connections
   - No authentication required
   - Parses incoming email messages
   - Converts recipients to Matrix format
   - Forwards to Matrix handler

2. **Matrix Handler** (embedded in server)
    - Uses `matrix-nio` for Matrix interactions
    - Connects to Matrix homeserver
    - Automatically creates or joins DM rooms with recipients
    - Sends messages to converted Matrix addresses
    - No encryption (as specified)

3. **Email Test Sender** (`email_test_sender.py`)
   - Simple SMTP client for testing
   - Sends emails to localhost:25
   - Command-line utility with flexible options

4. **Docker Configuration**
   - `Dockerfile`: Builds the container with Python dependencies
   - `docker compose.yml`: Orchestrates the service with networking and volumes

### Email → Matrix Conversion

The system converts email addresses to Matrix format using simple string replacement:

```
user@example.com → @user:example.com
recipient@domain.org → @recipient:domain.org
```

This allows any email address to be transformed into a valid Matrix user ID format.

### Message Format

Received emails are formatted as Matrix messages with:

- Email subject becomes the message header (in **bold**)
- Email body is included in plain text
- Original email headers are preserved in the system logs

## Security Considerations

⚠️ **Important Security Notes**:

1. **No SMTP Authentication**: The SMTP server accepts messages from any source without authentication
2. **No Encryption**: Matrix messages are sent without encryption
3. **Environment Variables**: Matrix credentials are stored in environment files - protect these files
4. **Port 25 Exposure**: Only expose externally if specifically needed (consider using a reverse proxy for production)

### Recommended Security Measures

- Run behind a firewall with restricted access to port 2525
- Use Matrix access tokens instead of username/password when possible
- Implement IP-based whitelisting for SMTP connections

### Testing

1. **Send test email**:
    ```bash
    python email_test_sender.py test@example.com "Hello World" "Test message from SMTP Matrix Bridge"
    ```

2. **Container health check**:
    ```bash
    docker compose ps
    docker compose exec smtp-matrix-bridge python -c "import socket; s=socket.socket(); s.connect(('localhost', 2525)); print('SMTP OK'); s.close()"
    ```

**Note**: `python-dotenv` is only used for local development to load .env files. In Docker/production, environment variables are passed directly from docker-compose.yml or host environment.

## Donations

* monero:8916FjDhEqXJqX9Koec9WaZ4QBQAa6sgW6XhQhXSjYWpQiWB42GsggEh73YAFGF86GU2gEE1TTRdWSspuMgpWGkiPHkgBTX
* ![monero:8916FjDhEqXJqX9Koec9WaZ4QBQAa6sgW6XhQhXSjYWpQiWB42GsggEh73YAFGF86GU2gEE1TTRdWSspuMgpWGkiPHkgBTX](https://github.com/muntedcrocodile/ai_news_bot/blob/main/static/images/muntedcrocodile_recieve.png?raw=true)