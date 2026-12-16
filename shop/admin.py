from django import forms
from django.contrib import admin
from .models import Product

class ProductForm(forms.ModelForm):
    class Meta:
        model = Product
        fields = "__all__"

    def clean_image(self):
        image = self.cleaned_data.get("image")
        if image and hasattr(image, "content_type"):
            if image.size > 5 * 1024 * 1024:
                raise forms.ValidationError("A imagem deve ter no máximo 5 MB.")
            if getattr(getattr(image, "image", None), "format", None) not in {"JPEG", "PNG", "WEBP"}:
                raise forms.ValidationError("Envie uma imagem JPEG, PNG ou WebP.")
        return image

@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    form = ProductForm
    prepopulated_fields = {"slug": ("name",)}
    list_display = ("name", "category", "realm", "price", "active", "featured")
    list_filter = ("active", "featured", "realm", "category")
    search_fields = ("name", "description", "slug")
    fieldsets = (
        ("Produto", {"fields": ("name", "slug", "description", "category", "realm", "image", "badge")}),
        ("Preço e Cash", {"fields": ("price", "old_price", "cash_amount", "cash_bonus")}),
        ("Vitrine", {"fields": ("active", "featured", "popularity")}),
    )

admin.site.site_header = "Legendaryz Network • Gestão"
admin.site.site_title = "Painel LGZ"
admin.site.index_title = "Catálogo e publicação"
