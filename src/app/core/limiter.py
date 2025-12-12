from slowapi import Limiter
from slowapi.util import get_remote_address

# Initialize the Limiter
# key_func=get_remote_address: Limits based on the client's IP address.
# In production behind a proxy (Nginx/AWS LB), ensure X-Forwarded-For headers are trusted.
limiter = Limiter(key_func=get_remote_address)
