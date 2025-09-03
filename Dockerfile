# Use Python 3.10 slim image as base
FROM python:3.10-slim

# Set working directory
WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y \
    gcc \
    && rm -rf /var/lib/apt/lists/*

# Set environment variable to indicate we're running in Docker
ENV DOCKER_CONTAINER=1

# Copy requirements file first for better caching
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application files
COPY smtp_matrix_server.py .
COPY email_test_sender.py .

# Expose SMTP port
EXPOSE 2525

# Run the SMTP server
CMD ["python", "smtp_matrix_server.py"]