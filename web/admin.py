from django.contrib import admin
from .models import Client
from .forms import ClientConfigurationForm

@admin.register(Client)
class ClientAdmin(admin.ModelAdmin):
    form = ClientConfigurationForm
    list_display = ("name",)
    search_fields = ("name",)
    fieldsets = (
        ("Client and access", {"fields": ("name", "members")}),
        ("Report branding", {"fields": ("firm_name", "accent_color")}),
        ("Bank export mapping", {"fields": ("bank_date", "bank_amount", "bank_description", "bank_id", "bank_date_format", "bank_credit_sign")}),
        ("Matching policy", {"fields": ("stripe_date_format", "days_before", "days_after", "post_close_days")}),
    )
    filter_horizontal = ("members",)
    def has_module_permission(self, request):
        return request.user.is_superuser
    def has_view_permission(self, request, obj=None):
        return request.user.is_superuser
    has_add_permission = has_view_permission
    has_change_permission = has_view_permission
    has_delete_permission = has_view_permission

