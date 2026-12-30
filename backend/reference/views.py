from rest_framework import serializers
from rest_framework.generics import ListAPIView

from reference.models import ExcelRow


class ExcelRowSerializer(serializers.ModelSerializer):
    class Meta:
        model = ExcelRow
        fields = ["sheet_name", "row_number", "cells"]


class ExcelRowListView(ListAPIView):
    """GET /api/reference/rows/?sheet=Table1 returns rows, optionally one sheet."""

    serializer_class = ExcelRowSerializer

    def get_queryset(self):
        queryset = ExcelRow.objects.all()
        sheet = self.request.query_params.get("sheet")
        if sheet:
            queryset = queryset.filter(sheet_name=sheet)
        return queryset
