from django.urls import include, path

from azbankgateways.urls import az_bank_gateways_urls


patterns, app_name, namespace = az_bank_gateways_urls()

urlpatterns = [
    path("bankgateways/", include((patterns, app_name), namespace=namespace)),
]
