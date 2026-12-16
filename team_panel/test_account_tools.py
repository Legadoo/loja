from datetime import timedelta
from decimal import Decimal
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group,Permission
from django.test import Client,TestCase
from django.urls import reverse
from django.utils import timezone

from customers.models import CustomerOrder,DiscordCustomer,MinecraftLink,MinecraftLinkCode,MinecraftUnlinkAudit

class EmergencyTeamTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.old="Minimum.Test.Password-1234"
        cls.new="Another.Test.Password-8491"
        U=get_user_model()
        cls.manager=U.objects.create_user(username="gestor",password=cls.old)
        cls.manager.groups.add(Group.objects.get(name="Gestores da Loja"))
        cls.staff=U.objects.create_user(username="staff-only",is_staff=True)
        cls.staff.user_permissions.add(Permission.objects.get(content_type__app_label="customers",content_type__model="minecraftlink",codename="delete_minecraftlink"))
        cls.customer=DiscordCustomer.objects.create(discord_id="100000000000000003",username="dono")
        cls.link=MinecraftLink.objects.create(customer=cls.customer,player_name="NickTeste",player_uuid=uuid4(),verified_at=timezone.now())
        cls.pending=MinecraftLinkCode.objects.create(customer=cls.customer,digest="d"*64,issued_at=timezone.now(),expires_at=timezone.now()+timedelta(minutes=9))
        cls.order=CustomerOrder.objects.create(customer=cls.customer,amount=Decimal("30.00"),delivery_nickname="NickTeste",delivery_player_uuid=cls.link.player_uuid)
        cls.valid={"reason":"Vínculo incorreto confirmado pela equipe.","confirm":"on"}

    def test_guards_and_csrf(self):
        route=reverse("team_panel:minecraft_unlink",args=[self.link.pk])
        self.assertEqual(self.client.post(route,self.valid).status_code,302)
        self.client.force_login(self.staff)
        self.assertEqual(self.client.post(route,self.valid).status_code,403)
        strict=Client(enforce_csrf_checks=True)
        strict.force_login(self.manager)
        self.assertEqual(strict.post(route,self.valid).status_code,403)
        self.assertEqual(MinecraftLink.objects.count(),1)
        self.assertFalse(MinecraftUnlinkAudit.objects.exists())

    def test_unlink_audit_revokes_code_and_keeps_orders(self):
        self.client.force_login(self.manager)
        route=reverse("team_panel:minecraft_unlink",args=[self.link.pk])
        self.assertContains(self.client.get(route),"NickTeste")
        self.assertTrue(MinecraftLink.objects.filter(pk=self.link.pk).exists())
        self.assertEqual(self.client.post(route,{"reason":"Motivo sem confirmação"}).status_code,200)
        self.assertTrue(MinecraftLink.objects.exists())
        self.assertRedirects(self.client.post(route,self.valid),reverse("team_panel:minecraft_links"))
        self.assertFalse(MinecraftLink.objects.filter(pk=self.link.pk).exists())
        self.pending.refresh_from_db()
        self.assertIsNotNone(self.pending.used_at)
        audit=MinecraftUnlinkAudit.objects.get()
        self.assertEqual((audit.operator_id,audit.customer_id,audit.player_name),(self.manager.pk,self.customer.pk,"NickTeste"))
        self.assertEqual(CustomerOrder.objects.get().delivery_nickname,"NickTeste")
        new=MinecraftLink.objects.create(customer=self.customer,player_name="NovoNick",player_uuid=uuid4(),verified_at=timezone.now())
        self.assertEqual(self.client.post(route,self.valid).status_code,404)
        self.assertTrue(MinecraftLink.objects.filter(pk=new.pk).exists())
        self.assertEqual(MinecraftUnlinkAudit.objects.count(),1)

    def test_password_change_is_self_only_keeps_current_session(self):
        self.client.force_login(self.manager)
        another=Client()
        another.force_login(self.manager)
        route=reverse("team_panel:own_password")
        current_staff_hash=self.staff.password
        self.assertEqual(self.client.post(route,{"old_password":"wrong","new_password1":self.new,"new_password2":self.new}).status_code,200)
        self.manager.refresh_from_db()
        self.assertTrue(self.manager.check_password(self.old))
        self.assertRedirects(self.client.post(route,{"old_password":self.old,"new_password1":self.new,"new_password2":self.new,"user_id":self.staff.pk}),reverse("team_panel:dashboard"))
        self.manager.refresh_from_db()
        self.staff.refresh_from_db()
        self.assertTrue(self.manager.check_password(self.new))
        self.assertEqual(self.staff.password,current_staff_hash)
        self.assertEqual(self.client.get(reverse("team_panel:dashboard")).status_code,200)
        self.assertEqual(another.get(reverse("team_panel:dashboard")).status_code,302)
