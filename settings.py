"""Settings shared by main.py and analyze.py.

Kept in its own file so each decision is made in exactly one place: both
scripts import from here instead of keeping their own copy.
"""

# Engagement rate, performance index ("Vs. average") and trend are new
# metrics calculated from YouTube's numbers, and so is ranking channels
# against each other or pooling them into one table. YouTube's Developer
# Policies (sections III.E.4.h and III.E.2) restrict these unless a
# developer has been approved through YouTube's analytics amendment.
#
# Turning them on for real YouTube data takes TWO changes, on purpose:
#   1. ADVANCED_METRICS = True
#   2. YOUTUBE_APPROVAL_REFERENCE = the reference from YouTube's approval
# With only one of them, the restricted metrics stay off. Flipping one line
# by accident (which has happened once) can't switch them on.
#
# Sample data from make_sample_data.py isn't YouTube data, so these rules
# don't apply to it - see analyze.py.
ADVANCED_METRICS = False
YOUTUBE_APPROVAL_REFERENCE = ""


def advanced_metrics_allowed():
    """True only when the switch is on AND an approval reference is recorded."""
    has_reference = YOUTUBE_APPROVAL_REFERENCE.strip() != ""
    return ADVANCED_METRICS and has_reference


def explain_advanced_metrics():
    """A message for the switch being on without approval, or None if fine."""
    if ADVANCED_METRICS and not advanced_metrics_allowed():
        return ("ADVANCED_METRICS is True in settings.py, but no "
                "YOUTUBE_APPROVAL_REFERENCE is recorded, so the restricted "
                "metrics stay off for real YouTube data.")
    return None
