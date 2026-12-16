from django import forms
from django.contrib import messages
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.forms import PasswordChangeForm
from django.core.paginator import Paginator
from django.db import IntegrityError, OperationalError, transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_GET, require_http_methods

from customers.models import DiscordCustomer, MinecraftLink, MinecraftLinkCode, MinecraftUnlinkAudit
from .views import team_access

class UnlinkForm(forms.Form):
    reason=forms.CharField(label="Motivo da emergência",min_length=8,max_length=240,widget=forms.Textarea(attrs={"rows":3,"placeholder":"Descreva o necessário, sem incluir senhas ou códigos."}))
    confirm=forms.BooleanField(label="Confirmo a remoção do vínculo exibido acima.")

@team_access("customers.emergency_unlink_minecraft")
@require_GET
def minecraft_links(request):
    q=request.GET.get("q","").strip()[:80]
    links=MinecraftLink.objects.select_related("customer").order_by("-verified_at","-pk")
    if q:
        links=links.filter(Q(player_name__icontains=q)|Q(customer__username__icontains=q))
    page=Paginator(links,15).get_page(request.GET.get("page"))
    return render(request,"team_panel/minecraft_links.html",{
        "links":page,"q":q,"history":MinecraftUnlinkAudit.objects.only("created_at","player_name","operator_name","reason")[:10],
    })

@team_access("customers.emergency_unlink_minecraft")
@csrf_protect
@require_http_methods(["GET","POST"])
def unlink_minecraft(request,pk):
    current=get_object_or_404(MinecraftLink.objects.select_related("customer"),pk=pk)
    form=UnlinkForm(request.POST if request.method=="POST" else None)
    if request.method=="POST" and form.is_valid():
        try:
            with transaction.atomic():
                owner=DiscordCustomer.objects.select_for_update().filter(pk=current.customer_id).first()
                link=MinecraftLink.objects.select_for_update().filter(pk=pk,customer=owner).first()
                if link is None:
                    messages.error(request,"Esse vínculo mudou ou já foi removido. Nenhuma outra conta foi alterada.")
                    return redirect("team_panel:minecraft_links")
                MinecraftUnlinkAudit.objects.create(
                    customer=owner,operator=request.user,operator_name=request.user.get_username(),
                    released_link_id=link.pk,player_uuid=link.player_uuid,player_name=link.player_name,
                    reason=form.cleaned_data["reason"],
                )
                MinecraftLinkCode.objects.filter(customer=owner,used_at__isnull=True).update(used_at=timezone.now())
                link.delete()
        except (IntegrityError,OperationalError):
            form.add_error(None,"Não foi possível remover o vínculo agora. Atualize a lista antes de tentar de novo.")
        else:
            messages.success(request,"Vínculo Minecraft removido. A conta Discord e as compras foram mantidas.")
            return redirect("team_panel:minecraft_links")
    return render(request,"team_panel/minecraft_unlink.html",{"link":current,"form":form})

@team_access("shop.view_product")
@sensitive_post_parameters("old_password","new_password1","new_password2")
@csrf_protect
@require_http_methods(["GET","POST"])
def password(request):
    form=PasswordChangeForm(request.user, request.POST if request.method=="POST" else None)
    if request.method=="POST" and form.is_valid():
        account=form.save()
        update_session_auth_hash(request,account)
        messages.success(request,"Sua senha do painel foi alterada.")
        return redirect("team_panel:dashboard")
    return render(request,"team_panel/password.html",{"form":form})
