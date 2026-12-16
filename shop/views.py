from django.db.models import Q
from django.http import JsonResponse
from django.views.decorators.http import require_GET
from django.shortcuts import get_object_or_404, render
from .models import Product
from .discord_community import community, guild_id

SORT_OPTIONS = (
    ("popular", "Mais populares"), ("preco-asc", "Menor preço"),
    ("preco-desc", "Maior preço"), ("nome", "Nome (A–Z)"),
)
ORDER = {
    "popular": ("-popularity", "name", "pk"),
    "preco-asc": ("price", "name", "pk"),
    "preco-desc": ("-price", "name", "pk"),
    "nome": ("name", "pk"),
}

def published():
    return Product.objects.filter(active=True)

def home(request):
    return render(request, "shop/home.html", {"products": published().filter(featured=True)[:4]})

def catalog(request):
    realms = (("todos", "Todos"), *Product.Realm.choices)
    categories = (("todos", "Todos"), *Product.Category.choices)
    realm = request.GET.get("realm", "todos")
    category = request.GET.get("category", "todos")
    sort = request.GET.get("sort", "popular")
    q = request.GET.get("q", "").strip()[:100]
    realm = realm if realm in dict(realms) else "todos"
    category = category if category in dict(categories) else "todos"
    sort = sort if sort in ORDER else "popular"
    products = published()
    if realm != "todos":
        products = products.filter(realm=realm)
    if category != "todos":
        products = products.filter(category=category)
    if q:
        products = products.filter(Q(name__icontains=q) | Q(description__icontains=q) | Q(badge__icontains=q))
    return render(request, "shop/catalog.html", {
        "products": products.order_by(*ORDER[sort]), "realms": realms, "categories": categories,
        "sort_options": SORT_OPTIONS, "realm": realm, "category": category, "sort": sort, "q": q,
    })

def cash(request):
    products = published().filter(category=Product.Category.VIRTUAL_CASH).order_by("cash_amount", "pk")
    return render(request, "shop/cash.html", {"cash_products": products, "products": products})

def product_detail(request, slug):
    return render(request, "shop/detail.html", {"product": get_object_or_404(published(), slug=slug)})

def support(request):
    return render(request, "shop/support.html")

def discord(request):
    return render(request, "shop/discord.html", {"discord_channel": f"https://discord.com/channels/{guild_id()}"})

@require_GET
def discord_status(request):
    response = JsonResponse(community())
    response["Cache-Control"] = "public, max-age=30"
    return response
