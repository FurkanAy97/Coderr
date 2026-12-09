from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.pagination import PageNumberPagination


class OfferPagination(PageNumberPagination):
    """Page-number pagination with validated page size and page."""

    page_size = 10
    page_size_query_param = "page_size"
    max_page_size = 100

    def get_page_size(self, request):
        """Return the validated page size from the query string."""
        value = request.query_params.get(self.page_size_query_param)
        if value is None:
            return self.page_size

        page_size = self._to_int(value)
        if not 1 <= page_size <= self.max_page_size:
            raise ValidationError(
                {"page_size": f"Must be between 1 and {self.max_page_size}."}
            )
        return page_size

    def _to_int(self, value):
        """Convert the value to int or raise a validation error."""
        try:
            return int(value)
        except (TypeError, ValueError):
            raise ValidationError(
                {"page_size": "Must be a positive integer."})

    def paginate_queryset(self, queryset, request, view=None):
        """Paginate and turn an invalid page into a validation error."""
        try:
            return super().paginate_queryset(queryset, request, view)
        except NotFound as error:
            raise ValidationError({"page": str(error.detail)})
