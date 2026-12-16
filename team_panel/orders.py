from django.contrib import messages
from django.core.paginator import Paginator
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_GET, require_POST
from uuid import UUID

from customers.models import CustomerOrder
from shop import checkout, mercado_pago
from shop.mercado_pago import RESULTS
from .views import team_access


def _orders():
    return CustomerOrder.objects.select_related("customer").all()


@team_access("customers.view_customerorder")
@never_cache
@require_GET
def order_list(request):
    orders = _orders()
    status = request.GET.get("status", "")
    mode = request.GET.get("modo", "")
    q = request.GET.get("q", "").strip()[:100]
    if status in CustomerOrder.Payment.values:
        orders = orders.filter(payment_status=status)
    else:
        status = ""
    if mode == "test":
        orders = orders.filter(checkout_backend__in=("mp_test", "local_test", "mp_orders"))
    elif mode == "regular":
        orders = orders.exclude(checkout_backend__in=("mp_test", "local_test", "mp_orders"))
    else:
        mode = ""
    if q:
        match = Q(customer__username__icontains=q) | Q(customer__display_name__icontains=q) | Q(delivery_nickname__icontains=q)
        try:
            match |= Q(reference=UUID(q.lstrip("#")))
        except ValueError:
            prefix = q.lstrip("#").lower()
            if len(prefix) >= 6 and all(c in "0123456789abcdef" for c in prefix):
                match |= Q(reference__istartswith=prefix)
        orders = orders.filter(match)
    page = Paginator(orders, 20).get_page(request.GET.get("page"))
    params = request.GET.copy()
    params.pop("page", None)
    return render(request, "team_panel/orders.html", {
        "orders": page, "q": q, "payment": status, "mode": mode, "choices": CustomerOrder.Payment.choices,
        "query": params.urlencode(),
    })


@team_access("customers.view_customerorder")
@never_cache
@require_GET
def detail(request, reference):
    order = get_object_or_404(_orders().prefetch_related("items"), reference=reference)
    return render(request, "team_panel/order_detail.html", {"order": order,
        "can_reconcile": checkout.test_mode(request) == "mp_test" and order.checkout_backend == "mp_test"
        and order.payment_status == CustomerOrder.Payment.PENDING and bool(order.provider_preference)
        and request.user.has_perm("customers.reconcile_test_payment")})


@team_access("customers.reconcile_test_payment")
@never_cache
@csrf_protect
@require_POST
def reconcile(request, reference):
    if not request.user.has_perm("customers.view_customerorder"):
        raise PermissionDenied
    if checkout.test_mode(request) != "mp_test":
        messages.error(request, "Inicie a instância local em modo Mercado Pago de teste.")
        return redirect("team_panel:order_detail", reference=reference)
    order = get_object_or_404(_orders(), reference=reference, checkout_backend="mp_test")
    if order.payment_status == CustomerOrder.Payment.PENDING:
        try:
            result = mercado_pago.refresh_result(order, payment_id=request.POST.get("payment_id", "").strip())
        except mercado_pago.ProviderError:
            messages.error(request, "Não foi possível consultar o Mercado Pago de teste agora.")
        else:
            if result == "confirmed":
                messages.success(request, "Pagamento de teste confirmado. Entrega não foi alterada.")
            else:
                messages.info(request, RESULTS.get(result, RESULTS["not_found"]))
    return redirect("team_panel:order_detail", reference=reference)
