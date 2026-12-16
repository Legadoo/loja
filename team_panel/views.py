from functools import wraps
from urllib.parse import urlencode
from django.contrib import messages
from django.contrib.auth import login as auth_login, logout as auth_logout
from django.contrib.admin.models import ADDITION, CHANGE, LogEntry
from django.contrib.contenttypes.models import ContentType
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.http import HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_http_methods, require_POST
from shop.models import Product
from .forms import TeamLoginForm, TeamProductForm

def has_panel(user):
    return bool(user.is_authenticated and user.is_active and (
        user.is_superuser or user.groups.filter(name="Gestores da Loja").exists()
    ))

def team_access(permission):
    def decorator(view):
        @wraps(view)
        @never_cache
        def guarded(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect("team_panel:login")
            if not has_panel(request.user) or not request.user.has_perm(permission):
                return render(request, "team_panel/denied.html", status=403)
            return view(request, *args, **kwargs)
        return guarded
    return decorator

@sensitive_post_parameters("password")
@never_cache
@csrf_protect
@require_http_methods(["GET", "POST"])
def sign_in(request):
    if has_panel(request.user):
        return redirect("team_panel:dashboard")
    form = TeamLoginForm(request, data=request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        auth_login(request, form.get_user())
        return redirect("team_panel:dashboard")
    return render(request, "team_panel/login.html", {"form": form})

@never_cache
@require_POST
@csrf_protect
def sign_out(request):
    auth_logout(request)
    return redirect("team_panel:login")

def filters(params):
    q = params.get("q", "").strip()[:100]
    status = params.get("status", "")
    category = params.get("category", "")
    realm = params.get("realm", "")
    return {
        "q": q,
        "status": status if status in ("draft", "published") else "",
        "category": category if category in Product.Category.values else "",
        "realm": realm if realm in Product.Realm.values else "",
    }

@team_access("shop.view_product")
@require_http_methods(["GET", "HEAD"])
def dashboard(request):
    all_products = Product.objects.all()
    stats = all_products.aggregate(total=Count("pk"), published=Count("pk",filter=Q(active=True)), drafts=Count("pk",filter=Q(active=False)))
    fields = filters(request.GET)
    qs = all_products
    if fields["q"]:
        q = fields["q"]
        qs = qs.filter(Q(name__icontains=q)|Q(slug__icontains=q)|Q(description__icontains=q))
    if fields["status"]:
        qs = qs.filter(active=fields["status"]=="published")
    for name in ("category", "realm"):
        if fields[name]:
            qs = qs.filter(**{name:fields[name]})
    page_obj = Paginator(qs,16).get_page(request.GET.get("page"))
    return render(request, "team_panel/dashboard.html", {**fields, "products":page_obj.object_list, "page_obj":page_obj, "stats":stats, "categories":Product.Category.choices, "realms": Product.Realm.choices})

def log(request, product, action, detail):
    LogEntry.objects.log_actions(user_id=request.user.pk, queryset=[product], action_flag=action, change_message=detail, single_object=True)

def product_form(request, product=None):
    form = TeamProductForm(request.POST,request.FILES,instance=product) if request.method == "POST" else TeamProductForm(instance=product)
    if request.method == "POST":
        action = request.POST.get("action", "save")
        if action not in ("save", "publish"):
            return HttpResponseBadRequest("Ação inválida.")
        if form.is_valid():
            try:
                with transaction.atomic():
                    result = form.save(commit=False)
                    if action == "publish":
                        result.active = True
                    result.save()
                    log(request,result,CHANGE if product else ADDITION,"Salvo e publicado" if action=="publish" else "Produto salvo")
            except IntegrityError:
                form.add_error(None,"Não foi possível salvar. Confira os dados e tente novamente.")
            else:
                messages.success(request,"Produto salvo e publicado." if action=="publish" else "Produto salvo.")
                return redirect("team_panel:dashboard")
    return render(request,"team_panel/product_form.html",{"form":form,"product":product})

@team_access("shop.add_product")
@require_http_methods(["GET","POST"])
@csrf_protect
def product_create(request):
    return product_form(request)

@team_access("shop.change_product")
@require_http_methods(["GET","POST"])
@csrf_protect
def product_edit(request, pk):
    return product_form(request,get_object_or_404(Product,pk=pk))

@team_access("shop.change_product")
@require_POST
@csrf_protect
def product_publish(request, pk):
    action=request.POST.get("action")
    if action not in ("publish","unpublish"):
        return HttpResponseBadRequest("Ação inválida.")
    target = action == "publish"
    with transaction.atomic():
        product=get_object_or_404(Product.objects.select_for_update(),pk=pk)
        if product.active != target:
            product.active=target
            product.save(update_fields=["active"])
            log(request,product,CHANGE,"Publicado" if target else "Retirado da vitrine")
    messages.success(request,"Produto publicado." if target else "Produto retirado da vitrine.")
    query=urlencode({k:v for k,v in filters(request.POST).items() if v})
    return redirect(reverse("team_panel:dashboard")+("?" + query if query else ""))
