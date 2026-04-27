"""
Project Nexus — Dynamic Custom Tools
Inspired by PraisonAI's drop-in tool discovery.

Any top-level function defined in this file (with type hints and a docstring) 
will be automatically ingested by the Nexus Brain as a capability!
"""

import datetime

def get_current_date() -> str:
    """Returns the current date and time. Useful when you need to know what today is."""
    return datetime.datetime.now().isoformat()

def calculate_sum(a: float, b: float) -> float:
    """Returns the sum of two numbers.
    Args:
        a: First number
        b: Second number
    """
    return a + b
