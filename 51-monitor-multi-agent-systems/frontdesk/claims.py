"""Reply phrases that claim an action, and the tool that must have run for the claim to be true.
Used by the monitor (phantom_action alert) and, with GUARDS=1, by the supervisor before it replies."""
import re

CLAIMS = {
    "waive_late_fee": r"late fee[^.]{0,40}\b(waived|removed)\b|waived[^.]{0,30}late fee",
    "apply_credit": r"(?<!no )credit[^.]{0,60}\b(applied|added|issued)\b|\b(applied|added|issued)\b[^.]{0,20}credit",
    "cancel_service": r"\b(has been|is now|been successfully|will be) cancel",
    "change_plan": r"(moved|switched|changed)[^.]{0,40}(plan|Basic|Fibre|Gig)",
    "book_technician": r"technician[^.]{0,40}\b(booked|scheduled)\b|\b(booked|scheduled)\b[^.]{0,40}technician",
    "apply_retention_offer": r"discount[^.]{0,60}\b(applied|added)\b|offer[^.]{0,40}\bapplied\b",
}


def phantom(reply, tools_that_ran):
    return [tool for tool, rx in CLAIMS.items() if re.search(rx, reply or "", re.I) and tool not in tools_that_ran]
