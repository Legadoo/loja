from functools import wraps
from django.contrib.admin import AdminSite
from django.contrib.admin.forms import AdminAuthenticationForm
from django.core.exceptions import ValidationError
from django.shortcuts import render
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache

class SuperadminAuthenticationForm(AdminAuthenticationForm):
    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if not user.is_superuser:
            raise ValidationError(self.error_messages["invalid_login"], code="invalid_login", params={"username": self.username_field.verbose_name})

class SuperadminSite(AdminSite):
    login_form = SuperadminAuthenticationForm

    def has_permission(self, request):
        return bool(request.user.is_active and request.user.is_staff and request.user.is_superuser)

    def admin_view(self, view, cacheable=False):
        secured = super().admin_view(view, cacheable=cacheable)

        @wraps(secured)
        @never_cache
        def guarded(request, *args, **kwargs):
            if request.user.is_authenticated and not self.has_permission(request):
                return render(request, "team_panel/denied.html", status=403)
            return secured(request, *args, **kwargs)

        return guarded

    @method_decorator(never_cache)
    def login(self, request, extra_context=None):
        if request.user.is_authenticated and not self.has_permission(request):
            return render(request, "team_panel/denied.html", status=403)
        return super().login(request, extra_context)
