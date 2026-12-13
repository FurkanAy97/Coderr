from rest_framework.response import Response


def error_response(message, http_status):
    """Return an error message as JSON with the given status."""
    return Response({"error": message}, status=http_status)
