from decimal import Decimal
from io import BytesIO
from tempfile import TemporaryDirectory
from PIL import Image
from django.contrib.admin.models import LogEntry
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from shop.models import Product

class PanelTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.password = "AuditDemo-ForTests-Only.524!"
        users = get_user_model()
        cls.gestor = users.objects.create_user(username="gestor", password=cls.password)
        cls.staff = users.objects.create_user(username="staff", password=cls.password, is_staff=True)
        cls.visitor = users.objects.create_user(username="visitante", password=cls.password)
        cls.super = users.objects.create_superuser(username="super-admin-local", password=cls.password)
        cls.disabled = users.objects.create_user(username="inativo", password=cls.password, is_active=False)
        group = Group.objects.get(name="Gestores da Loja")
        cls.gestor.groups.add(group)
        cls.disabled.groups.add(group)

    @staticmethod
    def values(**kw):
        return dict(dict(name="Foguete de festa", description="Item de demonstração", category="cosmeticos", realm="survival", price="15.90", action="save"), **kw)

    def test_roles_and_native_admin(self):
        panel, native = reverse("team_panel:dashboard"), reverse("admin:index")
        self.assertRedirects(self.client.get(panel), reverse("team_panel:login"))
        for user in (self.staff,self.visitor):
            self.client.force_login(user)
            self.assertEqual(self.client.get(panel).status_code,403)
            self.assertEqual(self.client.get(native).status_code,403)
        self.client.force_login(self.gestor)
        self.assertEqual(self.client.get(panel).status_code,200)
        self.assertEqual(self.client.get(native).status_code,403)
        self.assertFalse(self.gestor.has_perm("shop.delete_product"))
        self.assertFalse(self.gestor.has_perm("auth.change_user"))
        self.client.force_login(self.super)
        self.assertEqual(self.client.get(panel).status_code,200)
        self.assertEqual(self.client.get(native).status_code,200)

    def test_login_logout_and_inactive(self):
        login, logout = reverse("team_panel:login"), reverse("team_panel:logout")
        for user in (self.staff,self.visitor,self.disabled):
            res=self.client.post(login,{"username":user.username,"password":self.password})
            self.assertEqual(res.status_code,200)
            self.assertNotIn("_auth_user_id",self.client.session)
        res=self.client.post(login,{"username":self.gestor.username,"password":self.password,"next":"https://example.org/"})
        self.assertRedirects(res,reverse("team_panel:dashboard"))
        self.assertEqual(self.client.get(logout).status_code,405)
        self.assertRedirects(self.client.post(logout),login)
        self.assertNotIn("_auth_user_id",self.client.session)
        bad=self.client.post(reverse("admin:login"),{"username":self.staff.username,"password":self.password,"next":reverse("admin:index")})
        self.assertEqual(bad.status_code,200)
        self.assertNotIn("_auth_user_id",self.client.session)

    def test_draft_publish_edit_hide(self):
        self.client.force_login(self.gestor)
        self.assertEqual(self.client.post(reverse("team_panel:product_create"),self.values(is_superuser="1")).status_code,302)
        item=Product.objects.get(name="Foguete de festa")
        self.assertFalse(item.active)
        detail=item.get_absolute_url()
        self.assertEqual(self.client.get(detail).status_code,404)
        action=reverse("team_panel:product_publish",args=[item.pk])
        self.assertEqual(self.client.get(action).status_code,405)
        self.assertEqual(self.client.post(action,{"action":"publish"}).status_code,302)
        self.assertEqual(self.client.post(action,{"action":"publish"}).status_code,302)
        self.assertEqual(self.client.get(detail).status_code,200)
        edit=reverse("team_panel:product_edit",args=[item.pk])
        self.assertEqual(self.client.post(edit,self.values(price="21.90")).status_code,302)
        item.refresh_from_db()
        self.assertTrue(item.active)
        self.assertEqual(item.price,Decimal("21.90"))
        self.assertEqual(self.client.post(action,{"action":"unpublish"}).status_code,302)
        self.assertEqual(self.client.get(detail).status_code,404)
        self.assertEqual(LogEntry.objects.filter(object_id=str(item.pk)).count(),4)

    def test_posts_require_csrf_and_permissions(self):
        strict=Client(enforce_csrf_checks=True)
        strict.force_login(self.gestor)
        self.assertEqual(strict.post(reverse("team_panel:product_create"),self.values()).status_code,403)
        self.client.force_login(self.visitor)
        self.assertEqual(self.client.post(reverse("team_panel:product_create"),self.values()).status_code,403)
        self.assertFalse(Product.objects.exists())

    def test_price_and_real_image(self):
        self.client.force_login(self.gestor)
        create=reverse("team_panel:product_create")
        form=self.client.post(create,self.values(old_price="10.00"))
        self.assertIn("old_price",form.context["form"].errors)
        invalid=self.client.post(create,self.values(image=SimpleUploadedFile("falso.png",b"nao e imagem",content_type="image/png")))
        self.assertIn("image",invalid.context["form"].errors)
        with TemporaryDirectory() as tmp, override_settings(MEDIA_ROOT=tmp):
            raw=BytesIO()
            Image.new("RGB",(16,16),"purple").save(raw,"PNG")
            upload=SimpleUploadedFile("teste.png",raw.getvalue(),content_type="image/png")
            self.assertEqual(self.client.post(create,self.values(image=upload,action="publish")).status_code,302)
            self.assertTrue(Product.objects.get().image.name.endswith(".png"))
