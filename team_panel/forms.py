from django import forms
from django.contrib.auth.forms import AuthenticationForm
from django.core.exceptions import ValidationError
from django.utils.text import slugify
from shop.models import Product

class TeamLoginForm(AuthenticationForm):
    error_messages = {
        "invalid_login": "Usuário, senha ou acesso ao painel inválidos.",
        "inactive": "Usuário, senha ou acesso ao painel inválidos.",
    }

    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if not user.is_superuser and not user.groups.filter(name="Gestores da Loja").exists():
            raise ValidationError(self.error_messages["invalid_login"], code="invalid_login")

class TeamProductForm(forms.ModelForm):
    class Meta:
        model = Product
        fields = ("name", "description", "category", "realm", "price", "old_price", "image", "badge", "featured", "popularity", "cash_amount", "cash_bonus")
        widgets = {
            "description": forms.Textarea(attrs={"rows": 4, "placeholder": "O que o jogador recebe?"}),
            "image": forms.ClearableFileInput(attrs={"accept": "image/png,image/jpeg,image/webp"}),
            "name": forms.TextInput(attrs={"placeholder": "Ex.: VIP Supremo"}),
        }
        help_texts = {
            "old_price": "Opcional. Use somente quando houver um preço anterior maior.",
            "popularity": "Valores mais altos colocam o item à frente na lista de populares.",
            "image": "JPEG, PNG ou WebP, até 5 MB.",
            "badge": "Opcional. Ex.: Mais vendido.",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in ("popularity", "cash_amount", "cash_bonus"):
            self.fields[name].required = False

    def clean_image(self):
        image = self.cleaned_data.get("image")
        if image and hasattr(image, "content_type"):
            if image.size > 5 * 1024 * 1024:
                raise ValidationError("O arquivo deve ter no máximo 5 MB.")
            if getattr(getattr(image, "image", None), "format", None) not in {"JPEG", "PNG", "WEBP"}:
                raise ValidationError("Envie uma imagem JPEG, PNG ou WebP.")
        return image

    def clean(self):
        data = super().clean()
        for name in ("popularity", "cash_amount", "cash_bonus"):
            if name not in self.errors:
                data[name] = data.get(name) or 0
        if data.get("category") and data["category"] != Product.Category.VIRTUAL_CASH:
            for name in ("cash_amount", "cash_bonus"):
                if name not in self.errors:
                    data[name] = 0
        return data

    def save(self, commit=True):
        obj = super().save(commit=False)
        if not obj.slug:
            base = slugify(obj.name)[:103] or "produto"
            candidate = base
            suffix = 2
            while Product.objects.filter(slug=candidate).exists():
                candidate = f"{base}-{suffix}"
                suffix += 1
            obj.slug = candidate
        if commit:
            obj.save()
        return obj
