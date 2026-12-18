from django import forms
from django.contrib import messages
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_http_methods, require_GET

from shop import checkout, mercado_pago, mercado_pago_orders
from .minecraft_link import _get_customer
from .models import CustomerOrder, DiscordCustomer

DISCORD_PASSWORD_HELP="https://support.discord.com/hc/pt-br/articles/218410947-Como-redefinir-ou-alterar-sua-senha-esquecida-no-Discord"

class ContactForm(forms.Form):
    email=forms.EmailField(
        label="E-mail de contato",max_length=254,required=False,
        widget=forms.EmailInput(attrs={"autocomplete":"email","placeholder":"nome@exemplo.com","inputmode":"email"}),
    )

def _render(request,template,context):
    response=render(request,template,context)
    response["Referrer-Policy"]="same-origin"
    return response

@never_cache
@csrf_protect
@require_http_methods(["GET","POST"])
def contact(request):
    customer=_get_customer(request)
    if customer is None:
        return redirect("customer:home")
    form=ContactForm(request.POST if request.method=="POST" else None,initial={"email":customer.contact_email})
    if request.method=="POST" and form.is_valid():
        DiscordCustomer.objects.filter(pk=customer.pk).update(contact_email=form.cleaned_data["email"])
        messages.success(request,"E-mail de contato atualizado." if form.cleaned_data["email"] else "E-mail de contato removido.")
        return redirect("customer:contact")
    return _render(request,"customers/contact.html",{"form":form,"discord_password_help":DISCORD_PASSWORD_HELP})

@never_cache
@require_GET
def order_list(request):
    customer=_get_customer(request)
    if customer is None:
        return redirect("customer:home")
    purchases = CustomerOrder.objects.filter(customer=customer)
    if not checkout.test_mode(request):
        purchases = purchases.exclude(checkout_backend__in=("local_test", "mp_test", "mp_orders"))
    orders=Paginator(purchases,12).get_page(request.GET.get("page"))
    return _render(request,"customers/orders.html",{"orders":orders})

@never_cache
@require_GET
def order_detail(request,reference):
    customer=_get_customer(request)
    if customer is None:
        return redirect("customer:home")
    mode = checkout.checkout_mode(request)
    purchases = CustomerOrder.objects.filter(customer=customer).prefetch_related("items")
    if mode in ("", "mp_live"):
        purchases = purchases.exclude(checkout_backend__in=("local_test", "mp_test", "mp_orders"))
    purchase=get_object_or_404(purchases,reference=reference)
    checkout_url = ""
    if purchase.checkout_backend == mode:
        if mode == "mp_test":
            checkout_url = mercado_pago.checkout_link(purchase.provider_url, purchase.provider_preference)
        elif mode == mercado_pago_orders.MODE:
            checkout_url = mercado_pago_orders.checkout_link(purchase.provider_url, purchase.provider_preference)
    return _render(request, "customers/order_detail.html", {
        "order": purchase, "checkout_receipt": checkout.receipt(request, purchase),
        "checkout_mode": mode, "show_simulator": bool(mode and purchase.checkout_backend == "local_test"),
        "mp_url": checkout_url,
    })
