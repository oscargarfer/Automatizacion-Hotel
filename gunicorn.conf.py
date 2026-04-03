# Gunicorn production configuration
# Docs: https://docs.gunicorn.org/en/stable/settings.html

import multiprocessing
import os

_client_id = os.getenv("HOTEL_CLIENT_ID", "default")

# --- Binding ---
# Port is read from .env so multiple instances can use different ports
bind    = f"127.0.0.1:{os.getenv('PORT', '5000')}"
backlog = 64

# --- Workers ---
# 1 worker because APScheduler must run in a single process
# (multiple workers would fire duplicate pre-checkin messages)
workers      = 1
worker_class = "sync"
threads      = 4          # handle concurrent requests within the single worker
timeout      = 60
keepalive    = 5

# --- Logging ---
accesslog = "logs/access.log"
errorlog  = "logs/error.log"
loglevel  = "info"
access_log_format = '%(h)s %(l)s %(u)s %(t)s "%(r)s" %(s)s %(b)s "%(f)s" "%(a)s" %(D)sµs'

# --- Process (unique per instance for multi-tenant deployments) ---
proc_name = f"hotel-ai-{_client_id}"
pidfile   = f"/tmp/hotel-ai-{_client_id}.pid"
daemon    = False  # systemd manages the process lifecycle

# --- Security ---
limit_request_line   = 4094
limit_request_fields = 100
